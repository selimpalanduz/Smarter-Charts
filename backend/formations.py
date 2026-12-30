"""
Classic chart formations inside a chosen period of one symbol.

Swings come from a zigzag that turns only after a move of a few average daily
ranges (ATR), run at several sizes so that both small and large shapes are
seen. Each shape is then a set of rules on consecutive swings; flags and
pennants, too short for swings, are read off the bars after a sharp move.

Bir hissenin seçilen dönemindeki klasik grafik formasyonları.

Dönüşler, ancak birkaç ortalama günlük aralık (ATR) kadar hareketten sonra
yön değiştiren bir zigzagdan geliyor; küçük ve büyük şekiller birlikte görülsün
diye birkaç boyda çalışıyor. Her şekil ardışık dönüşler üzerinde bir kural
kümesi; dönüş oluşturamayacak kadar kısa olan bayrak ve flama, sert hareketten
sonraki barlardan okunuyor.

formations_test.py found no edge in them; they describe the chart, no more.
formations_test.py bunlarda bir avantaj bulmadı; grafiği betimliyorlar, o kadar.
"""

from datetime import datetime

import numpy as np
import pandas as pd

import price_cache

ATR_PERIOD = 20
MIN_BARS = 20
# Bars read before the period, so ATR and the trend into a shape are known.
# Dönemden önce okunan barlar; ATR ve şekle giren trend bilinsin diye.
CONTEXT_BARS = 250
ZIGZAG_ATR = (1.5, 2.5, 4.0)
MIN_WIDTH, MAX_WIDTH = 15, 200
# Two swings make a double, so it can be shorter than the two-line shapes. The
# height is in ATR, from the middle swing to the nearer of the two extremes.
# İkili için iki dönüş yetiyor; bu yüzden iki çizgili şekillerden kısa olabilir.
# Yükseklik ATR cinsinden, ortadaki dönüşten iki uçtan yakın olanına.
DOUBLE_MIN_WIDTH = 7
DOUBLE_MIN_HEIGHT_ATR = 3.0
# Two shapes sharing more than this much of their span are one shape.
# Süresinin bu kadarından fazlasını paylaşan iki şekil tek şekildir.
MAX_OVERLAP = 0.5

FLAT = 0.15             # a side moving less than this share of the height is flat
CONVERGED = 0.7         # end height over start height
LINE_TOLERANCE_ATR = 0.6
BREAK_ATR = 0.25

# Head and shoulders and doubles outrank the two-line shapes. Most swings fit
# some wedge or triangle, which would otherwise hide the rarer shape under it.
# Omuz baş omuz ve ikililer iki çizgili şekillerin önünde. Dönüşlerin çoğu bir
# takoza ya da üçgene oturuyor; yoksa altındaki seyrek şekli gizlerdi.
NAMED_FIRST = 2.0

# Shares of the head's height. The shoulders are compared in price as well as
# against the neckline: over a sloping neckline, shoulders far apart in price
# still look alike.
# Baş yüksekliğinin payları. Omuzlar boyun çizgisine göre olduğu kadar fiyatta
# da karşılaştırılıyor: eğik çizgide fiyatı çok farklı omuzlar da benzer görünüyor.
# A head and shoulders reverses a trend and takes months, so it has its own
# lengths and is read from larger swings: two months to a year.
# Omuz baş omuz bir trendi döndürür ve aylar sürer; bu yüzden süresi ayrı ve
# daha büyük dönüşlerden okunuyor: iki aydan bir yıla.
SHOULDERS = ("head_shoulders", "inverse_head_shoulders")
SHOULDERS_ZIGZAG_ATR = (2.5, 4.0, 5.0, 6.0, 8.0)
SHOULDERS_MIN_WIDTH, SHOULDERS_MAX_WIDTH = 40, 250
MAX_SHOULDER_GAP = 0.25
MAX_NECK_TILT = 0.2
# A close this far past the right shoulder, before the break, ends the shape.
# Kırılımdan önce sağ omuzu bu kadar aşan bir kapanış şekli bitiriyor.
MAX_SHOULDER_BREACH = 0.1

POLE_BARS = 15
POLE_ATR = 6.0
REST_MIN, REST_MAX = 5, 20


KINDS = (
    "head_shoulders",
    "inverse_head_shoulders",
    "double_top",
    "double_bottom",
    "ascending_triangle",
    "descending_triangle",
    "symmetrical_triangle",
    "rising_wedge",
    "falling_wedge",
    "rectangle",
    "bull_flag",
    "bear_flag",
    "bull_pennant",
    "bear_pennant",
)


def _atr(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    prev = np.concatenate([close[:1], close[:-1]])
    true_range = np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))
    return pd.Series(true_range).rolling(ATR_PERIOD, min_periods=1).mean().to_numpy()


def zigzag(high: np.ndarray, low: np.ndarray, atr: np.ndarray, size: float) -> list[tuple[int, float, int, int]]:
    """
    Alternating swings as (bar, price, +1 high / -1 low, bar that confirmed it).

    Dönüşümlü tepeler ve dipler: (bar, fiyat, +1 tepe / -1 dip, onaylayan bar).
    """
    swings = []
    side, hi, lo = 0, 0, 0
    for i in range(1, len(high)):
        if side >= 0:
            if high[i] >= high[hi]:
                hi = i
            elif high[hi] - low[i] >= size * atr[i]:
                swings.append((hi, float(high[hi]), 1, i))
                side, lo = -1, hi + 1 + int(np.argmin(low[hi + 1 : i + 1]))
                continue
        if side <= 0:
            if low[i] <= low[lo]:
                lo = i
            elif high[i] - low[lo] >= size * atr[i]:
                swings.append((lo, float(low[lo]), -1, i))
                side, hi = 1, lo + 1 + int(np.argmax(high[lo + 1 : i + 1]))
    return swings


def line_through(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float]:
    slope = (y2 - y1) / (x2 - x1)
    return slope, y1 - slope * x1


def at(line: tuple[float, float], x):
    return line[0] * x + line[1]


class Bars:
    def __init__(self, df: pd.DataFrame):
        self.high = df["High"].to_numpy(dtype=float)
        self.low = df["Low"].to_numpy(dtype=float)
        self.close = df["Close"].to_numpy(dtype=float)
        self.atr = _atr(self.high, self.low, self.close)
        self.last = len(df) - 1


def _neckline_break(bars: Bars, neck, side: int, begin: int, confirmed: int, limit: int, ceiling: float):
    """
    How a reversal shape ended: (status, bar). `side` is +1 for a top. None when
    price went past the ceiling first or time ran out: without the neckline
    break there was no such formation.

    Dönüş formasyonu nasıl bitti: (durum, bar). `side` tepe için +1. Fiyat önce
    tavanı geçtiyse ya da süre dolduysa None: boyun çizgisi kırılmadan ortada
    öyle bir formasyon yok.
    """
    for i in range(begin, min(limit, bars.last) + 1):
        if (at(neck, i) - bars.close[i]) * side > BREAK_ATR * bars.atr[i]:
            return "broken", max(i, confirmed)
        if (bars.close[i] - ceiling) * side > 0:
            return None
    return ("forming", bars.last) if limit > bars.last else None


def _head_shoulders(bars: Bars, swings: list) -> list[dict]:
    found = []
    for k in range(1, len(swings) - 4):
        before = swings[k - 1]
        (x1, left, side, _), (x2, n1, *_), (x3, head, *_), (x4, n2, *_), (x5, right, _, confirmed) = swings[k : k + 5]
        width = x5 - x1
        if not SHOULDERS_MIN_WIDTH <= width <= SHOULDERS_MAX_WIDTH:
            continue
        # The head is the extreme in price, not only over a sloping neckline.
        # Baş fiyatta da en uçta; yalnız eğik boyun çizgisine göre değil.
        if (head - left) * side <= 0 or (head - right) * side <= 0:
            continue
        neck = line_through(x2, n1, x4, n2)
        height = (head - at(neck, x3)) * side
        if height < 3 * bars.atr[x3]:
            continue
        left_h = (left - at(neck, x1)) * side / height
        right_h = (right - at(neck, x5)) * side / height
        tilt = abs(n2 - n1) / height
        if not (0.3 <= left_h <= 0.85 and 0.3 <= right_h <= 0.85) or abs(left_h - right_h) > 0.3:
            continue
        if tilt > MAX_NECK_TILT or abs(left - right) > MAX_SHOULDER_GAP * height:
            continue
        if not 0.4 <= (x5 - x3) / (x3 - x1) <= 2.5:
            continue
        # The move into it has to start beyond the neckline, or there is no
        # trend to reverse.
        # Şekle giren hareket boyun çizgisinin ötesinden başlamalı; yoksa
        # dönecek bir trend yok.
        if (at(neck, x1) - before[1]) * side <= 0:
            continue
        ceiling = min(right * side + MAX_SHOULDER_BREACH * height, head * side) * side
        end = _neckline_break(bars, neck, side, x5 + 1, confirmed, x5 + width, ceiling)
        if end is None:
            continue
        status, stop = end
        found.append(
            {
                "kind": "head_shoulders" if side > 0 else "inverse_head_shoulders",
                "direction": "down" if side > 0 else "up",
                "status": status,
                "span": (x1, x5),
                "swings": (x1, x2, x3, x4, x5),
                "stop": stop,
                "lines": [(x1, at(neck, x1), stop, at(neck, stop))],
                "path": [(x1, left), (x2, n1), (x3, head), (x4, n2), (x5, right)],
                "score": NAMED_FIRST + 2.0 - abs(left_h - right_h) - tilt,
            }
        )
    return found


def _double(bars: Bars, swings: list) -> list[dict]:
    found = []
    for k in range(1, len(swings) - 2):
        before = swings[k - 1]
        (x1, first, side, _), (x2, middle, *_), (x3, second, _, confirmed) = swings[k : k + 3]
        width = x3 - x1
        if not DOUBLE_MIN_WIDTH <= width <= MAX_WIDTH:
            continue
        height = min((first - middle) * side, (second - middle) * side)
        gap = abs(first - second)
        if height < DOUBLE_MIN_HEIGHT_ATR * bars.atr[x2] or gap > 0.15 * height:
            continue
        if (first - before[1]) * side < height * 1.2:
            continue
        neck = (0.0, middle)
        ceiling = max(first * side, second * side) * side
        end = _neckline_break(bars, neck, side, x3 + 1, confirmed, x3 + width, ceiling)
        if end is None:
            continue
        status, stop = end
        found.append(
            {
                "kind": "double_top" if side > 0 else "double_bottom",
                "direction": "down" if side > 0 else "up",
                "status": status,
                "span": (x1, x3),
                "swings": (x1, x2, x3),
                "stop": stop,
                "lines": [(x1, middle, stop, middle)],
                "path": [(x1, first), (x2, middle), (x3, second)],
                "score": NAMED_FIRST + 1.5 - gap / height,
            }
        )
    return found


def classify(top_move: float, bottom_move: float, ratio: float) -> str | None:
    top_flat, bottom_flat = abs(top_move) < FLAT, abs(bottom_move) < FLAT
    if top_flat and bottom_flat:
        return "rectangle" if ratio >= 0.8 else None
    if ratio > CONVERGED:
        return None
    if top_flat:
        return "ascending_triangle" if bottom_move > 0 else None
    if bottom_flat:
        return "descending_triangle" if top_move < 0 else None
    if top_move < 0 < bottom_move:
        return "symmetrical_triangle"
    if top_move > 0 and bottom_move > 0:
        return "rising_wedge"
    if top_move < 0 and bottom_move < 0:
        return "falling_wedge"
    return None


def _two_lines(bars: Bars, swings: list) -> list[dict]:
    """
    Triangles, wedges and rectangles: five or more swings held by two lines.
    Four would do for the lines, but any four swings fit two lines.

    Üçgen, takoz ve dikdörtgen: iki çizginin tuttuğu beş ya da daha çok dönüş.
    Çizgi için dördü yeter, ama her dört dönüş iki çizgiye oturur.
    """
    found = []
    for count in (8, 7, 6, 5):
        for k in range(len(swings) - count + 1):
            group = swings[k : k + count]
            x1, x2 = group[0][0], group[-1][0]
            width = x2 - x1
            if not MIN_WIDTH <= width <= MAX_WIDTH:
                continue
            unit = float(bars.atr[x1 : x2 + 1].mean())
            sides, worst = [], 0.0
            for side in (1, -1):
                xs = np.array([s[0] for s in group if s[2] == side], dtype=float)
                ys = np.array([s[1] for s in group if s[2] == side])
                slope, base = np.polyfit(xs, ys, 1)
                sides.append((float(slope), float(base)))
                worst = max(worst, float(np.abs(slope * xs + base - ys).max()) / unit)
            if worst > LINE_TOLERANCE_ATR:
                continue
            top, bottom = sides
            start_h, end_h = at(top, x1) - at(bottom, x1), at(top, x2) - at(bottom, x2)
            if start_h < 3 * unit or end_h <= 0:
                continue
            kind = classify(top[0] * width / start_h, bottom[0] * width / start_h, end_h / start_h)
            if kind is None:
                continue
            x = np.arange(x1, x2 + 1)
            inside = (bars.close[x] <= at(top, x) + 0.5 * unit) & (bars.close[x] >= at(bottom, x) - 0.5 * unit)
            if inside.mean() < 0.95:
                continue

            closing = bottom[0] - top[0]
            apex = x2 + end_h / closing if closing > 0 else np.inf
            limit = int(min(apex, x2 + width))
            status, stop, direction = "forming", min(limit, bars.last), None
            for i in range(x2 + 1, min(limit, bars.last) + 1):
                margin = BREAK_ATR * bars.atr[i]
                if bars.close[i] > at(top, i) + margin:
                    direction = "up"
                elif bars.close[i] < at(bottom, i) - margin:
                    direction = "down"
                if direction:
                    status, stop = "broken", max(i, group[-1][3])
                    break
            if status == "forming" and limit <= bars.last:
                continue
            drawn = min(stop, limit)
            found.append(
                {
                    "kind": kind,
                    "direction": direction,
                    "status": status,
                    "span": (x1, x2),
                    "swings": tuple(s[0] for s in group),
                    "stop": stop,
                    "lines": [(x1, at(line, x1), drawn, at(line, drawn)) for line in sides],
                    "path": [],
                    "score": 1.7 + 0.15 * (count - 5) - 0.3 * worst,
                }
            )
    return found


def _flags(bars: Bars) -> list[dict]:
    """
    A sharp move (the pole), then a short tight rest that gives back less than
    half of it: parallel sides make a flag, closing sides a pennant.

    Sert bir hareket (direk), ardından onun yarısından azını geri veren kısa ve
    dar bir dinlenme: kenarlar paralelse bayrak, kapanıyorsa flama.
    """
    found = []
    for side in (1, -1):
        lead, trail = (bars.high, bars.low) if side > 0 else (-bars.low, -bars.high)
        for tip in range(5, bars.last - REST_MIN + 1):
            begin = max(0, tip - POLE_BARS)
            if lead[tip] < lead[begin : tip + REST_MIN + 1].max():
                continue
            foot = begin + int(np.argmin(trail[begin : tip + 1]))
            pole = lead[tip] - trail[foot]
            if foot == tip or pole < POLE_ATR * bars.atr[foot]:
                continue
            # The rest is read one bar longer at a time and ends at the first bar
            # that leaves it, the way it would be seen on the day.
            # Dinlenme her seferinde bir bar uzun okunuyor ve ilk dışarı çıkan
            # barda bitiyor; o gün nasıl görünecekse öyle.
            for n in range(REST_MIN, min(REST_MAX, bars.last - tip) + 1):
                x = np.arange(tip + 1, tip + n + 1)
                if lead[x].max() > lead[tip] or trail[x].min() < lead[tip] - 0.5 * pole:
                    break
                sides = []
                for values, outer in ((lead[x], 1), (trail[x], -1)):
                    slope, base = np.polyfit(x, values, 1)
                    shift = (outer * (values - (slope * x + base))).max() * 0.7
                    sides.append((float(slope), float(base + outer * shift)))
                top, bottom = sides
                h1, h2 = at(top, x[0]) - at(bottom, x[0]), at(top, x[-1]) - at(bottom, x[-1])
                if h1 <= 0 or h2 <= 0 or max(h1, h2) > 0.45 * pole:
                    continue
                drift = (top[0] + bottom[0]) / 2 * n / pole
                if h2 / h1 < 0.55 and top[0] < 0 < bottom[0]:
                    kind = "pennant"
                elif 0.7 <= h2 / h1 <= 1.4 and -0.4 <= drift <= 0.02:
                    kind = "flag"
                else:
                    continue

                x2 = int(x[-1])
                status, stop = "forming", x2
                if x2 < bars.last:
                    stop = x2 + 1
                    margin = BREAK_ATR * bars.atr[stop]
                    if bars.close[stop] * side < at(bottom, stop) - margin:
                        break
                    if bars.close[stop] * side <= at(top, stop) + margin:
                        continue
                    status = "broken"
                found.append(
                    {
                        "kind": ("bull_" if side > 0 else "bear_") + kind,
                        "direction": "up" if side > 0 else "down",
                        "status": status,
                        "span": (foot, x2),
                        "stop": stop,
                        "lines": [(tip, at(s, tip) * side, stop, at(s, stop) * side) for s in sides],
                        "path": [(foot, trail[foot] * side), (tip, lead[tip] * side)],
                        "score": 1.0 + 0.02 * n,
                    }
                )
                break
    return found


def overlap(a: tuple[int, int], b: tuple[int, int]) -> float:
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return max(0, shared) / min(a[1] - a[0], b[1] - b[0])


def same_shape(a: dict, b: dict) -> bool:
    """
    Whether two finds are one shape. A small triangle inside a head and
    shoulders of several months is not, so those two are held to the longer span.

    İki bulgu tek şekil mi. Aylarca süren omuz baş omuzun içindeki küçük üçgen
    ayrı bir şekil; o ikisinde ölçü uzun olanın süresi.
    """
    share = overlap(a["span"], b["span"])
    if (a["kind"] in SHOULDERS) != (b["kind"] in SHOULDERS):
        short, long = sorted(f["span"][1] - f["span"][0] for f in (a, b))
        share *= short / long
    return share > MAX_OVERLAP


def candidates(df: pd.DataFrame) -> list[dict]:
    """Every shape the rules accept, overlapping ones included. Kuralların kabul ettiği her şekil, çakışanlar dahil."""
    bars = Bars(df)
    found = _flags(bars)
    for size in ZIGZAG_ATR:
        swings = zigzag(bars.high, bars.low, bars.atr, size)
        found += _double(bars, swings) + _two_lines(bars, swings)
    for size in SHOULDERS_ZIGZAG_ATR:
        found += _head_shoulders(bars, zigzag(bars.high, bars.low, bars.atr, size))
    return found


def detect(df: pd.DataFrame, first: int = 0, last: int | None = None) -> list[dict]:
    """
    Formations whose shape lies in bars [first, last], newest first. Bars after
    `last` only say how a shape ended.

    Şekli [first, last] barları içinde kalan formasyonlar, en yenisi önce.
    `last`tan sonraki barlar yalnız şeklin nasıl bittiğini söylüyor.
    """
    last = len(df) - 1 if last is None else last
    kept: list[dict] = []
    for f in sorted(candidates(df), key=lambda f: f["score"], reverse=True):
        if f["span"][0] < first or f["span"][1] > last:
            continue
        if not any(same_shape(f, k) for k in kept):
            kept.append(f)
    return sorted(kept, key=lambda f: f["span"][1], reverse=True)


def as_seen(df: pd.DataFrame) -> list[dict]:
    """
    Broken shapes in the order they became known; a later one overlapping an
    earlier one is dropped. detect() keeps the best shape instead, and "best"
    is judged with bars that came after the break.

    Kırılmış şekiller, bilinir oldukları sırayla; öncekiyle çakışan sonraki
    atılıyor. detect() ise en iyi şekli tutuyor ve "en iyi"ye kırılımdan sonraki
    barlarla karar veriyor.
    """
    kept = []
    for f in sorted((f for f in candidates(df) if f["status"] == "broken"), key=lambda f: (f["stop"], -f["score"])):
        if not any(same_shape(f, k) for k in kept):
            kept.append(f)
    return kept


def describe(f: dict, dates: np.ndarray) -> dict:
    """A shape as the chart draws it: dates and prices instead of bar numbers."""

    # Significant digits, not decimals: adjusted prices of the 1990s are far
    # below a hundredth of a lira.
    # Ondalık değil anlamlı basamak: 1990'ların düzeltilmiş fiyatları kuruşun
    # çok altında.
    def point(x: int, price: float) -> dict:
        return {"time": str(dates[x]), "price": float(f"{price:.6g}")}

    return {
        "kind": f["kind"],
        "direction": f["direction"],
        "status": f["status"],
        "start": str(dates[f["span"][0]]),
        "end": str(dates[f["span"][1]]),
        "stop": str(dates[f["stop"]]),
        "bars": f["span"][1] - f["span"][0] + 1,
        "lines": [[point(x1, y1), point(x2, y2)] for x1, y1, x2, y2 in f["lines"]],
        "path": [point(x, y) for x, y in f["path"]],
    }


def find_formations(symbol: str, start: str, end: str) -> dict:
    symbol = symbol.upper()
    price_cache.ensure_cached(symbol)
    df = price_cache.query_range(symbol, "1900-01-01", datetime.now().strftime("%Y-%m-%d"))
    df = df.dropna(subset=["High", "Low", "Close"])
    if df.empty:
        raise ValueError("no_data")

    dates = df.index.strftime("%Y-%m-%d").to_numpy()
    first = int(np.searchsorted(dates, start))
    last = int(np.searchsorted(dates, end, side="right")) - 1
    if last - first + 1 < MIN_BARS:
        raise ValueError("min_bars", MIN_BARS)

    offset = max(0, first - CONTEXT_BARS)
    df, dates = df.iloc[offset:], dates[offset:]

    return {
        "symbol": symbol,
        "start": str(dates[first - offset]),
        "end": str(dates[last - offset]),
        "bars": last - first + 1,
        "formations": [describe(f, dates) for f in detect(df, first - offset, last - offset)],
    }
