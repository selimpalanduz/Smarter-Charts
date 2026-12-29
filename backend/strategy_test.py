"""
Is there a simple entry rule that wins 60-70% of its trades and makes money?

A hit rate alone proves nothing: a near target with a far stop wins often for
any entry, random ones included. A rule therefore has to beat ordinary entries
that use the same exit.

Rules fixed before any result was read (29.12.2026):
- Each day the pool is the 100 stocks with the highest median turnover of the
  last 60 days, so past pools do not depend on today's index members.
- The signal uses closes up to day t; the trade opens at the close of t+1.
  A signal repeated within 5 trading days on the same stock counts once.
- Round trip cost is 0.4%. A win is a trade above zero after cost.
- Exits: 5 days, 20 days, or +5% target / -10% stop / 20 days at most, judged
  on closes.
- Controls: "any day" is every stock and day of the pool with the same exit;
  "same day" is the pool's average for the same entry day and exit, which is
  zero by construction for rules that buy the whole pool.
- Entry rules are chosen on 2010-2018 only: at least 200 trades, 60% wins,
  positive average, above both controls. 2019-2026 then judges the chosen ones
  by the same conditions, plus t > 2 over months against "any day".

Limits: stocks that left the exchange are missing; prices are the provider's.

Result, 29.12.2026: no entry rule passed. Four of 51 combinations were chosen on
2010-2018 and all failed on 2019-2026. Any stock on any day already wins 63.4%
with +5/-10 in 2019-2026. Buying after XU100 falls 7% in 5 days came closest
(68.7%, then 67.1%), but not reliably above any day (t=0.7), and on XU100 itself
in 1990-2009 it won 61.1% against 63.5% on any day.

One rule works as a warning, noticed after the results were read: a stock that
falls more than 9% in a day trails the pool over the next 20 days, by 2.4pp in
2010-2018 (t=-5.5) and 3.8pp in 2019-2022 and 2023-2026. When XU100 itself did
not fall 3% that day, 64-71% of these stocks trailed the pool's average, against
55-57% of all stocks. sharp_falls() prints this.

Checked on stocks not looked at before (30.12.2026): ranks 101-250 by turnover
show the same in all three periods (64-69% against 58-60%); below rank 250 it is
not reliable. In days 21-40 most of the gap is gone. sharp_fall.py marks such
stocks in the app.

2019-2026 was already seen by momentum_test.py, for the momentum rules only.

Usage: python strategy_test.py (prices from momentum_test.py fetch)

İşlemlerinin %60-70'ini kazanan ve para da kazandıran basit bir alım kuralı var mı?

Yüksek isabet tek başına bir şey göstermiyor: yakın hedef ve uzak zarar-kes,
rastgele alımı da sık kazandırır. Kural, aynı çıkışı kullanan sıradan alımları
geçmek zorunda. Kurallar sonuç görülmeden sabitlendi; seçim 2010-2018'de, sınav
2019-2026'da. Havuz, o günün cirosu en yüksek 100 hissesi; masraf gidiş dönüş %0,4.

Sonuç, 29.12.2026: geçen alım kuralı yok. 51 birleşimden dördü seçildi, dördü de
sınavda kaldı. 2019-2026'da +5/-10 ile rastgele alım zaten %63,4 kazanıyor.
Uyarı olarak çalışan tek kural (sonuçlardan sonra fark edildi): bir günde %9'dan
çok düşen hisse sonraki 20 günde havuzun 2,4-3,8 puan gerisinde kalıyor. O gün
XU100 %3 düşmediyse bu hisselerin %64-71'i ortalamanın gerisinde; bütün
hisselerde bu oran %55-57.

Daha önce bakılmamış hisselerde (30.12.2026): ciroda 101-250. sıradakilerde üç
dönemde de aynı (%64-69'a karşı %58-60); 250'nin altında güvenilir değil. 21-40.
günlerde farkın çoğu kayboluyor. sharp_fall.py bu hisseleri uygulamada işaretliyor.
"""

import numpy as np
import pandas as pd

import momentum_test

POOL = 100
COST = 0.004
REPEAT_DAYS = 5
SPLIT = "2019-01-01"
MIN_TRADES = 200
MIN_WINS = 0.60


def outcomes(level: np.ndarray, days: int, target=None, stop=None) -> np.ndarray:
    """Net result of a trade signalled on each day. / Her günün sinyalinin net sonucu."""
    n = len(level)
    out = np.full(level.shape, np.nan)
    entry = level[1:]
    still = np.isfinite(entry)
    for k in range(1, days + 1):
        gain = np.full(entry.shape, np.nan)
        gain[: n - 1 - k] = level[1 + k:] / entry[: n - 1 - k] - 1
        done = still & np.isfinite(gain)
        if k < days:
            if target is None:
                continue
            done &= (gain >= target) | (gain <= -stop)
        out[:-1][done] = gain[done] - COST
        still &= ~done
    return out


def rsi(level: pd.DataFrame, n: int) -> pd.DataFrame:
    move = level.diff()
    up = move.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-move.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 * up / (up + down)


def signals(level, volume, index) -> dict[str, pd.DataFrame]:
    move = level.pct_change(fill_method=None)
    sma = {n: level.rolling(n).mean() for n in (5, 20, 50, 200)}
    up = level > sma[200]
    wide = lambda s: pd.DataFrame(np.repeat(s.to_numpy()[:, None], level.shape[1], 1), level.index, level.columns)
    index_5d = index.pct_change(5)
    bull = wide(index > index.rolling(200).mean())
    busy = volume > 2 * volume.shift(1).rolling(20).mean()
    high20 = level >= level.rolling(20).max()
    high252 = level >= level.rolling(252).max()
    noise = move.rolling(20).std()
    calm = noise.shift(1) <= noise.shift(1).rolling(252).quantile(0.1)
    past = {n: level.pct_change(n, fill_method=None) for n in (5, 21, 126, 252)}
    versus = past[5].sub(index_5d, axis=0)
    month = pd.Series(level.index.to_period("M"), level.index)
    turn = month != month.shift(-2)
    turn.iloc[-2:] = False
    strong = past[126].rank(axis=1, pct=True) > 0.8
    return {
        "dip in uptrend": (rsi(level, 2) < 10) & up,
        "dip in uptrend, market up": (rsi(level, 2) < 10) & up & bull,
        "dip in downtrend": (rsi(level, 2) < 10) & ~up,
        "RSI14 below 30": rsi(level, 14) < 30,
        "10% behind XU100 in 5 days": versus < -0.10,
        "market fell 7% in 5 days": wide(index_5d < -0.07),
        "market fell 7%, stock in uptrend": wide(index_5d < -0.07) & up,
        "20-day high, twice the volume": high20 & busy,
        "one-year high": high252,
        "one-year high, twice the volume": high252 & busy,
        "breakout from a calm month": calm & high20,
        "rise above 9% in a day": move > 0.09,
        "fall above 9% in a day": move < -0.09,
        "strong 6 months, back at SMA50": strong & (level < sma[50]) & up,
        "strong 6 months, market up": strong & bull,
        "turn of the month": wide(turn),
        "calmest fifth, uptrend": (noise.rank(axis=1, pct=True) <= 0.2) & up,
    }


def measure(mask, result, same_day, any_day, months) -> dict:
    row, col = np.nonzero(mask & np.isfinite(result))
    if len(row) == 0:
        return {"trades": 0}
    r = result[row, col]
    gap = pd.Series(r - any_day).groupby(months[row]).mean()
    same = pd.Series(r - same_day[row]).groupby(months[row]).mean()
    return {
        "trades": len(r), "wins": np.mean(r > 0), "mean": r.mean(), "median": np.median(r),
        "over_any": r.mean() - any_day, "over_same": np.mean(r - same_day[row]),
        "t": gap.mean() / (gap.std(ddof=1) / np.sqrt(len(gap))) if len(gap) > 2 else np.nan,
        "t_same": same.mean() / (same.std(ddof=1) / np.sqrt(len(same))) if same.std(ddof=1) > 1e-9 else np.nan,
        "months": len(gap),
    }


def sharp_falls(level, index, pool, months, ranks: str) -> None:
    """How often a stock trails the pool in the 20 days after a sharp fall. / Sert düşüş sonrası 20 gün."""
    fell = level.pct_change(fill_method=None) < -0.09
    fell &= ~(fell.shift(1, fill_value=False).rolling(REPEAT_DAYS).max().fillna(0) > 0)
    result = np.where(pool, outcomes(level.to_numpy(), 20), np.nan)
    valid = np.isfinite(result)
    gap = result - (np.nansum(result, 1) / np.maximum(valid.sum(1), 1))[:, None]
    calm = (index.pct_change() > -0.03).to_numpy()[:, None]
    print(f"\nafter a fall above 9% in a day, 20 days against the pool, turnover ranks {ranks}")
    for a, b in (("2010", "2018"), ("2019", "2022"), ("2023", "2026")):
        inside = ((level.index >= a) & (level.index <= f"{b}-12-31"))[:, None]
        usual = np.mean(gap[valid & inside] < 0)
        for label, mask in (("all", fell.to_numpy()), ("XU100 above -3%", fell.to_numpy() & calm)):
            row, col = np.nonzero(mask & valid & inside)
            g = gap[row, col]
            m = pd.Series(g).groupby(months[row]).mean()
            print(f"{a}-{b}  {label:<16} n={len(g):4d}  {g.mean():+.2%}  "
                  f"t={m.mean() / (m.std(ddof=1) / np.sqrt(len(m))):+.1f}  trail {np.mean(g < 0):.1%} (all stocks {usual:.1%})")


def main() -> None:
    data = pd.read_pickle(momentum_test.DATA_PATH)
    level, traded, turnover, index = momentum_test.load()
    volume = pd.DataFrame({s: data[s]["Volume"] for s in level.columns}).reindex(level.index)
    pool = (turnover.where(traded).rank(axis=1, ascending=False) <= POOL).to_numpy()
    dates = level.index
    months = np.array(dates.to_period("M").astype(str))
    periods = {"2010-2018": (dates >= "2010-01-01") & (dates < SPLIT), "2019-2026": dates >= SPLIT}

    marks = {}
    for name, signal in signals(level, volume, index).items():
        signal = signal.fillna(False).astype(bool)
        recent = signal.shift(1, fill_value=False).rolling(REPEAT_DAYS).max().fillna(0) > 0
        marks[name] = (signal & ~recent).to_numpy() & pool

    prices = level.to_numpy()
    exits = {"5 days": outcomes(prices, 5), "20 days": outcomes(prices, 20),
             "+5/-10": outcomes(prices, 20, 0.05, 0.10)}
    rows = []
    for exit_name, result in exits.items():
        pooled = np.where(pool, result, np.nan)
        with np.errstate(all="ignore"):
            counts = np.isfinite(pooled).sum(1)
            same_day = np.nansum(pooled, 1) / np.where(counts, counts, np.nan)
        for period, inside in periods.items():
            base = pooled[inside][np.isfinite(pooled[inside])]
            print(f"any day  {exit_name:<8}{period}  wins {np.mean(base > 0):.1%}  mean {base.mean():+.2%}")
            for name, mask in marks.items():
                rows.append({"rule": name, "exit": exit_name, "period": period, "base_wins": np.mean(base > 0),
                             **measure(mask & inside[:, None], result, same_day, base.mean(), months)})
    table = pd.DataFrame(rows).set_index(["rule", "exit", "period"])
    passed = ((table.trades >= MIN_TRADES) & (table.wins >= MIN_WINS) & (table["mean"] > 0)
              & (table.over_any > 0) & (table.over_same > -1e-9) & (table.wins > table.base_wins))
    view = table.copy()
    for c in ("wins", "base_wins", "mean", "median", "over_any", "over_same"):
        view[c] = (view[c] * 100).round(2)
    view["passed"] = passed
    pd.set_option("display.width", 220, "display.max_rows", 200)
    for period in periods:
        print(f"\n{period}\n", view.xs(period, level="period").round(2).to_string())
    chosen = [k[:2] for k in passed[passed].index if k[2] == "2010-2018"]
    print("\nchosen on 2010-2018:", chosen or "none")
    for key in chosen:
        final = table.loc[(*key, "2019-2026")]
        print(key, "PASSED" if passed[(*key, "2019-2026")] and final.t > 2 else "failed", final.round(4).to_dict())

    rank = turnover.where(traded).rank(axis=1, ascending=False).to_numpy()
    for low, high in ((1, 100), (101, 250), (251, 999)):
        sharp_falls(level, index, (rank >= low) & (rank <= high), months, f"{low}-{high}")


if __name__ == "__main__":
    main()
