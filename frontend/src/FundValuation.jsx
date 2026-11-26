import { SERIES } from './theme.js';
import { useT } from './i18n.js';
import { useBand, useValuation } from './fundApi.js';
import { BandBar, LineChart } from './FundCharts.jsx';
import { bandFromStats, num, rowScale } from './fundFormat.js';

// How long the band covers, to one decimal: "5,6 years" reads as a span
// where a start date would read as trivia.
// Bandın kapsadığı süre, bir ondalıkla: "5,6 yıl" bir aralık anlatıyor,
// başlangıç tarihi ise ayrıntı olarak kalıyor.
function yearsOf(stats, locale) {
  const days = (new Date(stats.to) - new Date(stats.from)) / 86400000;
  return num(days / 365.25, locale, 1);
}

function onDate(iso, locale) {
  return iso ? new Date(iso).toLocaleDateString(locale) : null;
}

// "2024-03" as the month and a two-digit year. Only every few columns carries
// a label, so the one that does can afford to name its month.
// "2024-03", ay ve iki haneli yıl olarak. Etiketi her birkaç sütundan biri
// taşıdığı için, taşıyan ayını yazabilecek yere sahip.
function monthLabel(month, locale) {
  const [year, index] = month.split('-');
  return new Date(Number(year), Number(index) - 1, 1).toLocaleDateString(locale, {
    month: 'short',
    year: '2-digit',
  });
}

// One multiple read against its own history: the heading carrying today's
// figure, the corridor under it, the monthly line over the years, and the
// line saying what it covers. P/E and P/B answer in the same shape, so they
// are drawn by the same component.
//
// The corridor and the line answer two different questions and both are kept:
// the corridor says where today stands, the line says how it got there. The
// line's last point is the median of a month still running, so it sits near
// the corridor's mark rather than on it.
// Bir çarpanın kendi geçmişine karşı okunuşu: bugünkü rakamı taşıyan başlık,
// altında koridor, bir de neyi kapsadığını söyleyen satır. F/K ve PD/DD aynı
// biçimde cevap verdiği için ikisini de aynı bileşen çiziyor.
function HistoryBand({ stats, title, note }) {
  const str = useT();
  const bar = bandFromStats(stats);
  if (!bar) return null;
  // A tenth is a fifth of a P/B near 0,4 and nothing at all next to a P/E of
  // 22. Below ten the second decimal is what keeps the two ends and the
  // reading apart — THYAO's corridor read "0,4x 0,4x 1,2x" without it.
  // Bir ondalık, 0,4 civarındaki PD/DD'nin beşte biri; 22'lik bir F/K'nın
  // yanında ise hiçbir şey. Onun altında iki uç ile okumayı birbirinden
  // ayıran şey ikinci ondalık — THYAO'nun koridoru onsuz "0,4x 0,4x 1,2x"
  // diye okunuyordu.
  const digits = bar.low < 10 ? 2 : 1;
  const x = (value) => `${num(value, str.locale, digits)}x`;
  const months = stats.monthly ?? [];

  return (
    <div style={{ marginTop: '14px' }}>
      <div className="stc-fund-card-head">
        <span style={{ fontSize: '11.5px' }}>{title}</span>
        <b className="stc-mono" style={{ fontSize: '14px', color: 'var(--text-strong)' }}>
          {x(bar.value)}
        </b>
      </div>
      <BandBar
        band={bar}
        low={x(bar.low)}
        high={x(bar.high)}
        caption={str.fundBandPercentile(bar.percentile)}
      />
      {months.length > 1 && (
        <>
          <LineChart
            series={[{ name: title, color: SERIES[0], values: months.map((m) => m.value) }]}
            columns={months.map((m) => monthLabel(m.month, str.locale))}
            format={x}
            reference={stats.median}
            label={title}
          />
          <p className="stc-fund-card-sub" style={{ margin: '2px 0 0' }}>
            {str.fundBandSeriesNote}
            {months.some((m) => m.value == null) ? ` ${str.fundBandSeriesGap}` : ''}
          </p>
        </>
      )}
      <p className="stc-fund-card-sub" style={{ margin: '6px 0 0' }}>
        {note(yearsOf(stats, str.locale), onDate(stats.restatedFrom, str.locale))}
      </p>
    </div>
  );
}

// Price-based ratios, fetched on their own: they need the quote and the share
// count, which the statement endpoint has neither of. They also do not move
// with the basis toggle, so the basis is not in the request.
// Fiyata dayalı rasyolar, ayrı çekiliyor: kotasyon ve hisse sayısı
// gerektiriyor, tablo uç noktasında ikisi de yok. Taban düğmesiyle de
// değişmediği için istekte taban yok.
export default function ValuationCard({ symbol, wide = false }) {
  const str = useT();
  const { data, error, loading } = useValuation(symbol);
  const { data: peStats } = useBand(symbol, 'pe');
  const { data: pbStats } = useBand(symbol, 'pb');

  const money = (value) => {
    if (value == null) return '—';
    const scale = rowScale([value], str.fundScale);
    return `${num(value / scale.divisor, str.locale, 1)} ${scale.suffix}`.trim();
  };

  const priced = Boolean(data?.supported && data.priced);

  let body = null;
  if (loading) body = <p className="stc-fund-card-sub">{str.fundValuationLoading}</p>;
  else if (error) body = <p className="stc-fund-card-sub">{error}</p>;
  else if (!data?.supported) return null;
  else if (!data.priced) body = <p className="stc-fund-card-sub">{str.fundValuationUnpriced}</p>;
  else {
    body = (
      <>
        <p className="stc-fund-card-sub">{str.fundValuationNote(data.period)}</p>
        {data.ratios.map((row) => (
          <div key={row.key} className="stc-fund-val" title={row.note[str.langKey] ?? row.note.tr}>
            <div className="stc-fund-val-top">
              <span>{row.label[str.langKey] ?? row.label.tr}</span>
              <b>{row.value == null ? '—' : `${num(row.value, str.locale, 1)}x`}</b>
            </div>
            <div className="stc-fund-val-side">
              {row.value == null
                ? (str.fundValuationMissing[row.missing] ?? '')
                : row.restated != null
                  ? str.fundValuationRestated(`${num(row.restated, str.locale, 1)}x`)
                  : ''}
            </div>
          </div>
        ))}
        <div className="stc-fund-meta" style={{ marginTop: '10px' }}>
          <span>{str.fundMarketCap}</span>
          <b>{money(data.marketCap)}</b>
        </div>
        <div className="stc-fund-meta">
          <span>{str.fundEnterpriseValue}</span>
          <b>{money(data.enterpriseValue)}</b>
        </div>
        <p className="stc-fund-card-sub" style={{ margin: '8px 0 0' }}>
          {str.fundValuationProviderNote}
        </p>
      </>
    );
  }

  // In the rail the figures and the two histories stack; across the top of a
  // full-width layout they sit side by side, because a chart stretched to
  // 1200px says no more than one at 300px and pushes the tables off the
  // screen.
  // Rayda rakamlar ve iki geçmiş alt alta diziliyor; tam genişlikteki bir
  // düzenin tepesinde yan yana duruyorlar, çünkü 1200 piksele yayılmış bir
  // grafik 300 piksellik olandan fazlasını söylemiyor ve tabloları ekrandan
  // aşağı itiyor.
  const histories = priced ? (
    <>
      <HistoryBand stats={peStats} title={str.fundPeBandTitle} note={str.fundPeBandNote} />
      <HistoryBand stats={pbStats} title={str.fundPbBandTitle} note={str.fundPbBandNote} />
    </>
  ) : null;

  return (
    <div className="stc-fund-card">
      <h3>{str.fundValuationTitle}</h3>
      {wide ? (
        <div className="stc-fund-valwide">
          <div>{body}</div>
          {histories}
        </div>
      ) : (
        <>
          {body}
          {histories}
        </>
      )}
    </div>
  );
}

