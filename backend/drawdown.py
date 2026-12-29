"""
Drawdown scan: how far each stock sits below its highest point, measured over
four windows at once, with the valuation multiples beside it.

The scan gathers; the filtering happens in the browser. One screener request
returns the last price and the market cap for the whole BIST list, then each
symbol's bars give the high of the last 3 months, 6 months, year and two
years, and the multiples are computed from the statements already on disk.
Everything deeper than a fifth off its high is kept, so changing the window or
the threshold in the panel is instant and does not start a new scan.

The multiples come from this project's own valuation module rather than the
screener's, so a stock's P/E in this list is the same number as on its
fundamentals card.

A deep drawdown is a fact about the past, and a low multiple is a fact about
the last four quarters. Neither says the fall is over, so nothing here is
ranked by what might happen next.

Düşüş taraması: her hissenin zirvesinin ne kadar altında olduğu, dört pencere
birden, yanında değerleme çarpanları.

Tarama topluyor, filtreleme tarayıcıda oluyor. Tek screener isteği tüm BIST
listesinin son fiyatını ve piyasa değerini getiriyor; sonra her sembolün
barları son 3 ayın, 6 ayın, bir yılın ve iki yılın zirvesini veriyor, çarpanlar
da zaten diskte olan tablolardan hesaplanıyor. Zirvesinden beşte birden fazla
düşmüş her şey saklanıyor; böylece paneldeki pencereyi ya da eşiği değiştirmek
anında oluyor, yeni tarama başlatmıyor.

Çarpanlar screener'ın değil bu projenin kendi değerleme modülünden geliyor;
böylece bu listedeki F/K, hissenin temel veri kartındaki sayının aynısı.

Derin bir düşüş geçmişe dair bir olgu, düşük bir çarpan da son dört çeyreğe
dair bir olgu. İkisi de düşüşün bittiğini söylemiyor, bu yüzden burada hiçbir
şey bundan sonra ne olabileceğine göre sıralanmıyor.
"""

import json
import math
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import borsapy as bp
import pandas as pd

import price_cache
import sharp_fall
from fundamentals import valuation
from volume_scanner import _load_tickers

RESULT_PATH = Path(__file__).parent / "data" / "drawdown_scan.json"

# The windows the high is taken from, and the longer pull that leaves room for
# the 50-day average at the start of the longest one.
# Zirvenin alındığı pencereler ve en uzunun başında 50 günlük ortalamaya yer
# bırakan daha uzun çekim.
WINDOWS = {"3m": 90, "6m": 180, "1y": 365, "2y": 730}
LONGEST = max(WINDOWS.values())
HISTORY_DAYS = 900
MIN_BARS = 60

# A cached frame that starts later than this misses part of the window, so the
# high it reports would be the high of a shorter span; one that ends earlier
# than this is measuring the fall to a price that is no longer the last one.
# Bundan sonra başlayan bir önbellek penceresinin bir kısmını kaçırır; verdiği
# zirve daha kısa bir aralığın zirvesi olur. Bundan önce biten önbellek ise
# düşüşü artık son olmayan bir fiyata kadar ölçer.
CACHE_SLACK_DAYS = 10
CACHE_STALE_DAYS = 4

# A stock that has not fallen this far in any window is not what the panel is
# for, and dropping it keeps the saved scan small enough to filter in the
# browser.
# Hiçbir pencerede bu kadar düşmemiş bir hisse bu panelin konusu değil; onu
# atmak kayıtlı taramayı tarayıcıda filtrelenecek kadar küçük tutuyor.
KEEP_MIN_DROP = 20.0

MA_PERIOD = 50
WORKERS = 4

_lock = threading.Lock()
_state = {"running": False, "done": 0, "total": 0, "failed": 0, "error": None}


def _num(value) -> bool:
    return value is not None and isinstance(value, (int, float)) and not math.isnan(value)


def _market(symbol: str, close: float) -> dict | None:
    """
    One symbol's market cap, from the same provider the fundamentals card
    uses, with the close this scan already has handed in so the live price
    request is skipped. Same change, and for the same reason, as
    opportunity._market(); that docstring carries the full account.

    The short version: this was one screener request for the whole list, and
    the screener's market cap carries a share count that is not always the
    current one. A stock that has done a bonus issue is priced on its old
    share count, which halves or quarters its P/E, and the panel then shows a
    multiple that disagrees with the stock's own fundamentals card.

    Bir sembolün piyasa değeri, temel veri kartının kullandığı sağlayıcıdan;
    bu taramanın elinde zaten olan kapanış geçirilerek, böylece canlı fiyat
    isteği atlanıyor. opportunity._market() ile aynı değişiklik, aynı sebeple;
    tam hikâye o açıklamada.

    Kısası: burası tüm liste için tek bir screener isteğiydi ve screener'ın
    piyasa değeri her zaman güncel olmayan bir pay adedi taşıyor. Bedelsiz
    yapmış bir hisse eski pay adedine göre fiyatlanıyor, bu da F/K'sını yarıya
    ya da dörde bölüyor; panel de hissenin kendi temel veri kartıyla tutmayan
    bir çarpan gösteriyor.
    """
    if close <= 0:
        return None
    try:
        return valuation.quote(symbol, price=close)
    except Exception:
        return None


def _history(symbol: str) -> pd.DataFrame | None:
    """
    Bars from the local cache when it covers the longest window, otherwise
    fetched; a cache that starts inside the window would hide the real high.

    En uzun pencereyi kapsıyorsa yerel önbellekten, yoksa çekerek; pencerenin
    içinde başlayan bir önbellek gerçek zirveyi gizler.
    """
    start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
    window_start = pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=LONGEST)

    df = price_cache.query_range(symbol, start, datetime.now().strftime("%Y-%m-%d"))
    if df is not None and not df.empty:
        if df.index.tz is not None:
            df.index = df.index.tz_localize(None)
        covered = df.index[0] <= window_start + pd.Timedelta(days=CACHE_SLACK_DAYS)
        fresh = df.index[-1] >= pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=CACHE_STALE_DAYS)
        if not covered or not fresh or len(df) < MIN_BARS:
            df = None

    if df is None or df.empty:
        try:
            df = bp.Ticker(symbol).history(start=start)
        except Exception:
            return None
    if df is None or df.empty:
        return None
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)

    df = df.dropna(subset=["High", "Low", "Close"])
    return df if len(df) >= MIN_BARS else None


def _fall(df: pd.DataFrame, days: int, close: float) -> dict | None:
    """
    The fall inside one window: the high and when it was, how far price is
    below it, and how far it has climbed back above the lowest point reached
    since that high. A window the bars do not reach back to is left out
    instead of being measured on a shorter span.

    Bir pencere içindeki düşüş: zirve ve ne zaman olduğu, fiyatın ondan ne
    kadar aşağıda olduğu ve zirveden sonra görülen en dip noktanın ne kadar
    üstüne çıktığı. Barların erişmediği pencere, daha kısa bir aralık üzerinden
    ölçülmek yerine atlanıyor.
    """
    start = pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=days)
    if df.index[0] > start + pd.Timedelta(days=CACHE_SLACK_DAYS):
        return None
    window = df[df.index >= start]
    if window.empty:
        return None

    high = float(window["High"].max())
    high_at = window["High"].idxmax()
    if high <= 0:
        return None

    after = window[window.index >= high_at]
    low = float(after["Low"].min())
    first = float(window["Close"].iloc[0])

    return {
        "drop": round((high - close) / high * 100, 1),
        "high": round(high, 2),
        "highDate": high_at.strftime("%Y-%m-%d"),
        "daysSinceHigh": int((pd.Timestamp(datetime.now().date()) - high_at).days),
        "low": round(low, 2),
        "rebound": round((close - low) / low * 100, 1) if low > 0 else None,
        "change": round((close / first - 1) * 100, 1) if first > 0 else None,
    }


def _multiples(symbol: str, market: dict | None) -> dict:
    """
    P/E, P/B and EV/EBITDA from the statements on disk, priced with the market
    cap _market() read from the fundamentals card's own provider, so the two
    agree. Anything missing comes back as None rather than
    failing the row -- a stock with no profit has no P/E, and that is a fact
    about the stock, not an error.

    F/K, PD/DD ve FD/FAVÖK; diskteki tablolardan, _market()'in temel veri
    kartının kendi sağlayıcısından okuduğu piyasa değeriyle fiyatlanmış;
    böylece ikisi tutuyor. Eksik olan satırı düşürmek yerine None dönüyor --
    kârı olmayan hissenin F/K'sı olmaz, bu da hisseye dair bir olgu, hata
    değil.
    """
    empty = {"pe": None, "pb": None, "evEbitda": None}
    if market is None:
        return empty
    try:
        data = valuation.ratios(symbol, market=market)
    except Exception:
        return empty
    if not data.get("priced"):
        return empty
    out = dict(empty)
    for ratio in data.get("ratios", []):
        value = ratio.get("value")
        if _num(value):
            out[ratio["key"]] = round(float(value), 2)
    return out


def _analyze(symbol: str) -> dict | None:
    df = _history(symbol)
    if df is None:
        return None

    close = float(df["Close"].iloc[-1])
    windows = {name: _fall(df, days, close) for name, days in WINDOWS.items()}
    windows = {name: w for name, w in windows.items() if w}
    if not windows:
        return None
    if max(w["drop"] for w in windows.values()) < KEEP_MIN_DROP:
        return None

    # After the filter: the market request is the slow part of the row, and a
    # row that will not be published does not need it.
    # Filtreden sonra: satırın yavaş kısmı bu istek ve yayınlanmayacak bir
    # satır ona ihtiyaç duymuyor.
    market = _market(symbol, close)

    ma = df["Close"].rolling(MA_PERIOD).mean().iloc[-1]
    vs_ma = (close / float(ma) - 1) * 100 if pd.notna(ma) and float(ma) > 0 else None

    return {
        "symbol": symbol,
        "close": round(close, 2),
        "marketCap": round(market["marketCap"]) if market else None,
        "vsMa50": round(vs_ma, 1) if vs_ma is not None else None,
        "windows": windows,
        "sharpFall": sharp_fall.find(df),
        **_multiples(symbol, market),
    }


def _run() -> None:
    try:
        _state.update(done=0, total=0, failed=0, error=None)
        symbols = _load_tickers()
        _state.update(total=len(symbols))

        def work(symbol: str) -> dict | None:
            try:
                return _analyze(symbol)
            except Exception as e:
                print(f"[drawdown] {symbol}: {e}")
                with _lock:
                    _state["failed"] += 1
                return None
            finally:
                with _lock:
                    _state["done"] += 1

        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            results = [r for r in executor.map(work, symbols) if r]

        # Sorted on the year window, the one the panel opens with; the panel
        # re-sorts when another window is picked.
        # Panelin açılışta gösterdiği pencereye, yıllığa göre sıralı; panel
        # başka pencere seçilince yeniden sıralıyor.
        results.sort(key=lambda r: -(r["windows"].get("1y") or {}).get("drop", 0))

        payload = {
            "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "windows": list(WINDOWS),
            "minDrop": KEEP_MIN_DROP,
            "results": results,
        }
        RESULT_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        print(f"[drawdown] {len(results)}/{len(symbols)} hisse zirvesinden düşmüş, {_state['failed']} hata")
    except Exception as e:
        _state["error"] = str(e)
    finally:
        _state["running"] = False


def _saved() -> dict | None:
    if not RESULT_PATH.exists():
        return None
    return json.loads(RESULT_PATH.read_text(encoding="utf-8"))


def get_scan(start: bool = False) -> dict:
    """
    Returns the saved scan and progress; starts a new one only when asked, never blocks.

    Kayıtlı taramayı ve ilerlemeyi döner; yenisini sadece istenirse başlatır, beklemez.
    """
    with _lock:
        if start and not _state["running"]:
            _state.update(running=True, done=0, total=0, failed=0, error=None)
            threading.Thread(target=_run, daemon=True).start()
        state = dict(_state)

    # Read with defaults, so a file written by an older version of this module
    # is served as an empty scan instead of raising.
    # Varsayılanlarla okunuyor; böylece bu modülün eski bir sürümünün yazdığı
    # dosya hata vermek yerine boş tarama olarak dönüyor.
    saved = _saved() or {}
    return {
        **state,
        "updatedAt": saved.get("updatedAt"),
        "windows": saved.get("windows", list(WINDOWS)),
        "minDrop": saved.get("minDrop", KEEP_MIN_DROP),
        "results": saved.get("results", []),
    }
