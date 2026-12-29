"""
Do support/resistance zones hold better where the cost profile peaks as well?

Neither tool beat ordinary levels on its own (see sr_zones.py, shelf_test.py).
This tests the levels where the two agree, on the current members of BIST 100
and, within them, BIST 30.

Rules fixed before any result was read (29.12.2026):
- Every 120 bars, zones and profile are computed from the past 500 bars only and
  tested on the next 120, so no two test windows overlap.
- Both are built as on the chart: sr_zones.find_sr_levels, and 80 price bins
  with no decay. A peak is a local maximum of the 3-bin average standing out by
  at least a tenth of the heaviest bin.
- A zone coincides when a peak lies inside it or within one bin of its edge.
- Only zones 5-25% away from price count; approaches are judged by
  anchors._episodes, as in shelf_test.py.
- Main reading, BIST 100: hold rate of coinciding zones minus lone zones,
  compared within the same side and distance band. It passes only if the 95%
  interval is above zero and coinciding zones also beat plain levels, which sit
  at a similar distance with neither a zone nor a peak on them.
- Intervals resample whole stocks, and separately whole quarters, because
  stocks move together; the wider one counts.
- Windows holding a daily move beyond 25% are skipped as data errors.

Limits: today's members are used for all years, so stocks that fell out of the
index are missing.

Result, 29.12.2026, 97 stocks, 2528 windows: not passed. Coinciding zones held
45.0% of approaches, lone zones 43.0% (+1.9pp, interval -1.1 to +4.8), plain
levels 47.6%. BIST 30 reads the same: 44.4%, 42.1%, 44.1%. Zones sit on a peak
less often than at random places (13.5% against 18.6%): they mark where price
turned, the profile peaks where it stayed. Checked afterwards: a looser peak
(prominence 0.03) lifts the lead over lone zones to +3.4pp (+0.4 to +6.3), but
no definition tried (0.03, 0.10, 0.20) beats plain levels.

Run again the same day after sr_zones.py changed how it groups swings: still not
passed (BIST 100: 44.9%, 43.4%, 47.8%; BIST 30: 44.5%, 42.1%, 46.0%).

Usage: python overlap_test.py [fetch]

Destek/direnç bölgeleri, maliyet profilinin de tepe yaptığı yerde daha iyi
tutuyor mu?

İki araç da tek başına sıradan seviyeleri geçemedi (bkz. sr_zones.py,
shelf_test.py). Burada ikisinin çakıştığı seviyeler, bugünkü BIST 100 üyeleri ve
onların içinde BIST 30 üzerinde test ediliyor.

Kurallar sonuç görülmeden sabitlendi (29.12.2026):
- Her 120 barda bir, bölgeler ve profil yalnız geçmiş 500 bardan hesaplanıp
  sonraki 120 barda sınanıyor; test pencereleri birbirine binmiyor.
- İkisi de grafikteki gibi kuruluyor: sr_zones.find_sr_levels ve sönümlemesiz
  80 fiyat kutusu. Tepe, 3 kutuluk ortalamanın en ağır kutunun en az onda biri
  kadar öne çıkan yerel en yükseği.
- Bölgenin içinde ya da kenarına en çok bir kutu uzakta tepe varsa çakışıyor.
- Yalnız fiyata %5-25 uzaklıktaki bölgeler sayılıyor; yaklaşmaları,
  shelf_test.py'deki gibi anchors._episodes değerlendiriyor.
- Asıl sonuç, BIST 100: çakışan bölgelerin tutma oranı eksi yalnız bölgelerinki,
  aynı yön ve uzaklık diliminde. Ancak %95 aralığı sıfırın üstündeyse ve
  çakışanlar, benzer uzaklıkta üstünde ne bölge ne tepe olan sade seviyeleri de
  geçiyorsa kabul ediliyor.
- Aralıklar hisseleri, ayrıca çeyrekleri bütün olarak yeniden örnekliyor, çünkü
  hisseler birlikte hareket ediyor; geniş olanı geçerli.
- İçinde %25'i aşan günlük hareket olan pencereler veri hatası sayılıp atlanıyor.

Sınır: bütün yıllar için bugünkü üyeler kullanılıyor; endeksten çıkanlar yok.

Sonuç, 29.12.2026, 97 hisse, 2528 pencere: geçmedi. Çakışan bölgeler
yaklaşmaların %45,0'ında tuttu, yalnız bölgeler %43,0'ında (+1,9 puan, aralık
-1,1 ile +4,8), sade seviyeler %47,6'sında. BIST 30 aynı: %44,4, %42,1, %44,1.
Bölgeler tepeye rastgele yerlerden daha seyrek denk geliyor (%13,5'e karşı
%18,6): bölge fiyatın döndüğü yeri, profil tepesi oyalandığı yeri gösteriyor.
Sonradan bakıldı: gevşek tepe tanımı (0,03) yalnız bölgelere farkı +3,4 puana
çıkarıyor (+0,4 ile +6,3), ama denenen hiçbir tanım (0,03, 0,10, 0,20) sade
seviyeleri geçmiyor.

Aynı gün, sr_zones.py'nin dönüşleri gruplama biçimi değişince yeniden koşuldu:
yine geçmedi (BIST 100: %44,9, %43,4, %47,8; BIST 30: %44,5, %42,1, %46,0).
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

import anchors
from cost_profile import BINS, CLIP_HIGH, CLIP_LOW, _distribute
from sr_zones import find_sr_levels

DATA_PATH = Path(__file__).parent / "data" / "overlap_prices.pkl"
START = "2009-01-01"
WORKERS = 4

PAST_BARS = 500
FORWARD_BARS = 120
MIN_DIST, MAX_DIST = 0.05, 0.25
DISTANCE_BANDS = [0.05, 0.10, 0.15, 0.25]
PEAK_PROMINENCE = 0.10
MATCH_TOL = 0.25
MAX_MOVE = 0.25
DRAWS = 4000
SEED = 20261229


def _get(symbol):
    import borsapy as bp

    for attempt in range(3):
        try:
            df = bp.Ticker(symbol).history(start=START)
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            return symbol, df[["Open", "High", "Low", "Close", "Volume"]]
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            time.sleep(3 * (attempt + 1))
    return symbol, error


def fetch():
    """Resumable: symbols already on disk are skipped. / Diskteki semboller atlanır."""
    import borsapy as bp

    data = pd.read_pickle(DATA_PATH) if DATA_PATH.exists() else {"prices": {}}
    data["bist100"] = sorted(bp.Index("XU100").component_symbols)
    data["bist30"] = sorted(bp.Index("XU030").component_symbols)
    todo = [s for s in data["bist100"] if s not in data["prices"]]
    failed = []
    with ThreadPoolExecutor(WORKERS) as executor:
        for symbol, df in executor.map(_get, todo):
            if isinstance(df, str):
                failed.append(f"{symbol} ({df[:80]})")
            else:
                data["prices"][symbol] = df
    pd.to_pickle(data, DATA_PATH)
    print(f"{len(data['prices'])} stored, failed: {failed or 'none'}")


def profile_peaks(past):
    """Peak prices of the profile, and the width of one bin."""
    low, high, volume = (past[c].to_numpy(float) for c in ("Low", "High", "Volume"))
    close = float(past["Close"].iloc[-1])
    floor = min(float(np.percentile(low, CLIP_LOW)), close)
    ceiling = max(float(np.percentile(high, CLIP_HIGH)), close)
    edges = np.linspace(floor, ceiling, BINS + 1)
    weight = _distribute(np.clip(low, floor, ceiling), np.clip(high, floor, ceiling), volume, edges)
    smooth = np.convolve(np.pad(weight, 1), np.ones(3) / 3, mode="valid")
    # Padded so that a peak in the first or last bin is still a peak.
    # İlk ya da son kutudaki tepe de tepe sayılsın diye dolgulu.
    found, _ = find_peaks(np.pad(smooth, 1), prominence=PEAK_PROMINENCE * smooth.max())
    centers = (edges[:-1] + edges[1:]) / 2
    return centers[found - 1], float(edges[1] - edges[0])


def coincides(low, high, peaks, bin_width):
    return bool(np.any((peaks >= low - bin_width) & (peaks <= high + bin_width)))


def outcomes(forward, level, above):
    arr = np.full(len(forward), level)
    high, low, close = (forward[c].to_numpy(float) for c in ("High", "Low", "Close"))
    broke = [b for _, b in anchors._episodes(high, low, close, arr, from_below=above)]
    return broke.count(False), broke.count(True)


def collect(data):
    rng = np.random.default_rng(SEED)
    rows, chance = [], []
    windows = skipped = 0
    for symbol in data["bist100"]:
        df = data["prices"].get(symbol)
        if df is None:
            continue
        df = df.dropna()
        df = df[(df["Volume"] > 0) & (df["High"] >= df["Low"]) & (df["Low"] > 0)]
        moves = df["Close"].pct_change().abs().to_numpy()
        for t in range(PAST_BARS, len(df) - FORWARD_BARS + 1, FORWARD_BARS):
            if np.nanmax(moves[t - PAST_BARS + 1 : t + FORWARD_BARS]) > MAX_MOVE:
                skipped += 1
                continue
            windows += 1
            past, forward = df.iloc[t - PAST_BARS : t], df.iloc[t : t + FORWARD_BARS]
            close = float(past["Close"].iloc[-1])
            peaks, width = profile_peaks(past)
            sides = find_sr_levels(past)
            zones = [z for side in sides for z in side]
            base = {"symbol": symbol, "quarter": str(df.index[t].to_period("Q"))}

            for above, side in zip((True, False), sides):
                for zone in side:
                    level = zone["mean"]
                    dist = abs(level / close - 1)
                    if not MIN_DIST <= dist <= MAX_DIST:
                        continue
                    hit = coincides(zone["min"], zone["max"], peaks, width)

                    # The same zone moved to a random place at a permitted distance on its side.
                    # Aynı bölge, kendi yönünde izin verilen uzaklıkta rastgele bir yere taşınmış.
                    shift = close * (1 + (1 if above else -1) * rng.uniform(MIN_DIST, MAX_DIST, 20)) - level
                    chance.append({**base, "zone": hit, "random": np.mean(
                        [coincides(zone["min"] + s, zone["max"] + s, peaks, width) for s in shift])})

                    held, broke = outcomes(forward, level, above)
                    row = {**base, "above": above, "dist": dist}
                    rows.append({**row, "kind": "both" if hit else "lone", "held": held, "broke": broke})
                    if not hit:
                        continue
                    for d in rng.uniform(max(MIN_DIST, dist * (1 - MATCH_TOL)), min(MAX_DIST, dist * (1 + MATCH_TOL)), 50):
                        plain = close * (1 + d if above else 1 - d)
                        clear = all(not z["min"] - width <= plain <= z["max"] + width for z in zones)
                        if clear and not coincides(plain, plain, peaks, width):
                            held, broke = outcomes(forward, plain, above)
                            rows.append({**row, "dist": d, "kind": "plain", "held": held, "broke": broke})
                            break
    print(f"{windows} windows, {skipped} skipped for moves beyond {MAX_MOVE:.0%}")
    return pd.DataFrame(rows), pd.DataFrame(chance)


def difference(counts):
    """
    Hold rate of the first kind minus the second within each stratum, averaged
    with Mantel-Haenszel weights. counts: draws x strata x kind x (held, broke).
    """
    total = counts.sum(axis=-1)
    n = total.sum(axis=-1)
    weight = np.divide(total[..., 0] * total[..., 1], n, out=np.zeros_like(n), where=n > 0)
    rate = np.divide(counts[..., 0], total, out=np.zeros_like(total), where=total > 0)
    return ((rate[..., 0] - rate[..., 1]) * weight).sum(axis=-1) / weight.sum(axis=-1)


def interval(rows, first, second, cluster):
    rows = rows[rows["kind"].isin([first, second])]
    units = pd.factorize(rows[cluster])[0]
    band = np.digitize(rows["dist"], DISTANCE_BANDS[1:-1])
    stratum = band * 2 + rows["above"].to_numpy(int)
    kind = (rows["kind"] == second).to_numpy(int)
    counts = np.zeros((units.max() + 1, 2 * (len(DISTANCE_BANDS) - 1), 2, 2))
    np.add.at(counts, (units, stratum, kind, 0), rows["held"].to_numpy(float))
    np.add.at(counts, (units, stratum, kind, 1), rows["broke"].to_numpy(float))
    rng = np.random.default_rng(SEED + 1)
    picks = rng.multinomial(len(counts), np.full(len(counts), 1 / len(counts)), size=DRAWS)
    draws = difference(np.tensordot(picks, counts, axes=1))
    return float(difference(counts.sum(axis=0))), np.percentile(draws, [2.5, 97.5])


def report(label, rows, chance):
    print(f"\n=== {label}: {rows['symbol'].nunique()} stocks ===")
    print(f"zones on a peak {chance['zone'].mean():.1%}, same zones at random places {chance['random'].mean():.1%}")
    for kind in ("both", "lone", "plain"):
        part = rows[rows["kind"] == kind]
        held, broke = part["held"].sum(), part["broke"].sum()
        print(f"{kind:<6} levels={len(part):5d} approaches={held + broke:5d} held={held / (held + broke):.1%}")
    for name, part in (("all", rows), ("resistance", rows[rows["above"]]), ("support", rows[~rows["above"]])):
        for second in ("lone", "plain"):
            line = f"{name:<11}both - {second:<6}"
            for cluster in ("symbol", "quarter"):
                diff, (lo, hi) = interval(part, "both", second, cluster)
                line += f" {diff * 100:+5.1f}pp [{lo * 100:+5.1f},{hi * 100:+5.1f}] by {cluster}"
            print(line)


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
    else:
        stored = pd.read_pickle(DATA_PATH)
        all_rows, all_chance = collect(stored)
        report("BIST 100", all_rows, all_chance)
        big = stored["bist30"]
        report("BIST 30", all_rows[all_rows["symbol"].isin(big)], all_chance[all_chance["symbol"].isin(big)])
