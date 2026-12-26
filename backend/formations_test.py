"""
Do the formations in formations.py say anything about what comes next?

Two questions, both against a control:
1. Are the shapes more common in real prices than in the same bars shuffled
   into a random order?
2. After a break, does price go the shape's way more than it does after an
   ordinary bar of the same symbol?

Entry is the close of the bar where both the shape and its break were known.
Symbols, not events, are the sample. The shapes' thresholds were fixed before
any result was read.

Result, 26.12.2026, 178 symbols, about five years: nothing. 4212 shapes in real
prices against 4531 in the shuffled bars. Breaks run +0.60% over the symbol's
usual 5 days, but an ordinary 20-day break runs further: against those the
shapes come to -0.60% at 5 days, -2.05% at 20 and +0.04% at 60. The inverse
head and shoulders stands out at 20 days (+4.5%, p=0.054), which some lines
out of forty are expected to do. The screen says the shapes are not a forecast.

formations.py'deki formasyonlar sonrası hakkında bir şey söylüyor mu?

İki soru, ikisi de kontrole karşı: (1) şekiller gerçek fiyatta, aynı barların
rastgele sıraya dizilmiş halinden daha mı sık; (2) kırılımdan sonra fiyat
şeklin yönüne, aynı sembolün sıradan bir barından sonrakinden daha mı çok
gidiyor. Örneklem olay değil sembol.

Sonuç, 26.12.2026, 178 sembol, yaklaşık beş yıl: yok. Gerçek fiyatta 4212,
karıştırılmış barlarda 4531 şekil. Kırılım sembolün olağan 5 gününün %0,60
üstünde, ama sıradan 20 günlük kırılım daha da ileri gidiyor: ona göre fark 5
günde -%0,60, 20 günde -%2,05, 60 günde +%0,04. Ters omuz baş omuz 20 günde
sivriliyor (+%4,5, p=0,054); kırka yakın satırdan birkaçının bunu yapması zaten
bekleniyor. Ekranda şekillerin tahmin olmadığı yazıyor.
"""

import collections
import multiprocessing
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import price_cache
from formations import MAX_OVERLAP, candidates, detect, overlap
from shelf_test import SEED, boot_ci, wilcoxon

YEARS_BARS = 1250            # about five years
HORIZONS = (5, 20, 60)
MIN_EVENTS = 3


def shuffled(df: pd.DataFrame, rng) -> pd.DataFrame:
    """The same bars, each relative to the close before it, in random order."""
    o, h, l, c = (np.log(df[k].to_numpy(float)) for k in ("Open", "High", "Low", "Close"))
    prev = c[:-1]
    order = rng.permutation(len(prev))
    steps = [(x[1:] - prev)[order] for x in (o, h, l, c)]
    base = np.concatenate([[c[0]], c[0] + np.cumsum(steps[3])])[:-1]
    return pd.DataFrame({k: np.exp(base + s) for k, s in zip(("Open", "High", "Low", "Close"), steps)})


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
        if all(overlap(f["span"], k["span"]) <= MAX_OVERLAP for k in kept):
            kept.append(f)
    return kept


def follow(df: pd.DataFrame) -> list[tuple]:
    """
    (kind, horizon, move, move over ordinary breaks) per break and horizon,
    signed by the break's direction. Ordinary breaks are closes past the prior
    20 closes, the same way, in the same symbol, with no shape breaking near.

    Sıradan kırılım: aynı sembolde, aynı yönde, önceki 20 kapanışı geçen ve
    yakınında şekil kırılmayan kapanış.
    """
    close = np.log(df["Close"].to_numpy(float))
    events = as_seen(df)
    near = np.zeros(len(close), dtype=bool)
    for f in events:
        near[max(0, f["stop"] - 5) : f["stop"] + 6] = True
    prior = pd.Series(close).shift(1).rolling(20)
    plain = {"up": (close > prior.max().to_numpy()) & ~near, "down": (close < prior.min().to_numpy()) & ~near}
    rows = []
    for h in HORIZONS:
        ahead = np.full(len(close), np.nan)
        ahead[:-h] = close[h:] - close[:-h]
        usual = np.nanmean(ahead)
        control = {side: np.nanmean(ahead[mask]) if np.isfinite(ahead[mask]).any() else np.nan for side, mask in plain.items()}
        for f in events:
            move = ahead[f["stop"]]
            if np.isfinite(move):
                sign = 1 if f["direction"] == "up" else -1
                rows.append((f["kind"], h, sign * (move - usual), sign * (move - control[f["direction"]])))
    return rows


def study(symbol: str):
    df = price_cache.query_range(symbol, "1990-01-01", "2026-12-31")
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[(df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)].iloc[-YEARS_BARS:]
    if len(df) < 500:
        return None
    fake = shuffled(df, np.random.default_rng([SEED, *symbol.encode()]))
    return symbol, [f["kind"] for f in detect(df)], [f["kind"] for f in detect(fake)], follow(df), follow(fake)


def report(title: str, tables: list, column: int, kinds: list[str]) -> None:
    rng = np.random.default_rng(SEED + 1)
    print("\n--- %s ---" % title)
    for name in kinds:
        for h in HORIZONS:
            means, wins, total = [], 0, 0
            for rows in tables:
                moves = [r[column] for r in rows if r[1] == h and name in ("all", r[0]) and np.isfinite(r[column])]
                wins += sum(v > 0 for v in moves)
                total += len(moves)
                if len(moves) >= (MIN_EVENTS if name == "all" else 1):
                    means.append(float(np.mean(moves)))
            stat = wilcoxon(means)
            if stat is None:
                continue
            lo, hi = boot_ci(means, rng)
            print("%-24s %2dd  events=%4d symbols=%3d  mean=%+6.2f%%  CI=[%+6.2f,%+6.2f]  right=%4.1f%%  p=%.4f"
                  % (name, h, total, stat[2], np.mean(means) * 100, lo * 100, hi * 100, 100 * wins / total, stat[1]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    conn = sqlite3.connect(Path(__file__).parent / "data" / "prices.db")
    symbols = [s for (s,) in conn.execute("SELECT DISTINCT symbol FROM prices ORDER BY symbol") if s != "XU100"]
    conn.close()
    with multiprocessing.Pool(max(1, multiprocessing.cpu_count() // 2)) as pool:
        results = [r for r in pool.imap_unordered(study, symbols, chunksize=4) if r]
    results.sort()

    real = collections.Counter(k for _, kinds, *_ in results for k in kinds)
    fake = collections.Counter(k for _, _, kinds, *_ in results for k in kinds)
    print("%d symbols\n%-24s %6s %9s" % (len(results), "count", "real", "shuffled"))
    for kind in sorted(real | fake):
        print("%-24s %6d %9d" % (kind, real[kind], fake[kind]))
    print("%-24s %6d %9d" % ("all", real.total(), fake.total()))

    report("placebo: shuffled bars, over the symbol's usual move", [r[4] for r in results], 2, ["all"])
    report("real, over the symbol's usual move", [r[3] for r in results], 2, ["all"])
    report("real, over ordinary 20-day breaks", [r[3] for r in results], 3, ["all", *sorted(real)])
