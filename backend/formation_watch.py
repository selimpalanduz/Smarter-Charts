"""
What is taking shape on a symbol right now.

Forming: every swing is in place and only the break is missing. Possible: one
swing is missing. Half a shape is easy to find, so each possible one carries
how often the same half, on the same symbol, went on to complete and break.
Measured on 46 symbols, 27.12.2026: triangles and wedges 43-54%, head and
shoulders 18-21%. Half a double top or bottom made it 5-9% of the time, so
those are not offered.

Bir hissede şu anda ne şekilleniyor.

Oluşuyor: bütün dönüşler yerinde, yalnız kırılım eksik. Oluşabilir: bir dönüş
eksik. Yarım şekil bulmak kolay; bu yüzden her olası şekil, aynı hissede aynı
yarımın ne sıklıkta tamamlanıp kırıldığını taşıyor. 46 sembolde ölçüldü,
27.12.2026: üçgen ve takoz %43-54, omuz baş omuz %18-21. Yarım ikili tepe ya da
dip %5-9 tamamlandı; o yüzden gösterilmiyor.
"""

from datetime import datetime

import numpy as np
import pandas as pd

import price_cache
from formations import (
    BREAK_ATR,
    MAX_NECK_TILT,
    MAX_SHOULDER_GAP,
    MAX_WIDTH,
    MIN_BARS,
    MIN_WIDTH,
    SHOULDERS_MAX_WIDTH,
    SHOULDERS_MIN_WIDTH,
    SHOULDERS_ZIGZAG_ATR,
    ZIGZAG_ATR,
    Bars,
    at,
    candidates,
    classify,
    describe,
    line_through,
    same_shape,
    zigzag,
)


def _half_head_shoulders(bars: Bars, before, group) -> dict | None:
    (x1, left, side, _), (x2, n1, *_), (x3, head, *_), (x4, n2, *_) = group
    if (head - left) * side <= 0:
        return None
    neck = line_through(x2, n1, x4, n2)
    height = (head - at(neck, x3)) * side
    if height < 3 * bars.atr[x3] or abs(n2 - n1) / height > MAX_NECK_TILT:
        return None
    left_h = (left - at(neck, x1)) * side / height
    if not 0.3 <= left_h <= 0.85 or (at(neck, x1) - before[1]) * side <= 0:
        return None
    deadline = int(min(x3 + 2.5 * (x3 - x1), x1 + SHOULDERS_MAX_WIDTH))
    if deadline < x1 + SHOULDERS_MIN_WIDTH:
        return None
    low, high = max(0.3, left_h - 0.3), min(0.85, left_h + 0.3)
    gap = MAX_SHOULDER_GAP * height

    def zone(x):
        near = max((at(neck, x) + side * low * height) * side, left * side - gap)
        far = min((at(neck, x) + side * high * height) * side, left * side + gap)
        return near * side, far * side

    return {
        "kind": "head_shoulders" if side > 0 else "inverse_head_shoulders",
        "side": side,
        "deadline": deadline,
        "floor": neck,
        "zone": zone,
        "cap": head,
        "lines": [(x1, neck)],
    }


def _half_two_lines(bars: Bars, before, group) -> dict | None:
    x1, x2 = group[0][0], group[-1][0]
    side = group[0][2]
    width = x2 - x1
    if width < MIN_WIDTH:
        return None
    ends = {s: [g for g in group if g[2] == s] for s in (1, -1)}
    top, bottom = (line_through(a[0], a[1], b[0], b[1]) for a, b in (ends[1], ends[-1]))
    unit = float(bars.atr[x1 : x2 + 1].mean())
    start_h, end_h = at(top, x1) - at(bottom, x1), at(top, x2) - at(bottom, x2)
    if start_h < 3 * unit or end_h <= 0:
        return None
    kind = classify(top[0] * width / start_h, bottom[0] * width / start_h, end_h / start_h)
    if kind is None or kind == "rectangle":
        return None
    x = np.arange(x1, x2 + 1)
    inside = (bars.close[x] <= at(top, x) + 0.5 * unit) & (bars.close[x] >= at(bottom, x) - 0.5 * unit)
    if inside.mean() < 0.95:
        return None
    closing = bottom[0] - top[0]
    target, other = (top, bottom) if side > 0 else (bottom, top)
    return {
        "kind": kind,
        "side": side,
        "deadline": int(min(x2 + 0.8 * end_h / closing if closing > 0 else x2 + width, x2 + width, x1 + MAX_WIDTH)),
        "floor": other,
        "zone": lambda x: (at(target, x) - side * 0.6 * unit, at(target, x) + side * 0.6 * unit),
        "cap": None,
        "lines": [(x1, top), (x1, bottom)],
    }


HALF_SWINGS = 4
MAX_SHOWN = 3


def _live(bars: Bars, half: dict, since: int, i: int) -> bool:
    """
    Whether the missing swing could still land in its zone, seen from bar i:
    in time, not past the zone, not back through the other side.

    Eksik dönüş i barından bakınca hâlâ bölgesine düşebilir mi.
    """
    if i > half["deadline"]:
        return False
    side = half["side"]
    near, far = half["zone"](i)
    if half["cap"] is not None and (far - half["cap"]) * side > 0:
        far = half["cap"]
    if (far - near) * side <= 0:
        return False
    lead = bars.high[since + 1 : i + 1].max() if side > 0 else bars.low[since + 1 : i + 1].min()
    return (lead - far) * side <= 0 and (bars.close[i] - at(half["floor"], i)) * side > 0


def halves(bars: Bars) -> tuple[list[dict], list[dict]]:
    """
    (halves alive at the last bar, halves that were alive once and are not now).

    (Son barda yaşayan yarımlar, bir zamanlar yaşamış ve artık yaşamayanlar.)
    """
    now, past = {}, {}
    runs = [(size, _half_two_lines, MAX_WIDTH) for size in ZIGZAG_ATR]
    runs += [(size, _half_head_shoulders, SHOULDERS_MAX_WIDTH) for size in SHOULDERS_ZIGZAG_ATR]
    for size, build, longest in runs:
        swings = zigzag(bars.high, bars.low, bars.atr, size)
        for k in range(1, len(swings) - HALF_SWINGS + 1):
            group = swings[k : k + HALF_SWINGS]
            if group[-1][0] - group[0][0] > longest:
                continue
            after = k + HALF_SWINGS
            following = swings[after][3] if after < len(swings) else None
            since, seen = group[-1][0], group[-1][3]
            half = build(bars, swings[k - 1], group)
            if half is None:
                continue
            half["swings"] = tuple(s[0] for s in group)
            half["prices"] = tuple(s[1] for s in group)
            half["span"] = (group[0][0], group[-1][0])
            key = (half["kind"], half["swings"])
            if following is None and _live(bars, half, since, bars.last):
                now[key] = half
                continue
            stop = min(following or bars.last + 1, half["deadline"] + 1)
            if any(_live(bars, half, since, i) for i in range(seen, min(stop, bars.last + 1))):
                past[key] = half
    return list(now.values()), [half for key, half in past.items() if key not in now]


def _keys(found: list[dict], status: str) -> set:
    return {(f["kind"], f["swings"][:HALF_SWINGS]) for f in found if f["status"] == status and "swings" in f}


def _levels(f: dict, margin: float) -> dict:
    """
    The closes that would count as the break, by direction.

    Kırılım sayılacak kapanışlar, yöne göre.
    """
    ends = [line[3] for line in f["lines"]]
    if f["direction"]:
        return {f["direction"]: ends[0] + (margin if f["direction"] == "up" else -margin)}
    return {"up": ends[0] + margin, "down": ends[1] - margin}


def watch(df: pd.DataFrame) -> dict:
    bars = Bars(df)
    last = bars.last
    dates = df.index.strftime("%Y-%m-%d").to_numpy()
    found = candidates(df)

    forming, taken = [], []
    for f in sorted((f for f in found if f["status"] == "forming"), key=lambda f: f["score"], reverse=True):
        if not any(same_shape(f, other) for other in taken):
            taken.append(f)
            levels = _levels(f, BREAK_ATR * float(bars.atr[last]))
            forming.append({**describe(f, dates), "levels": {k: float(f"{v:.6g}") for k, v in levels.items()}})

    now, past = halves(bars)
    done, open_ended = _keys(found, "broken"), _keys(found, "forming")
    record: dict[str, list[int]] = {}
    for half in past:
        key = (half["kind"], half["swings"])
        if key not in open_ended:
            tally = record.setdefault(half["kind"], [0, 0])
            tally[0] += key in done
            tally[1] += 1

    def rate(half: dict) -> float:
        completed, total = record.get(half["kind"], (0, 0))
        return completed / total if total else 0.0

    possible = []
    for half in sorted(now, key=rate, reverse=True):
        if any(same_shape(half, other) for other in taken):
            continue
        taken.append(half)
        completed, total = record.get(half["kind"], (0, 0))
        shape = {
            "kind": half["kind"],
            "direction": None,
            "status": "possible",
            "span": half["span"],
            "stop": last,
            "lines": [(x, at(line, x), last, at(line, last)) for x, line in half["lines"]],
            "path": list(zip(half["swings"], half["prices"])) if len(half["lines"]) == 1 else [],
        }
        near, far = half["zone"](last)
        if half["cap"] is not None and (far - half["cap"]) * half["side"] > 0:
            far = half["cap"]
        low, high = sorted((near, far))
        possible.append(
            {
                **describe(shape, dates),
                "zone": {
                    "time": str(dates[last]),
                    "low": float(f"{low:.6g}"),
                    "high": float(f"{high:.6g}"),
                    "bars": half["deadline"] - last,
                    "side": "high" if half["side"] > 0 else "low",
                },
                "completed": completed,
                "started": total,
            }
        )
    return {"close": float(bars.close[last]), "forming": forming[:MAX_SHOWN], "possible": possible[:MAX_SHOWN]}


def get_watch(symbol: str) -> dict:
    symbol = symbol.upper()
    price_cache.ensure_cached(symbol)
    df = price_cache.query_range(symbol, "1900-01-01", datetime.now().strftime("%Y-%m-%d"))
    df = df.dropna(subset=["High", "Low", "Close"])
    if len(df) < MIN_BARS:
        return {"symbol": symbol, "close": None, "forming": [], "possible": []}
    return {"symbol": symbol, **watch(df)}
