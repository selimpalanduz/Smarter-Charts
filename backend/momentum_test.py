"""
Do stocks that beat XU100 over the last 3, 6 and 12 months keep beating it?

On the last trading day of every month each stock is ranked by its 3, 6 and 12
month return; the score is the average of the three ranks. Ranking by the
difference to XU100 gives the same order. The strongest and weakest fifth are
bought at the next day's close and compared with the average of all stocks over
the following month and three months.

Rules fixed before any result was read (28.12.2026):
- A stock needs 12 months of bars and a trade on the ranking day.
- "Liquid" leaves out the fifth with the lowest median turnover of 60 days.
- A daily move beyond 25% cannot happen under the exchange's limits; it is
  taken as a data error and counted as no move.
- The main reading is the combined score, liquid stocks, one month. The other
  rows only show whether it depends on those choices.

Limits: stocks that left the exchange are missing and dividends are only
included as far as the provider's prices include them.

Result, 28.12.2026, 563 stocks, 202 months: the weak side only. The weakest
fifth trailed the average stock by 0.66pp the next month (t=-3.14) and 1.96pp
over three (t=-3.75), with the same sign in all four periods. The strongest
fifth led by 0.34pp (t=1.41), which chance can explain, and about 70% of it
comes from 2024-2026. The rank correlation is zero (+0.005): the gap is in the
averages, not in how the typical stock is ordered.

Usage: python momentum_test.py [fetch]

Son 3, 6 ve 12 ayda XU100'ü geçen hisseler geçmeye devam ediyor mu?

Her ayın son işlem gününde hisseler 3, 6 ve 12 aylık getirilerine göre
sıralanıyor; puan üç sıranın ortalaması. XU100'e göre farkla sıralamak aynı
sırayı veriyor. En güçlü ve en zayıf beşte bir, ertesi günün kapanışından
alınmış sayılıp sonraki bir ve üç ayda bütün hisselerin ortalamasıyla
kıyaslanıyor.

Kurallar sonuç görülmeden sabitlendi (28.12.2026):
- Hissenin 12 aylık barı ve sıralama gününde işlemi olmalı.
- "Likit", 60 günlük medyan cirosu en düşük beşte biri dışarıda bırakıyor.
- Günlük %25'i aşan hareket borsa sınırları içinde mümkün değil; veri hatası
  sayılıp hareketsiz kabul ediliyor.
- Asıl sonuç birleşik puan, likit hisseler, bir ay. Diğer satırlar sonucun bu
  seçimlere bağlı olup olmadığını gösteriyor.

Sınırlar: borsadan çıkan hisseler yok; temettü, sağlayıcının fiyatlarında ne
kadar varsa o kadar dahil.

Sonuç, 28.12.2026, 563 hisse, 202 ay: yalnız zayıf taraf. En zayıf beşte bir
sonraki ay ortalama hissenin 0,66 puan (t=-3,14), üç ayda 1,96 puan (t=-3,75)
gerisinde kaldı; yön dört dönemde de aynı. En güçlü beşte bir 0,34 puan öndeydi
(t=1,41), bu şansla açıklanabilir ve yaklaşık %70'i 2024-2026'dan geliyor.
Sıra korelasyonu sıfır (+0,005): fark ortalamalarda, tipik hissenin
sıralanışında değil.
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

DATA_PATH = Path(__file__).parent / "data" / "momentum_prices.pkl"
START = "2009-01-01"
INDEX = "XU100"
WORKERS = 6
BATCH = 30

LOOKBACKS = {"3m": 63, "6m": 126, "12m": 252}
TURNOVER_DAYS = 60
MAX_MOVE = 0.25
SHARE = 0.2
MIN_STOCKS = 50
PERIODS = [("2010", "2014"), ("2015", "2019"), ("2020", "2023"), ("2024", "2026")]


def _get(symbol: str):
    import borsapy as bp

    for attempt in range(3):
        try:
            df = bp.Ticker(symbol).history(start=START)
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            return symbol, df[["Close", "Volume"]]
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            time.sleep(3 * (attempt + 1))
    return symbol, error


def fetch() -> None:
    """Resumable: symbols already on disk are skipped. / Diskteki semboller atlanır."""
    from volume_scanner import _load_tickers

    data = pd.read_pickle(DATA_PATH) if DATA_PATH.exists() else {}
    todo = [s for s in [INDEX, *_load_tickers()] if s not in data]
    for i in range(0, len(todo), BATCH):
        started = time.time()
        failed = []
        with ThreadPoolExecutor(WORKERS) as executor:
            for symbol, df in executor.map(_get, todo[i : i + BATCH]):
                if isinstance(df, str):
                    failed.append(f"{symbol} ({df[:80]})")
                else:
                    data[symbol] = df
        partial = DATA_PATH.with_suffix(".tmp")
        pd.to_pickle(data, partial)
        os.replace(partial, DATA_PATH)
        print(f"{len(data)} stored, {time.time() - started:.0f}s, failed: {failed or 'none'}", flush=True)
        if len(failed) == len(todo[i : i + BATCH]):
            print("a whole batch failed, stopping", flush=True)
            return


def load():
    data = pd.read_pickle(DATA_PATH)
    index = data.pop(INDEX)["Close"]
    days = index.index
    close = pd.DataFrame({s: d["Close"] for s, d in data.items()}).reindex(days)
    volume = pd.DataFrame({s: d["Volume"] for s, d in data.items()}).reindex(days)

    traded = close.notna() & (volume > 0)
    filled = close.ffill()
    moves = filled.pct_change(fill_method=None)
    errors = moves.abs() > MAX_MOVE
    moves = moves.mask(errors, 0.0)
    # Growth of one lira, on cleaned moves; empty before the first bar.
    # Temizlenmiş hareketlerle bir liranın büyümesi; ilk bardan önce boş.
    level = (1 + moves.fillna(0)).cumprod().where(filled.notna())
    turnover = (close * volume).where(traded).rolling(TURNOVER_DAYS, min_periods=30).median()
    print(f"{close.shape[1]} stocks, {days[0].date()} - {days[-1].date()}, "
          f"{int(errors.sum().sum())} moves beyond {MAX_MOVE:.0%} dropped in {int(errors.any().sum())} stocks")
    return level, traded, turnover, index


def newey_west_t(x: np.ndarray, lags: int) -> float:
    e = x - x.mean()
    n = len(x)
    var = e @ e / n
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return x.mean() / np.sqrt(var / n)


def run(level, traded, turnover, index, score: str, liquid: bool, months: int) -> pd.DataFrame:
    days = level.index
    ends = [int(np.flatnonzero(days.to_period("M") == m)[-1]) for m in days.to_period("M").unique()]
    # The current month is incomplete. / İçinde bulunulan ay tamamlanmadı.
    ends = ends[:-1]
    rows = []
    previous = {}
    for i, t in enumerate(ends[:-months] if months else ends):
        if t < max(LOOKBACKS.values()):
            continue
        entry, leave = t + 1, ends[i + months] + 1
        past = {k: level.iloc[t] / level.iloc[t - n] - 1 for k, n in LOOKBACKS.items()}
        ok = traded.iloc[t] & past["12m"].notna()
        if liquid:
            value = turnover.iloc[t].where(ok)
            ok &= value.rank(pct=True) > SHARE
        names = ok.index[ok]
        if len(names) < MIN_STOCKS:
            continue
        ranks = pd.DataFrame({k: v[names].rank(pct=True) for k, v in past.items()})
        points = ranks.mean(axis=1) if score == "all" else ranks[score]
        place = points.rank(pct=True, method="first")
        ahead = level.iloc[leave][names] / level.iloc[entry][names] - 1
        strong, weak = place.index[place > 1 - SHARE], place.index[place <= SHARE]
        row = {"date": days[t], "stocks": len(names), "mean": ahead.mean(),
               "strong": ahead[strong].mean(), "weak": ahead[weak].mean(),
               "index": index.iloc[leave] / index.iloc[entry] - 1,
               "corr": place.corr(ahead.rank())}
        for q in range(5):
            row[f"q{q + 1}"] = ahead[(place > q / 5) & (place <= (q + 1) / 5)].mean() - row["mean"]
        for side, members in (("strong", set(strong)), ("weak", set(weak))):
            if side in previous:
                row[f"{side}_new"] = 1 - len(members & previous[side]) / len(members)
            previous[side] = members
        rows.append(row)
    return pd.DataFrame(rows).set_index("date")


def line(label: str, frame: pd.DataFrame, months: int) -> None:
    parts = []
    for side in ("strong", "weak"):
        gap = (frame[side] - frame["mean"]).to_numpy()
        parts.append(f"{side} {gap.mean() * 100:+5.2f}% t={newey_west_t(gap, max(months - 1, 0)):+5.2f} "
                     f"better {np.mean(gap > 0) * 100:3.0f}%")
    print(f"{label:<26} n={len(frame):3d}  " + "   ".join(parts))


def main() -> None:
    level, traded, turnover, index = load()
    args = (level, traded, turnover, index)

    frame = run(*args, "all", True, 1)
    print(f"\nMAIN: combined, liquid, next month; stocks per month {frame.stocks.min()}-{frame.stocks.max()}")
    line("vs average stock", frame, 1)
    print("fifths, weak to strong:   " + "  ".join(f"{frame[f'q{q}'].mean() * 100:+5.2f}%" for q in range(1, 6)))
    for side in ("strong", "weak"):
        gap = (frame[side] - frame["index"]).to_numpy()
        print(f"{side} vs XU100           {gap.mean() * 100:+5.2f}% t={newey_west_t(gap, 0):+5.2f}")
    gap = (frame["mean"] - frame["index"]).to_numpy()
    print(f"average stock vs XU100    {gap.mean() * 100:+5.2f}% t={newey_west_t(gap, 0):+5.2f}")
    print(f"rank correlation          {frame['corr'].mean():+.3f} t={newey_west_t(frame['corr'].to_numpy(), 0):+5.2f}")
    print(f"replaced each month: strong {frame.strong_new.mean():.0%}, weak {frame.weak_new.mean():.0%}")
    for a, b in PERIODS:
        line(f"  {a}-{b}", frame.loc[a:b], 1)

    print("\nOTHER CHOICES")
    for months in (1, 3):
        for liquid in (True, False):
            for score in ("all", *LOOKBACKS):
                line(f"{score} {'liquid' if liquid else 'every'} {months}m", run(*args, score, liquid, months), months)


if __name__ == "__main__":
    fetch() if sys.argv[1:] == ["fetch"] else main()
