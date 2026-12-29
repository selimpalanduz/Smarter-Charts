import { useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import SharpFallMark from './SharpFallMark.jsx';
import { useT } from './i18n.js';

const POLL_MS = 2000;
const WINDOWS = ['1y', '3y'];
const VIEWS = ['calm', 'multiples'];
const MULTIPLES = ['pe', 'pb', 'evEbitda'];
const MILLION = 1e6;

// What the panel opens with. These are the whole point of the thresholds being
// folded away: the reader gets a usable list without answering a single
// question, and only opens the box when the list is too long or too short.
// Panelin açılış hâli. Eşiklerin katlanıp saklanmasının bütün sebebi bu: okur
// tek bir soruya cevap vermeden kullanılabilir bir liste alıyor, kutuyu da
// ancak liste fazla uzun ya da fazla kısa geldiğinde açıyor.
const DEFAULTS = {
  turnover: '50',
  drop: '30',
  bars: '10',
  rebound: '30',
  calm: '100',
  dry: '',
  pe: '',
};

const cell = { padding: '6px 3px', textAlign: 'right', whiteSpace: 'nowrap' };
const firstCell = { ...cell, paddingLeft: '8px', textAlign: 'left' };
const headRow = {
  color: 'var(--text-dim)',
  fontSize: '11px',
  position: 'sticky',
  top: 0,
  background: 'var(--panel-bg)',
};
const fieldRow = { display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px' };
const numInput = { width: '58px', height: '24px', padding: '0 6px', fontSize: '12px' };

async function fetchScan(start) {
  const params = new URLSearchParams();
  if (start) params.set('start', 'true');
  const res = await fetch(`${API_BASE}/api/scan/opportunity?${params}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// An empty box is no bound at all, and a half-typed "-" is not a number yet.
// Boş kutu sınır yok demek; yarı yazılmış bir "-" de henüz sayı değil.
const bound = (text) => {
  const value = Number.parseFloat(text);
  return Number.isFinite(value) ? value : null;
};

const atLeast = (value, low) => (low == null ? true : value != null && value >= low);
const atMost = (value, high) => (high == null ? true : value != null && value <= high);

const ratio = (v) => (v == null ? '-' : v.toFixed(1));

// Turnover is in lira and spans four orders of magnitude across the list, so
// it is shown in millions with the decimal only where it carries information.
// İşlem hacmi lira cinsinden ve listede dört büyüklük mertebesine yayılıyor; bu
// yüzden milyon olarak, ondalık da yalnızca bilgi taşıdığı yerde yazılıyor.
const turnover = (v) => {
  if (v == null) return '-';
  const mn = v / MILLION;
  return mn >= 100 ? mn.toFixed(0) : mn.toFixed(1);
};

// Both readings are a percentage of the stock's own normal, so under 100 means
// quieter than usual. Tinting only that side keeps the cell a reading rather
// than a verdict: the number is always there, the tint just says which side of
// its own baseline it fell on.
// İki okuma da hissenin kendi normalinin yüzdesi; 100'ün altı her zamankinden
// sakin demek. Yalnızca o tarafı renklendirmek hücreyi bir karar değil bir
// okuma olarak bırakıyor: sayı her zaman orada, renk sadece kendi tabanının
// hangi tarafına düştüğünü söylüyor.
const belowBaseColor = (v) => (v != null && v < 100 ? 'var(--text-strong)' : 'var(--text-dim)');

function NumberField({ id, label, hint, value, onChange, width }) {
  return (
    <label htmlFor={id} style={{ ...fieldRow, color: 'var(--text-dim)' }} title={hint}>
      <span style={{ flexGrow: 1 }}>{label}</span>
      <input
        id={id}
        className="stc-input"
        type="number"
        step="any"
        style={{ ...numInput, width: width ?? numInput.width }}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

// Folded shut by default, like the other scan widgets, and the thresholds are
// folded a second time inside it.
//
// The scan gathers every stock below its high and the browser filters those
// saved rows, so changing a threshold costs nothing. They are ANDed: every row
// on screen satisfies all of them, which is why there is no per-row "why it is
// listed" badge -- it would read the same on every line. The swing and volume
// cells are tinted when they sit under the stock's own normal, so rows still
// differ visibly once a box is cleared.
//
// Diğer tarama widget'ları gibi varsayılan kapalı; eşikler de onun içinde bir
// kez daha katlı.
//
// Tarama zirvesinin altındaki her hisseyi topluyor, tarayıcı da o kayıtlı
// satırları filtreliyor; bir eşiği değiştirmek bedava. Eşikler VE ile bağlı:
// ekrandaki her satır hepsini sağlıyor, bu yüzden satır başına "neden listede"
// rozeti yok -- her satırda aynı şeyi yazardı. Salınım ve hacim hücreleri
// hissenin kendi normalinin altındayken renkleniyor, böylece bir kutu
// boşaltıldığında satırlar yine gözle ayrışıyor.
function OpportunityScanWidget({ onSelectSymbol }) {
  const [scan, setScan] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [window_, setWindow] = useState('1y');
  const [view, setView] = useState('calm');
  const [limits, setLimits] = useState(DEFAULTS);
  const timerRef = useRef(null);
  const tableRef = useRef(null);
  const t = useT();

  const setLimit = (key) => (value) => setLimits((prev) => ({ ...prev, [key]: value }));

  async function load(start = false) {
    clearTimeout(timerRef.current);
    try {
      const data = await fetchScan(start);
      setScan(data);
      setError(data.error);
      if (data.running) timerRef.current = setTimeout(() => load(), POLL_MS);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    load();
    return () => clearTimeout(timerRef.current);
  }, []);

  const results = useMemo(() => scan?.results ?? [], [scan]);
  const running = scan?.running;

  const rows = useMemo(() => {
    const floor = bound(limits.turnover);
    const drop = bound(limits.drop);
    const bars = bound(limits.bars);
    const rebound = bound(limits.rebound);
    const calm = bound(limits.calm);
    const dry = bound(limits.dry);
    const pe = bound(limits.pe);
    return results
      .map((r) => ({ ...r, fall: r.windows?.[window_] }))
      .filter((r) => r.fall)
      .filter((r) => (floor == null ? true : atLeast(r.liquidity, floor * MILLION)))
      .filter((r) => atLeast(r.fall.drop, drop))
      .filter((r) => atLeast(r.fall.barsSinceLow, bars))
      .filter((r) => atMost(r.fall.rebound, rebound))
      .filter((r) => atMost(r.calm, calm))
      .filter((r) => atMost(r.dryness, dry))
      .filter((r) => atMost(r.pe, pe))
      .sort((a, b) => (b.liquidity ?? 0) - (a.liquidity ?? 0));
  }, [results, window_, limits]);

  const rowTitle = (r) =>
    t.oppRowTitle(
      r.fall.rebound == null ? '-' : `${r.fall.rebound.toFixed(0)}%`,
      r.rvol == null ? '-' : r.rvol.toFixed(2),
      ratio(r.rsi),
      turnover(r.liquidity),
    );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <button className="stc-panel-fold" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <span className={`stc-fold-chevron ${open ? 'is-open' : ''}`} aria-hidden="true" />
          <span className="stc-panel-title">{t.oppScanTitle}</span>
        </button>
        <span style={{ display: 'flex', gap: '6px' }}>
          {open && rows.length > 0 && <CsvButton tableRef={tableRef} name={t.oppScanTitle} />}
          <button
            className="stc-btn"
            onClick={() => {
              setOpen(true);
              load(true);
            }}
            disabled={!scan || running}
          >
            {running ? t.oppScanProgress(scan.done, scan.total) : results.length ? t.refresh : t.scan}
          </button>
        </span>
      </div>

      {open && (
        <>
          <span className="stc-prose">{t.oppScanIntro}</span>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div className="stc-seg" role="group" aria-label={t.oppWindowLabel}>
              {WINDOWS.map((id) => (
                <button
                  key={id}
                  className={window_ === id ? 'is-active' : ''}
                  aria-pressed={window_ === id}
                  title={t.oppWindowHint[id]}
                  onClick={() => setWindow(id)}
                >
                  {t.oppWindows[id]}
                </button>
              ))}
            </div>
            <button
              className="stc-panel-fold"
              onClick={() => setFiltersOpen((o) => !o)}
              aria-expanded={filtersOpen}
              style={{ fontSize: '12px', color: 'var(--text-dim)' }}
            >
              <span className={`stc-fold-chevron ${filtersOpen ? 'is-open' : ''}`} aria-hidden="true" />
              {t.oppFilters}
            </button>
          </div>

          {filtersOpen && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              <NumberField
                id="opp-min-turnover"
                label={t.oppMinTurnover}
                hint={t.oppMinTurnoverHint}
                value={limits.turnover}
                onChange={setLimit('turnover')}
                width="78px"
              />
              <NumberField
                id="opp-min-drop"
                label={t.oppMinDrop}
                hint={t.oppMinDropHint}
                value={limits.drop}
                onChange={setLimit('drop')}
              />
              <NumberField
                id="opp-min-bars"
                label={t.oppMinBars}
                hint={t.oppMinBarsHint}
                value={limits.bars}
                onChange={setLimit('bars')}
              />
              <NumberField
                id="opp-max-rebound"
                label={t.oppMaxRebound}
                hint={t.oppMaxReboundHint}
                value={limits.rebound}
                onChange={setLimit('rebound')}
              />
              <NumberField
                id="opp-max-calm"
                label={t.oppMaxCalm}
                hint={t.oppMaxCalmHint}
                value={limits.calm}
                onChange={setLimit('calm')}
              />
              <NumberField
                id="opp-max-dry"
                label={t.oppMaxDry}
                hint={t.oppMaxDryHint}
                value={limits.dry}
                onChange={setLimit('dry')}
              />
              <NumberField
                id="opp-max-pe"
                label={t.oppMaxPe}
                hint={t.oppMaxPeHint}
                value={limits.pe}
                onChange={setLimit('pe')}
              />
            </div>
          )}

          {error && <span style={{ color: 'var(--down)', fontSize: '12px' }}>{error}</span>}
          {scan?.updatedAt && (
            <span style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>{t.oppScanUpdated(scan.updatedAt)}</span>
          )}
          {scan && !results.length && !running && <span className="stc-muted">{t.oppScanEmpty}</span>}
          {results.length > 0 && !rows.length && <span className="stc-muted">{t.oppNoMatch}</span>}

          {rows.length > 0 && (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                <span className="stc-mono" style={{ fontSize: '12px' }}>
                  {t.oppScanCount(rows.length, results.length)}
                </span>
                <div className="stc-seg" role="group" aria-label={t.oppViewLabel}>
                  {VIEWS.map((id) => (
                    <button
                      key={id}
                      className={view === id ? 'is-active' : ''}
                      aria-pressed={view === id}
                      onClick={() => setView(id)}
                    >
                      {t.oppViews[id]}
                    </button>
                  ))}
                </div>
              </div>
              <div
                style={{
                  overflowY: 'auto',
                  maxHeight: '420px',
                  border: '1px solid var(--panel-border)',
                  borderRadius: '3px',
                }}
              >
                <table ref={tableRef} style={{ width: '100%', fontSize: '12.5px', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr className="stc-mono" style={headRow}>
                      <th style={firstCell}>{t.colSymbol}</th>
                      <th style={cell} title={t.oppColDropTitle}>{t.oppColDrop}</th>
                      {view === 'calm' ? (
                        <>
                          <th style={cell} title={t.oppColSinceLowTitle}>{t.oppColSinceLow}</th>
                          <th style={cell} title={t.colReboundTitle}>{t.colRebound}</th>
                          <th style={cell} title={t.oppColCalmTitle}>{t.oppColCalm}</th>
                          <th style={cell} title={t.oppColDryTitle}>{t.oppColDry}</th>
                        </>
                      ) : (
                        MULTIPLES.map((key) => (
                          <th key={key} style={cell} title={t.ratioHints[key]}>
                            {t.ratioLabels[key]}
                          </th>
                        ))
                      )}
                    </tr>
                  </thead>
                  <tbody className="stc-mono">
                    {rows.map((r) => (
                      <tr key={r.symbol} className="stc-row" onClick={() => onSelectSymbol(r.symbol)} title={rowTitle(r)}>
                        <td style={{ ...firstCell, color: 'var(--text-strong)', fontWeight: 600 }}>
                          {r.symbol}
                          <SharpFallMark fall={r.sharpFall} />
                        </td>
                        <td style={{ ...cell, color: 'var(--down)', fontWeight: 600 }}>-{r.fall.drop.toFixed(0)}%</td>
                        {view === 'calm' ? (
                          <>
                            <td style={{ ...cell, color: 'var(--text-dim)' }}>
                              {r.fall.barsSinceLow == null ? '-' : r.fall.barsSinceLow}
                            </td>
                            <td style={{ ...cell, color: 'var(--text-dim)' }}>
                              {r.fall.rebound == null ? '-' : `+${r.fall.rebound.toFixed(0)}%`}
                            </td>
                            <td style={{ ...cell, color: belowBaseColor(r.calm) }}>{ratio(r.calm)}</td>
                            <td style={{ ...cell, color: belowBaseColor(r.dryness) }}>{ratio(r.dryness)}</td>
                          </>
                        ) : (
                          MULTIPLES.map((key) => (
                            <td key={key} style={{ ...cell, color: 'var(--text-dim)' }}>
                              {ratio(r[key])}
                            </td>
                          ))
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <span className="stc-prose" style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>
            {t.oppScanNote}
          </span>
        </>
      )}
    </div>
  );
}

export default OpportunityScanWidget;
