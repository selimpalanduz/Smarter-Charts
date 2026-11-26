import { useEffect, useRef, useState } from 'react';
import { SERIES } from './theme.js';
import { barPath, scaleOf, sparkline } from './fundFormat.js';
import { deltaColor, polarityOf } from './fundNotes.js';

// Chart pieces the statement layouts share. Each one owns its own hover state,
// since nothing outside the chart reacts to it.
// Tablo yerleşimlerinin paylaştığı grafik parçaları. Hover durumunu her biri
// kendi içinde tutuyor; grafiğin dışında ona tepki veren bir şey yok.

export function Sparkline({ values, width = 84, height = 18, color = SERIES[0], baseline = true }) {
  const line = sparkline(values, width, height);
  if (!line) return null;
  return (
    <svg
      width={width}
      height={height + 2}
      viewBox={`0 0 ${width} ${height + 2}`}
      aria-hidden="true"
      style={{ display: 'block', overflow: 'visible' }}
    >
      {baseline && (
        <line x1="0" y1={line.zeroY} x2={width} y2={line.zeroY} stroke="var(--panel-border)" strokeWidth="1" />
      )}
      <polyline
        points={line.points}
        fill="none"
        stroke={color}
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Tooltip({ label, value, delta, deltaUp, rowKey }) {
  return (
    <div className="stc-fund-tip">
      <div className="stc-fund-tip-label">{label}</div>
      <div className="stc-fund-tip-value">{value}</div>
      {delta && (
        <div className="stc-fund-tip-delta" style={{ color: deltaColor(deltaUp, rowKey) }}>
          {delta}
        </div>
      )}
    </div>
  );
}

// One row per line, in the plot's own order, so the colours in the box match
// the colours on the chart.
// Her çizgi için bir satır, grafiğin kendi sırasında; kutudaki renkler
// grafikteki renklerle aynı.
function SeriesTooltip({ label, rows, side }) {
  return (
    <div className={`stc-fund-tip${side === 'left' ? ' stc-fund-tip-left' : ''}`}>
      <div className="stc-fund-tip-label">{label}</div>
      {rows.map((row) => (
        <div key={row.name} className="stc-fund-tip-row">
          <i style={{ background: row.color }} />
          <span>{row.name}</span>
          <b>{row.value}</b>
        </div>
      ))}
    </div>
  );
}

const PLOT_H = 132;
const PLOT_W = 320;
// One x-axis label plus the gap that keeps it off its neighbour, at the 9.5px
// monospace the axis is set in.
// Bir x ekseni etiketi, arti onu komsusundan ayiran bosluk; eksenin dizildigi
// 9,5px monospace olcusunde.
const LABEL_PX = 46;

// The plot is drawn at the width it actually gets: a viewBox scaled to fit a
// fixed height would letterbox the chart inside a wider card.
// Grafik gerçekte aldığı genişlikte çiziliyor: sabit yüksekliğe sığdırılan bir
// viewBox, daha geniş kartın içinde grafiği ortada bırakıyor.
function useWidth(fallback) {
  const ref = useRef(null);
  const [width, setWidth] = useState(fallback);

  useEffect(() => {
    const node = ref.current;
    if (!node || typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width);
      if (next > 0) setWidth(next);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return [ref, width];
}

// A bar is coloured only where its sign tells the reader something, and which
// sign that is depends on the row. On a profit row a negative bar is a loss, so
// it goes red; on a debt row a negative bar is net cash, so it goes green.
// Everything else keeps the plain series colour -- a company simply having debt
// is not a red fact.
// Bir çubuk yalnız işareti okura bir şey söylüyorsa renklenir, hangi işaret
// olduğu da satıra bağlı. Kâr satırında negatif çubuk zarardır, kırmızı olur;
// borç satırında negatif çubuk net nakittir, yeşil olur. Gerisi düz seri
// rengini koruyor -- şirketin borcu olması kırmızı bir olgu değil.
function barFill(value, rowKey) {
  const good = polarityOf(rowKey);
  if (good == null || value >= 0) return SERIES[0];
  return good ? 'var(--down)' : 'var(--up)';
}

export function BarChart({ values, columns, format, refValue, height = PLOT_H, width: fallback = PLOT_W, label, rowKey }) {
  const [hover, setHover] = useState(null);
  const [ref, width] = useWidth(fallback);
  const axis = scaleOf(values, height);
  const slot = width / values.length;
  const barWidth = Math.min(44, slot - 8);
  const ticks = columns.length > 10 ? columns.map((c, i) => (i % 2 ? '' : c)) : columns;

  const at = hover != null ? values[hover] : null;
  const before = hover != null ? values[hover - 1] : null;
  let delta = null;
  let deltaUp = false;
  if (at != null && before != null && before !== 0) {
    const d = ((at - before) / Math.abs(before)) * 100;
    delta = `${d >= 0 ? '+' : ''}${d.toFixed(1)}%`;
    deltaUp = d >= 0;
  }

  return (
    <div className="stc-fund-plot" ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height + 18}`}
        width={width}
        height={height + 18}
        role="img"
        aria-label={label}
        style={{ display: 'block', overflow: 'visible' }}
      >
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" y1={height * f} x2={width} y2={height * f} stroke="var(--grid-color)" strokeWidth="1" />
        ))}
        <line x1="0" y1={axis.y(0)} x2={width} y2={axis.y(0)} stroke="var(--separator-hover)" strokeWidth="1" />
        {refValue != null && (
          <line
            x1="0"
            y1={axis.y(refValue)}
            x2={width}
            y2={axis.y(refValue)}
            stroke="var(--text-dim)"
            strokeWidth="1"
            strokeDasharray="3 3"
          />
        )}
        {values.map((v, i) => {
          if (v == null) return null;
          const x = i * slot + (slot - barWidth) / 2;
          const dim = hover != null && hover !== i;
          const fill = barFill(v, rowKey);
          return (
            <path
              key={columns[i]}
              d={barPath(x, barWidth, axis.y(0), axis.y(v))}
              fill={fill}
              opacity={dim ? 0.4 : 1}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            />
          );
        })}
        {values.map((v, i) => (
          <text
            key={`t-${columns[i]}`}
            x={i * slot + slot / 2}
            y={height + 14}
            textAnchor="middle"
            fill={hover === i ? 'var(--text-strong)' : 'var(--text-dim)'}
            fontSize="9.5"
            className="stc-mono"
          >
            {ticks[i]}
          </text>
        ))}
      </svg>
      {at != null && <Tooltip label={columns[hover]} value={format(at)} delta={delta} deltaUp={deltaUp} rowKey={rowKey} />}
    </div>
  );
}

// The stretches of a series that actually have a value, each drawn as its own
// line. One polyline over the lot would join the two sides of a gap with a
// straight stretch, which reads as a value that was never there -- a P/E over
// a loss-making year is not a number, and the chart has to show that hole. A
// lone point between two gaps comes back as a one-point run and is drawn as a
// dot, which a polyline cannot show.
// Serinin gerçekten değeri olan parçaları, her biri kendi çizgisi olarak.
// Hepsini tek bir polyline çizmek, boşluğun iki yakasını düz bir parçayla
// birleştirir ve bu, hiç var olmamış bir değer gibi okunur -- zararla geçen
// bir yılın F/K'sı bir sayı değildir, grafik o boşluğu göstermek zorunda. İki
// boşluk arasında kalan tek nokta, tek noktalık parça olarak dönüyor ve nokta
// olarak çiziliyor; polyline onu gösteremiyor.
function runsOf(values) {
  const runs = [];
  let run = [];
  values.forEach((value, at) => {
    if (value == null) {
      if (run.length) runs.push(run);
      run = [];
    } else {
      run.push(at);
    }
  });
  if (run.length) runs.push(run);
  return runs;
}

export function LineChart({ series, columns, format, height = PLOT_H, width: fallback = PLOT_W, label, reference }) {
  const [hover, setHover] = useState(null);
  const [ref, width] = useWidth(fallback);
  const all = series.flatMap((s) => s.values);
  const axis = scaleOf(all, height);
  const plotWidth = width - 52;
  const x = (i) => (i / Math.max(columns.length - 1, 1)) * plotWidth;
  // How many labels fit, not how many there are: the same chart is drawn
  // across a wide pane and inside a narrow card, and a monthly series brings
  // five or six dozen columns to both. LABEL_PX is what one label occupies
  // with a gap beside it; below two labels the axis says nothing, so that is
  // the floor.
  // Kaç etiket olduğu değil, kaç tanesinin sığdığı: aynı grafik hem geniş
  // panoda hem dar kartın içinde çiziliyor, aylık seri de ikisine birden beş
  // altı düzine sütun getiriyor. LABEL_PX bir etiketin yanındaki boşlukla
  // beraber kapladığı yer; iki etiketin altında eksen hiçbir şey söylemediği
  // için taban orası.
  const fits = Math.max(Math.floor(plotWidth / LABEL_PX), 2);
  const stride = Math.ceil(columns.length / fits);
  const ticks = stride > 1 ? columns.map((c, i) => (i % stride ? '' : c)) : columns;

  // The nearest period wins, not the one to the left: between two points the
  // cursor is read as asking about whichever is closer.
  // En yakın dönem kazanıyor, soldaki değil: iki nokta arasında imleç hangisine
  // yakınsa onu soruyor sayılıyor.
  const pick = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const steps = Math.max(columns.length - 1, 1);
    const at = Math.round(((event.clientX - box.left) / plotWidth) * steps);
    setHover(Math.min(Math.max(at, 0), columns.length - 1));
  };

  const rows =
    hover == null
      ? []
      : series
          .filter((s) => s.values[hover] != null)
          .map((s) => ({ name: s.name, color: s.color, value: format(s.values[hover]) }));

  // Direct labels carry the identity, so they are pushed apart when two series
  // end close together rather than being dropped.
  // Kimliği uç etiketleri taşıyor; iki seri yakın bitiyorsa etiket atılmıyor,
  // birbirinden itiliyor.
  const ends = series
    .map((s) => {
      const at = s.values.reduce((found, v, i) => (v == null ? found : i), -1);
      if (at < 0) return null;
      return { name: s.name, color: s.color, value: s.values[at], x: x(at), y: axis.y(s.values[at]) };
    })
    .filter(Boolean)
    .sort((a, b) => a.y - b.y);
  ends.forEach((end, i) => {
    const above = i > 0 ? ends[i - 1].labelY : -Infinity;
    end.labelY = Math.max(end.y + 3.5, above + 12);
  });

  return (
    <div className="stc-fund-plot" ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height + 18}`}
        width={width}
        height={height + 18}
        role="img"
        aria-label={label}
        style={{ display: 'block', overflow: 'visible' }}
      >
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" y1={height * f} x2={plotWidth} y2={height * f} stroke="var(--grid-color)" strokeWidth="1" />
        ))}
        <line x1="0" y1={axis.y(0)} x2={plotWidth} y2={axis.y(0)} stroke="var(--separator-hover)" strokeWidth="1" />
        {reference != null && (
          <line
            x1="0"
            y1={axis.y(reference)}
            x2={plotWidth}
            y2={axis.y(reference)}
            stroke="var(--text-dim)"
            strokeWidth="1"
            strokeDasharray="3 3"
          />
        )}
        {series.flatMap((s) =>
          runsOf(s.values).map((run, i) => (
            <polyline
              key={`${s.name}-${i}`}
              points={run.map((at) => `${x(at).toFixed(1)},${axis.y(s.values[at]).toFixed(1)}`).join(' ')}
              fill="none"
              stroke={s.color}
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )),
        )}
        {series.flatMap((s) =>
          runsOf(s.values)
            .filter((run) => run.length === 1)
            .map((run) => (
              <circle key={`dot-${s.name}-${run[0]}`} cx={x(run[0])} cy={axis.y(s.values[run[0]])} r="2" fill={s.color} />
            )),
        )}
        {ends.map((end) => (
          <g key={`end-${end.name}`}>
            <circle cx={end.x} cy={end.y} r="4.5" fill={end.color} stroke="var(--panel-bg)" strokeWidth="2" />
            <text x={end.x + 9} y={end.labelY} fill="var(--text)" fontSize="10" className="stc-mono">
              {format(end.value)}
            </text>
          </g>
        ))}
        {hover != null && (
          <g>
            <line x1={x(hover)} y1="0" x2={x(hover)} y2={height} stroke="var(--separator-hover)" strokeWidth="1" />
            {series.map((s) =>
              s.values[hover] == null ? null : (
                <circle
                  key={`h-${s.name}`}
                  cx={x(hover)}
                  cy={axis.y(s.values[hover])}
                  r="3.5"
                  fill={s.color}
                  stroke="var(--panel-bg)"
                  strokeWidth="1.5"
                />
              ),
            )}
          </g>
        )}
        {columns.map((c, i) => (
          <text
            key={`t-${c}`}
            x={x(i)}
            y={height + 14}
            textAnchor="middle"
            fill={hover === i ? 'var(--text-strong)' : 'var(--text-dim)'}
            fontSize="9.5"
            className="stc-mono"
          >
            {ticks[i]}
          </text>
        ))}
        <rect
          x="0"
          y="0"
          width={Math.max(plotWidth, 1)}
          height={height}
          fill="transparent"
          onMouseMove={pick}
          onMouseLeave={() => setHover(null)}
        />
      </svg>
      {rows.length > 0 && (
        <SeriesTooltip label={columns[hover]} rows={rows} side={hover > columns.length / 2 ? 'left' : undefined} />
      )}
      {/* A single line needs no key: its end label names it, and the card
          heading above it already does. */}
      {/* Tek çizgi anahtar istemiyor: ucundaki etiket onu adlandırıyor,
          üstündeki kart başlığı da zaten adlandırmış. */}
      {series.length > 1 && (
        <div className="stc-fund-legend">
          {series.map((s) => (
            <span key={s.name}>
              <i style={{ background: s.color }} />
              {s.name}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

// Today's figure against the line's own history: the lighter block is the
// middle half of the range, the mark is where it stands now.
// Bugünkü rakam satırın kendi geçmişine karşı: açık blok aralığın ortadaki
// yarısı, işaret şu anki yeri.
export function BandBar({ band, low, high, caption }) {
  return (
    <>
      <div className="stc-fund-band">
        <span className="stc-fund-band-mid" style={{ left: band.bandLeft, width: band.bandWidth }} />
        <span className="stc-fund-band-mark" style={{ left: band.markLeft }} />
      </div>
      <div className="stc-fund-band-foot">
        <span>{low}</span>
        <b>{caption}</b>
        <span>{high}</span>
      </div>
    </>
  );
}
