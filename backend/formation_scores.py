"""
How each formation has done on one symbol, over all the history there is.

A formation held if, some days after its break, price stood on the break's side
of the close it was entered at. Next to that stands the same figure for the
symbol's ordinary 20-day breaks: a rate means nothing until it is known how
often a break without any formation does the same.

Shapes are taken in the order they became known, never picked with hindsight.
Results are saved per symbol and stand until measured again.

Her formasyonun tek bir hissede, eldeki bütün geçmişte ne yaptığı.

Kırılımdan şu kadar gün sonra fiyat, girilen kapanışın kırılım tarafındaysa
formasyon tutmuş sayılıyor. Yanında aynı hissenin sıradan 20 günlük
kırılımlarının oranı duruyor: formasyonsuz kırılımın bunu ne sıklıkta yaptığı
bilinmeden oran bir şey söylemiyor.

Şekiller bilinir oldukları sırayla alınıyor, sonradan bakıp seçilmiyor.
Sonuçlar sembol başına saklanıyor ve yeniden ölçülene kadar duruyor.
"""

import json
import os
import threading
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import price_cache
from formations import KINDS, as_seen, describe

RESULT_PATH = Path(__file__).parent / "data" / "formation_scores.json"
# Raised when the rules change, so results saved under the old ones are dropped.
# Kurallar değişince artırılıyor; eskileriyle saklanan sonuçlar düşüyor.
VERSION = 2
HORIZONS = (5, 20, 60)
BREAK_WINDOW = 20
NEAR_BARS = 5
MIN_BARS = 250
# Fewer than this, or a gap within two standard errors, says nothing.
# Bundan azı ya da iki standart hata içindeki fark bir şey söylemiyor.
MIN_SAMPLE = 10
CLEAR_ERRORS = 2.0

_lock = threading.Lock()


def ordinary_breaks(close: np.ndarray, events: list[dict]) -> dict[str, np.ndarray]:
    """
    Closes past the prior 20 closes with no formation breaking near, by side.

    Önceki 20 kapanışı geçen ve yakınında formasyon kırılmayan kapanışlar.
    """
    near = np.zeros(len(close), dtype=bool)
    for f in events:
        near[max(0, f["stop"] - NEAR_BARS) : f["stop"] + NEAR_BARS + 1] = True
    prior = pd.Series(close).shift(1).rolling(BREAK_WINDOW)
    return {"up": (close > prior.max().to_numpy()) & ~near, "down": (close < prior.min().to_numpy()) & ~near}


def _summary(events: list[dict], h: int, plain: dict[str, float]) -> dict | None:
    """
    Hit rates and median moves in percent, or None with nothing to measure. The
    median, because a few moves of the 1990s would carry any average.

    Tutma oranları ve ortanca hareketler; ortanca, çünkü 1990'ların birkaç
    hareketi her ortalamayı tek başına sürüklerdi.
    """
    known = [(f["moves"][h], plain[f["direction"]]) for f in events if f["moves"][h] is not None]
    if not known:
        return None
    n = len(known)
    rate = sum(move > 0 for move, _ in known) / n
    base = float(np.mean([p for _, p in known]))
    error = (base * (1 - base) / n) ** 0.5
    return {
        "count": n,
        "held": round(rate * 100, 1),
        "typical": round(float(np.median([move for move, _ in known])), 2),
        "ordinaryHeld": round(base * 100, 1),
        "clear": n >= MIN_SAMPLE and abs(rate - base) > CLEAR_ERRORS * error,
    }


def score(df: pd.DataFrame) -> dict:
    close = df["Close"].to_numpy(dtype=float)
    events = as_seen(df)
    plain_bars = ordinary_breaks(close, events)

    plain: dict[int, dict] = {}
    for h in HORIZONS:
        ahead = np.full(len(close), np.nan)
        ahead[:-h] = (close[h:] / close[:-h] - 1) * 100
        plain[h] = {}
        for side, sign in (("up", 1), ("down", -1)):
            moves = sign * ahead[plain_bars[side]]
            moves = moves[np.isfinite(moves)]
            plain[h][side] = float((moves > 0).mean()) if len(moves) else 0.5
        for f in events:
            sign = 1 if f["direction"] == "up" else -1
            move = ahead[f["stop"]]
            f.setdefault("moves", {})[h] = round(sign * float(move), 2) if np.isfinite(move) else None

    dates = df.index.strftime("%Y-%m-%d").to_numpy()

    def row(kind: str | None) -> dict:
        own = [f for f in events if kind in (None, f["kind"])]
        return {"kind": kind, "count": len(own), "horizons": {str(h): _summary(own, h, plain[h]) for h in HORIZONS}}

    return {
        "start": str(dates[0]),
        "end": str(dates[-1]),
        "total": row(None),
        "kinds": [
            {
                **row(kind),
                "events": [
                    {**describe(f, dates), "moves": {str(h): m for h, m in f["moves"].items()}}
                    for f in reversed(events)
                    if f["kind"] == kind
                ],
            }
            for kind in KINDS
        ],
    }


def _read() -> dict:
    try:
        saved = json.loads(RESULT_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return saved.get("symbols", {}) if saved.get("version") == VERSION else {}


def get_scores(symbol: str, measure: bool = False) -> dict | None:
    """The saved result, or None if there is none; measures anew when asked."""
    symbol = symbol.upper()
    if not measure:
        with _lock:
            return _read().get(symbol)

    price_cache.ensure_cached(symbol)
    df = price_cache.query_range(symbol, "1900-01-01", datetime.now().strftime("%Y-%m-%d"))
    df = df.dropna(subset=["High", "Low", "Close"])
    if len(df) < MIN_BARS:
        raise ValueError("min_bars", MIN_BARS)
    result = {"symbol": symbol, "measuredAt": datetime.now().strftime("%Y-%m-%d %H:%M"), **score(df)}

    with _lock:
        symbols = _read()
        symbols[symbol] = result
        partial = RESULT_PATH.with_suffix(".tmp")
        partial.write_text(json.dumps({"version": VERSION, "symbols": symbols}, ensure_ascii=False), encoding="utf-8")
        os.replace(partial, RESULT_PATH)
    return result
