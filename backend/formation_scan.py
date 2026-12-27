"""
What is taking shape on every symbol: formation_watch.py over the whole BIST
list, saved so the panel opens on the last scan.

900 days of bars instead of the full history. The longest shape is 250 bars,
and on 60 symbols the short span found exactly the shapes the full one did
(27.12.2026). How often such halves completed before needs the full history, so
it is left to the symbol's own panel.

Bütün hisselerde ne şekilleniyor: formation_watch.py'nin tüm BIST listesindeki
hâli; panel son taramayla açılsın diye saklanıyor.

Tam geçmiş yerine 900 günlük bar. En uzun şekil 250 bar, ve 60 hissede kısa
aralık tam geçmişle birebir aynı şekilleri buldu (27.12.2026). Yarımların
geçmişte ne sıklıkta tamamlandığı tam geçmiş istiyor; o yüzden hissenin kendi
paneline bırakıldı.
"""

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from drawdown import _history
from formation_watch import watch
from volume_scanner import _load_tickers

RESULT_PATH = Path(__file__).parent / "data" / "formation_scan.json"
WORKERS = 4

_lock = threading.Lock()
_state = {"running": False, "done": 0, "total": 0, "failed": 0, "error": None}


def _distance(price: float, close: float) -> float:
    return round(abs(price / close - 1) * 100, 1)


def _rows(symbol: str) -> list[dict]:
    df = _history(symbol)
    if df is None:
        return []
    found = watch(df)
    close = found["close"]
    if not close > 0:
        return []
    base = {"symbol": symbol, "close": close, "lastBar": df.index[-1].strftime("%Y-%m-%d")}

    rows = []
    for shape in found["forming"]:
        # A triangle can break either way; the row carries the nearer level.
        # Üçgen iki yöne de kırılabilir; satırda yakın olan seviye duruyor.
        side, level = min(shape["levels"].items(), key=lambda item: abs(item[1] - close))
        rows.append({**base, "side": side, "level": level, "distance": _distance(level, close), "formation": shape})
    for shape in found["possible"]:
        low, high = shape["zone"]["low"], shape["zone"]["high"]
        edge = min(max(close, low), high)
        shape = {k: v for k, v in shape.items() if k not in ("completed", "started")}
        rows.append({**base, "distance": _distance(edge, close), "formation": shape})
    return rows


def _run() -> None:
    try:
        symbols = _load_tickers()
        _state.update(total=len(symbols))

        def work(symbol: str) -> list[dict]:
            try:
                return _rows(symbol)
            except Exception as e:
                print(f"[formation scan] {symbol}: {e}")
                with _lock:
                    _state["failed"] += 1
                return []
            finally:
                with _lock:
                    _state["done"] += 1

        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            results = [row for rows in executor.map(work, symbols) for row in rows]
        results.sort(key=lambda row: row["distance"])

        payload = {"updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"), "results": results}
        partial = RESULT_PATH.with_suffix(".tmp")
        partial.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(partial, RESULT_PATH)
    except Exception as e:
        _state["error"] = str(e)
    finally:
        _state["running"] = False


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
    saved = json.loads(RESULT_PATH.read_text(encoding="utf-8")) if RESULT_PATH.exists() else {}
    return {**state, "updatedAt": saved.get("updatedAt"), "results": saved.get("results", [])}
