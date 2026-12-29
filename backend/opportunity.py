"""
Opportunity scan: stocks that fell, then stopped falling.

A deep fall on its own is not an opportunity -- a falling stock keeps falling,
and this project's own tests keep saying so. What narrows a list of 563 down to
something worth a fundamental read is the pair: the stock is well below its
high AND it has gone quiet. Quiet means three separate things here, measured
separately and reported separately: no new low for a while, the daily range has
contracted against its own past, and volume has dried up.

Every column is a number, and every threshold lives in the panel, not here.
There is no single 0-100 score on purpose: a score hides which condition fired
and cannot be tested against a control. The scan gathers, the browser filters,
exactly like drawdown.py -- so changing a threshold is instant.

NO CLAIM IS MADE. "Fell and stopped falling" is a description of the past
hundred bars, not a forecast. In this repo the horizontal-level claim failed
against random levels (b5f4b0c), the heavy-shelf-as-resistance claim failed
against matched controls (shelf_test.py), and the overreaction-character claim
failed too (reaction_test.py). Nothing here has been through that harness
either, so nothing here is sorted or labelled by what might happen next. This
list is a shortlist for the reader's own work, and that is all it is.

Fırsat taraması: düşmüş, sonra düşmeyi bırakmış hisseler.

Derin bir düşüş tek başına fırsat değil -- düşen hisse düşmeye devam eder, bu
projenin kendi testleri de bunu söyleyip duruyor. 563 hisseyi temel analiz
yapmaya değer bir listeye indiren şey ikilinin birlikteliği: hisse zirvesinin
belirgin biçimde altında VE sakinleşmiş. Sakinleşme burada üç ayrı şey demek,
üçü ayrı ayrı ölçülüp ayrı ayrı yazılıyor: bir süredir yeni dip yok, günlük
hareket aralığı kendi geçmişine göre daralmış, ve hacim kurumuş.

Her kolon bir sayı ve her eşik burada değil panelde duruyor. Tek bir 0-100 skor
bilerek yok: skor hangi şartın tetiklediğini gizler ve bir kontrol grubuna
karşı test edilemez. Tarama topluyor, tarayıcı filtreliyor; tam olarak
drawdown.py gibi -- böylece bir eşiği değiştirmek anında oluyor.

HİÇBİR İDDİA YOK. "Düştü ve düşmeyi bıraktı" son yüz bara dair bir betimleme,
bir öngörü değil. Bu depoda yatay seviye iddiası rastgele seviyelere karşı
geçmedi (b5f4b0c), ağır hacim rafının direnç olduğu iddiası eşleştirilmiş
kontrollere karşı geçmedi (shelf_test.py), aşırı tepki karakteri iddiası da
geçmedi (reaction_test.py). Buradaki hiçbir şey de o tezgâhtan geçmedi; bu
yüzden burada hiçbir şey bundan sonra ne olacağına göre sıralanmıyor ya da
etiketlenmiyor. Bu liste okurun kendi işi için bir ön liste, o kadar.
"""

import json
import math
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import borsapy as bp
import pandas as pd
from borsapy.technical import calculate_atr, calculate_rsi

import price_cache
import sharp_fall
from fundamentals import valuation
from volume_scanner import _load_tickers

RESULT_PATH = Path(__file__).parent / "data" / "opportunity_scan.json"

# The windows the high is taken from. A symbol whose bars do not reach back to
# a window simply has no reading for it, the way drawdown.py handles it -- a
# stock listed last year has no three-year high, and inventing one from a
# shorter span would be a different measurement wearing the same label.
# Zirvenin alındığı pencereler. Barları bir pencereye erişmeyen sembolün o
# pencere için okuması olmuyor, drawdown.py'deki gibi -- geçen yıl halka açılan
# hissenin üç yıllık zirvesi yoktur, daha kısa bir aralıktan üretmek aynı adı
# taşıyan başka bir ölçüm olur.
WINDOWS = {"1y": 365, "3y": 1095}
LONGEST = max(WINDOWS.values())
HISTORY_DAYS = 1250

# The calm reading needs the long leg filled, so the bar floor is set by it and
# not by the shortest window.
# Sakinleşme okuması uzun bacağın dolmasını istiyor; bar tabanı en kısa
# pencereye göre değil ona göre konuyor.
ATR_PERIOD = 14
RSI_PERIOD = 14
CALM_SHORT = 20
CALM_LONG = 100
MIN_BARS = ATR_PERIOD + CALM_LONG

# Volume: the recent leg against the stretch before it, and today against the
# ten days before today.
# Hacim: yakın bacak ondan önceki uzun aralığa karşı, bugün de bugünden önceki
# on güne karşı.
DRY_SHORT = 20
DRY_LONG = 60
RVOL_WINDOW = 10

LIQUIDITY_WINDOW = 20

# A cached frame that starts inside the longest window would report the high of
# a shorter span; one that ends days ago measures the fall to a price that is
# no longer the last one. Same guard as drawdown.py.
# En uzun pencerenin içinde başlayan bir önbellek daha kısa bir aralığın
# zirvesini verir; günler önce biten bir önbellek de düşüşü artık son olmayan
# bir fiyata kadar ölçer. drawdown.py'deki aynı koruma.
CACHE_SLACK_DAYS = 10
CACHE_STALE_DAYS = 4

# A stock that has not fallen this far in any window is not what this panel is
# about. The floor is deliberately looser than any threshold the panel opens
# with, so the panel can always be loosened without a new scan.
# Hiçbir pencerede bu kadar düşmemiş hisse bu panelin konusu değil. Taban,
# panelin açılış eşiklerinden bilerek daha gevşek; böylece panel yeni tarama
# gerektirmeden her zaman gevşetilebiliyor.
KEEP_MIN_DROP = 15.0

WORKERS = 4

_lock = threading.Lock()
_state = {"running": False, "done": 0, "total": 0, "failed": 0, "error": None}


def _num(value) -> bool:
    return value is not None and isinstance(value, (int, float)) and not math.isnan(value)


def _market(symbol: str, close: float) -> dict | None:
    """
    One symbol's market cap, from the same provider the fundamentals card
    uses, with the close this scan already has handed in so the live price
    request is skipped.

    This used to be a single screener request for the whole list -- one call
    instead of 563, with the cap read from the screener's market_cap_basic
    column. It was fast and it was wrong: that column carries a share count
    that is not always the current one. ATATP had done a bonus issue, the
    screener was still on the old 25m shares against the actual 94m, and the
    scan published a P/E of 1.8 and a P/B of 0.59 while the stock's own
    fundamentals card, reading İş Yatırım, said 6.6 and 2.2. Both numbers
    carried the label "F/K" in the same application. Worse, the panel filters
    on a maximum P/E, so the error did not merely sit in a column: it put the
    stock at the top of the cheap list, which is the one row a reader clicks.

    Only one stock in the forty cheapest was off, so this is rare -- and a
    rare error in the direction of "looks cheap" is the expensive kind. The
    cost of the fix is one request per row that survives the drop filter,
    which is minutes added to a scan that already takes minutes. A multiple
    that disagrees with the card is worth nothing, so a correct scan that
    takes longer is the only version worth running.

    Bir sembolün piyasa değeri, temel veri kartının kullandığı sağlayıcıdan;
    bu taramanın elinde zaten olan kapanış geçirilerek, böylece canlı fiyat
    isteği atlanıyor.

    Burası eskiden tüm liste için tek bir screener isteğiydi -- 563 yerine bir
    çağrı, piyasa değeri de screener'ın market_cap_basic kolonundan. Hızlıydı
    ve yanlıştı: o kolon her zaman güncel olmayan bir pay adedi taşıyor. ATATP
    bedelsiz yapmış, screener gerçek 94 milyon yerine hâlâ eski 25 milyon pay
    üzerindeydi; tarama 1,8 F/K ve 0,59 PD/DD yayınlarken hissenin kendi temel
    veri kartı İş Yatırım'ı okuyup 6,6 ve 2,2 diyordu. İki sayı da aynı
    uygulamada "F/K" etiketi taşıyordu. Dahası panel azami F/K'ya göre
    filtreliyor; yani hata bir kolonda durmakla kalmıyor, hisseyi ucuzlar
    listesinin en tepesine koyuyordu -- okurun tıkladığı tek satır da o.

    En ucuz kırk hisseden yalnızca biri sapıyordu, yani bu nadir -- ve "ucuz
    görünüyor" yönünde nadir bir hata, pahalı olan türü. Düzeltmenin bedeli,
    düşüş filtresini geçen her satır için bir istek; dakikalar süren bir
    taramaya eklenen dakikalar. Kartla tutmayan bir çarpan hiçbir işe
    yaramadığı için, daha uzun süren doğru sürüm çalıştırmaya değen tek sürüm.
    """
    if close <= 0:
        return None
    try:
        return valuation.quote(symbol, price=close)
    except Exception:
        return None


def _history(symbol: str) -> pd.DataFrame | None:
    """
    Bars from the local cache when it covers the longest window and is fresh,
    otherwise fetched. The cache holds ~155 of the 563 symbols, since it fills
    from what has been charted; the rest are one request each, which is what
    makes a full scan take minutes.

    En uzun pencereyi kapsıyor ve tazeyse yerel önbellekten, yoksa çekerek.
    Önbellekte 563 sembolün ~155'i var, çünkü grafiği açılanlarla doluyor;
    gerisi sembol başına bir istek -- tam taramanın dakikalar sürmesinin sebebi
    bu.
    """
    start = (datetime.now() - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")
    window_start = pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=LONGEST)

    df = price_cache.query_range(symbol, start, today)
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
    One window's fall, and the bottom of that fall.

    The low is taken from the high onward, not from the whole window, and the
    difference is the whole point. A stock 20% below its high whose window low
    was set eleven months ago has simply been drifting above an old floor; what
    the reader is looking for is a stock that fell FROM the high and has not
    made a new low SINCE. Measured over the whole window, almost every row
    scores a large "days since low" and the column says nothing.

    Bir pencerenin düşüşü ve o düşüşün dibi.

    Dip, pencerenin tamamından değil zirveden itibaren alınıyor ve fark asıl
    meselenin kendisi. Zirvesinin %20 altında olup pencere dibini on bir ay
    önce yapmış bir hisse yalnızca eski bir tabanın üstünde sürüklenmiş; okurun
    aradığı şey zirveden DÜŞMÜŞ ve o zamandan beri yeni dip YAPMAMIŞ hisse.
    Pencerenin tamamı üzerinden ölçülünce neredeyse her satır büyük bir "dipten
    bu yana" puanı alıyor ve kolon hiçbir şey söylemiyor.
    """
    start = pd.Timestamp(datetime.now().date()) - pd.Timedelta(days=days)
    if df.index[0] > start + pd.Timedelta(days=CACHE_SLACK_DAYS):
        return None
    window = df[df.index >= start]
    if window.empty:
        return None

    high = float(window["High"].max())
    if high <= 0:
        return None
    high_at = window["High"].idxmax()

    after = window[window.index >= high_at]
    low = float(after["Low"].min())
    low_at = after["Low"].idxmin()

    return {
        "drop": round((high - close) / high * 100, 1),
        "high": round(high, 2),
        "highDate": high_at.strftime("%Y-%m-%d"),
        "daysSinceHigh": int((pd.Timestamp(datetime.now().date()) - high_at).days),
        "low": round(low, 2),
        "lowDate": low_at.strftime("%Y-%m-%d"),
        "barsSinceLow": int((after.index > low_at).sum()),
        "rebound": round((close - low) / low * 100, 1) if low > 0 else None,
    }


def _calm(df: pd.DataFrame) -> float | None:
    """
    The last twenty days' average true range against the last hundred days', as
    a percentage. Under 100 means the daily swing has contracted.

    ATR is divided by that bar's close BEFORE the two legs are averaged, and
    this is not cosmetic. A stock that halved would show a smaller range in
    lira for no other reason than its price level, and every fallen stock on
    this list halved -- measuring in lira would hand out "it calmed down" to
    exactly the rows that fell hardest. The ratio of percentages has that
    mechanical part divided out.

    Son yirmi günün ortalama gerçek aralığının son yüz güne oranı, yüzde
    olarak. 100'ün altı, günlük salınımın daraldığı anlamına geliyor.

    ATR, iki bacak ortalanmadan ÖNCE o barın kapanışına bölünüyor ve bu süs
    değil. Yarıya düşmüş bir hisse, sırf fiyat seviyesi yüzünden lira
    cinsinden daha küçük bir aralık gösterir; bu listedeki her düşmüş hisse de
    yarıya düşmüş durumda -- lira cinsinden ölçmek "sakinleşti" rozetini tam
    da en sert düşen satırlara dağıtırdı. Yüzdelerin oranında o mekanik kısım
    sadeleşiyor.
    """
    atr = calculate_atr(df, ATR_PERIOD)
    pct = (atr / df["Close"]).dropna()
    if len(pct) < CALM_LONG:
        return None
    short = float(pct.iloc[-CALM_SHORT:].mean())
    long = float(pct.iloc[-CALM_LONG:].mean())
    if not long > 0:
        return None
    return round(short / long * 100, 1)


def _volume(df: pd.DataFrame) -> dict:
    """
    Two volume readings. Dryness is the last twenty days against the sixty
    before them -- under 100 means interest has drained. RVOL is the last bar
    against the ten before it, which is the opposite reading: the first sign
    somebody came back.

    Both are counts of shares, so a bonus issue inside the window inflates the
    later leg against the earlier one. The price series is adjusted for it but
    the volume is not, so a stock that did one reads as "waking up" when
    nothing woke up. It is not corrected here; a split big enough to matter is
    visible as a step in the chart the row opens.

    İki hacim okuması. Kuruma, son yirmi günün ondan önceki altmış güne oranı
    -- 100'ün altı ilginin çekildiği anlamına geliyor. RVOL ise son barın
    ondan önceki on güne oranı, yani ters okuma: birinin geri döndüğünün ilk
    işareti.

    İkisi de pay adedi; bu yüzden pencere içinde yapılan bir bedelsiz sonraki
    bacağı öncekine göre şişiriyor. Fiyat serisi bedelsize göre düzeltilmiş ama
    hacim düzeltilmemiş, dolayısıyla bedelsiz yapan hisse hiçbir şey
    uyanmamışken "uyanıyor" diye okunuyor. Burada düzeltilmiyor; önemli
    olacak kadar büyük bir bedelsiz, satırın açtığı grafikte basamak olarak
    görünür.
    """
    volume = df["Volume"].dropna()
    out = {"dryness": None, "rvol": None}
    if len(volume) < DRY_SHORT + DRY_LONG:
        return out

    recent = float(volume.iloc[-DRY_SHORT:].mean())
    before = float(volume.iloc[-(DRY_SHORT + DRY_LONG):-DRY_SHORT].mean())
    if before > 0:
        out["dryness"] = round(recent / before * 100, 1)

    base = float(volume.iloc[-(RVOL_WINDOW + 1):-1].mean())
    if base > 0:
        out["rvol"] = round(float(volume.iloc[-1]) / base, 2)
    return out


def _liquidity(df: pd.DataFrame) -> float | None:
    """
    The median daily turnover in lira over the last twenty days: shares traded
    times that day's close.

    This is the one filter nothing else can stand in for. Without a floor the
    list fills with names whose whole day is a few hundred thousand lira --
    their drawdowns are the deepest and their quiet is just absence. The median
    is used rather than the mean so a single block trade does not lift a
    illiquid stock over the floor.

    Son yirmi günün lira cinsinden medyan günlük işlem hacmi: işlem gören pay
    adedi çarpı o günün kapanışı.

    Yerini başka hiçbir filtrenin tutamayacağı tek filtre bu. Taban olmadan
    liste, bütün günü birkaç yüz bin lira olan isimlerle doluyor -- onların
    düşüşleri en derin, sakinliği de sadece yokluk. Ortalama değil medyan
    kullanılıyor; böylece tek bir blok işlem, likit olmayan hisseyi tabanın
    üstüne taşımıyor.
    """
    if len(df) < LIQUIDITY_WINDOW:
        return None
    tail = df.iloc[-LIQUIDITY_WINDOW:]
    turnover = (tail["Volume"] * tail["Close"]).dropna()
    if turnover.empty:
        return None
    return round(float(turnover.median()))


def _multiples(symbol: str, market: dict | None) -> dict:
    """
    P/E, P/B and EV/EBITDA from this project's own valuation module, on the
    market cap _market() fetched from the card's own provider -- so a stock's
    P/E here is the same number as on its fundamentals card, by construction
    rather than by hope. Missing
    comes back as None rather than failing the row: a company with no profit
    has no P/E, and that is a fact about the company.

    F/K, PD/DD ve FD/FAVÖK; bu projenin kendi değerleme modülünden, _market()'in
    kartın kendi sağlayıcısından çektiği piyasa değeri üzerinden -- böylece
    buradaki F/K hissenin temel veri kartındaki sayının aynısı, umut
    sayesinde değil kurgu gereği. Eksik olan
    satırı düşürmek yerine None dönüyor: kârı olmayan şirketin F/K'sı olmaz, bu
    da şirkete dair bir olgu.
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
    if close <= 0:
        return None

    windows = {name: _fall(df, days, close) for name, days in WINDOWS.items()}
    windows = {name: w for name, w in windows.items() if w}
    if not windows:
        return None
    if max(w["drop"] for w in windows.values()) < KEEP_MIN_DROP:
        return None

    # After the filter, not before: the market request is the slow part of the
    # row and a row that will not be published does not need it.
    # Filtreden sonra, önce değil: satırın yavaş kısmı bu istek ve
    # yayınlanmayacak bir satır ona ihtiyaç duymuyor.
    market = _market(symbol, close)

    rsi = calculate_rsi(df, RSI_PERIOD)

    return {
        "symbol": symbol,
        "close": round(close, 2),
        "marketCap": round(market["marketCap"]) if market else None,
        "liquidity": _liquidity(df),
        "calm": _calm(df),
        "rsi": round(float(rsi.iloc[-1]), 1) if rsi.notna().any() else None,
        "windows": windows,
        "sharpFall": sharp_fall.find(df),
        **_volume(df),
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
                print(f"[opportunity] {symbol}: {e}")
                with _lock:
                    _state["failed"] += 1
                return None
            finally:
                with _lock:
                    _state["done"] += 1

        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            results = [r for r in executor.map(work, symbols) if r]

        # Sorted by liquidity, descending. Not by drop, not by calm, and not by
        # anything that could be read as a ranking of promise -- the only
        # ordering that makes no claim is "which of these can you actually
        # trade". The panel re-sorts on whatever column the reader picks.
        # Likiditeye göre, büyükten küçüğe. Düşüşe göre değil, sakinleşmeye göre
        # değil, umut sıralaması diye okunabilecek hiçbir şeye göre değil --
        # hiçbir iddia taşımayan tek sıralama "bunlardan hangisinde gerçekten
        # işlem yapabilirsin". Panel, okurun seçtiği kolona göre yeniden
        # sıralıyor.
        results.sort(key=lambda r: -(r["liquidity"] or 0))

        payload = {
            "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "windows": list(WINDOWS),
            "minDrop": KEEP_MIN_DROP,
            "results": results,
        }
        RESULT_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        print(f"[opportunity] {len(results)}/{len(symbols)} hisse zirvesinin altında, {_state['failed']} hata")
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
