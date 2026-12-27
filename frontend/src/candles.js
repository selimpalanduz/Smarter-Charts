// Candlestick patterns: one to three bars that show who had the upper hand
// that day. The same bar means nothing without a run before it, so each one
// asks for a clear move into it first.
// Mum formasyonları: o gün kimin baskın olduğunu gösteren bir ile üç bar.
// Aynı bar, öncesinde bir hareket yoksa bir şey söylemiyor; bu yüzden hepsi
// önce belirgin bir gidiş arıyor.
//
// Measured 28.12.2026 on cached symbols since 2016: one mark in 28 bars. Over
// the next 5 days, against the same symbol after the same kind of run without
// a pattern, only the bearish engulfing stands out (1.0%, t=3.6); the bullish
// ones do not (0.1-0.4%, t below 2).
// 28.12.2026'da önbellekteki hisselerde, 2016'dan beri: 28 barda bir işaret.
// Sonraki 5 günde, aynı hissenin benzer bir gidişten sonraki formasyonsuz
// günlerine göre yalnız düşen yutan mum ayrışıyor (%1,0, t=3,6); yükseliş
// formasyonları ayrışmıyor (%0,1-0,4, t 2'nin altında).

const RANGE_BARS = 14;
const RUN_BARS = 5;
const RUN_RANGES = 1.5; // the run before, in average daily ranges

// Average true range of the bars before each one, so a wide bar is not
// measured against itself.
// Her bardan önceki barların ortalama gerçek aralığı; geniş bir bar kendisiyle
// ölçülmüyor.
function averageRanges(rows) {
  const out = new Array(rows.length).fill(null);
  let sum = 0;
  const ranges = rows.map((r, i) => {
    const prev = i > 0 ? rows[i - 1].Close : r.Open;
    return Math.max(r.High, prev) - Math.min(r.Low, prev);
  });
  ranges.forEach((range, i) => {
    if (i >= RANGE_BARS) {
      out[i] = sum / RANGE_BARS;
      sum -= ranges[i - RANGE_BARS];
    }
    sum += range;
  });
  return out;
}

const body = (r) => Math.abs(r.Close - r.Open);

// -1 after a fall, 1 after a rise, 0 otherwise; `i` is the pattern's first bar.
// Düşüşten sonra -1, yükselişten sonra 1, yoksa 0; `i` formasyonun ilk barı.
export function runInto(rows, i, unit) {
  if (i - 1 - RUN_BARS < 0) return 0;
  const moved = rows[i - 1].Close - rows[i - 1 - RUN_BARS].Close;
  if (Math.abs(moved) < RUN_RANGES * unit) return 0;
  return Math.sign(moved);
}

function threeBar(rows, i, unit) {
  const [a, b, c] = [rows[i - 2], rows[i - 1], rows[i]];
  const first = a.Close - a.Open;
  const last = c.Close - c.Open;
  if (body(a) < 0.7 * unit || body(b) > 0.35 * body(a) || body(c) < 0.5 * unit) return null;
  const run = runInto(rows, i - 2, unit);
  const middle = (a.Open + a.Close) / 2;
  if (run < 0 && first < 0 && last > 0 && Math.max(b.Open, b.Close) <= middle && c.Close >= middle) return 'morningStar';
  if (run > 0 && first > 0 && last < 0 && Math.min(b.Open, b.Close) >= middle && c.Close <= middle) return 'eveningStar';
  return null;
}

function twoBar(rows, i, unit) {
  const [a, b] = [rows[i - 1], rows[i]];
  if (body(b) < 0.7 * unit || body(a) < 0.15 * unit || body(b) <= body(a)) return null;
  const run = runInto(rows, i - 1, unit);
  if (run < 0 && a.Close < a.Open && b.Close > b.Open && b.Open <= a.Close && b.Close >= a.Open) return 'bullishEngulfing';
  if (run > 0 && a.Close > a.Open && b.Close < b.Open && b.Open >= a.Close && b.Close <= a.Open) return 'bearishEngulfing';
  return null;
}

function oneBar(rows, i, unit) {
  const r = rows[i];
  const range = r.High - r.Low;
  if (range < 0.7 * unit) return null;
  const run = runInto(rows, i, unit);
  if (run === 0) return null;
  const upper = r.High - Math.max(r.Open, r.Close);
  const lower = Math.min(r.Open, r.Close) - r.Low;
  if (run < 0 && lower >= 0.6 * range && lower >= 2 * body(r) && upper <= 0.15 * range) return 'hammer';
  if (run > 0 && upper >= 0.6 * range && upper >= 2 * body(r) && lower <= 0.15 * range) return 'shootingStar';
  if (body(r) <= 0.08 * range) return 'doji';
  return null;
}

export const CANDLE_SIDE = {
  hammer: 1,
  bullishEngulfing: 1,
  morningStar: 1,
  shootingStar: -1,
  bearishEngulfing: -1,
  eveningStar: -1,
  doji: 0,
};

// One pattern per bar, on its last bar; the longer one wins.
// Bar başına bir formasyon, son barında; uzun olan öncelikli.
export function findCandles(rows) {
  const units = averageRanges(rows);
  const found = [];
  for (let i = RANGE_BARS + 2; i < rows.length; i += 1) {
    const unit = units[i];
    if (!(unit > 0)) continue;
    const kind = threeBar(rows, i, unit) ?? twoBar(rows, i, unit) ?? oneBar(rows, i, unit);
    if (kind) found.push({ index: i, kind, side: CANDLE_SIDE[kind] });
  }
  return found;
}
