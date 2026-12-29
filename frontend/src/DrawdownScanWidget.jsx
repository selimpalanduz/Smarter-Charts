import { useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import SharpFallMark from './SharpFallMark.jsx';
import { useT } from './i18n.js';

const POLL_MS = 2000;
const WINDOWS = ['3m', '6m', '1y', '2y'];
const VIEWS = ['fall', 'multiples'];
const MULTIPLES = ['pe', 'pb', 'evEbitda'];
const BILLION = 1e9;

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
  const res = await fetch(`${API_BASE}/api/scan/drawdown?${params}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

const signed = (v) => (v == null ? '-' : `${v > 0 ? '+' : ''}${v.toFixed(0)}%`);
const signColor = (v) => (v == null ? 'var(--text-dim)' : v < 0 ? 'var(--down)' : 'var(--up)');
const ratio = (v) => (v == null ? '-' : v.toFixed(1));

// An empty box is no bound at all, and a half-typed "-" is not a number yet.
// Boş kutu sınır yok demek; yarı yazılmış bir "-" de henüz sayı değil.
const bound = (text) => {
  const value = Number.parseFloat(text);
  return Number.isFinite(value) ? value : null;
};

// A stock with no profit has no P/E, so a bound on a multiple drops the rows
// that do not have it; without a bound they stay.
// Kârı olmayan hissenin F/K'sı yoktur; bu yüzden bir çarpana konan sınır o
// çarpanı olmayan satırları düşürüyor, sınır yokken kalıyorlar.
function withinBounds(value, low, high) {
  if (low == null && high == null) return true;
  if (value == null) return false;
  if (low != null && value < low) return false;
  if (high != null && value > high) return false;
  return true;
}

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

function RangeField({ id, label, hint, range, onChange, t }) {
  return (
    <div style={fieldRow} title={hint}>
      <span style={{ flexGrow: 1, color: 'var(--text-dim)' }}>{label}</span>
      <input
        id={`${id}-min`}
        className="stc-input"
        type="number"
        step="any"
        style={numInput}
        placeholder={t.drawdownMin}
        aria-label={`${label} ${t.drawdownMin}`}
        value={range.min}
        onChange={(e) => onChange({ ...range, min: e.target.value })}
      />
      <input
        id={`${id}-max`}
        className="stc-input"
        type="number"
        step="any"
        style={numInput}
        placeholder={t.drawdownMax}
        aria-label={`${label} ${t.drawdownMax}`}
        value={range.max}
        onChange={(e) => onChange({ ...range, max: e.target.value })}
      />
    </div>
  );
}

// Folded shut by default, like the other scan widgets. The scan gathers every
// stock below its high over all four windows; the filters below run on those
// saved rows, so changing one costs nothing.
// Diğer tarama widget'ları gibi varsayılan kapalı. Tarama zirvesinin altındaki
// her hisseyi dört pencere birden topluyor; aşağıdaki filtreler o kayıtlı
// satırlar üzerinde çalıştığı için birini değiştirmek bedava.
function DrawdownScanWidget({ onSelectSymbol }) {
  const [scan, setScan] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [window_, setWindow] = useState('1y');
  const [view, setView] = useState('fall');
  const [minDrop, setMinDrop] = useState('50');
  const [minCap, setMinCap] = useState('');
  const [ranges, setRanges] = useState({
    pe: { min: '', max: '' },
    pb: { min: '', max: '' },
    evEbitda: { min: '', max: '' },
  });
  const timerRef = useRef(null);
  const tableRef = useRef(null);
  const t = useT();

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
    const drop = bound(minDrop);
    const cap = bound(minCap);
    const limits = Object.fromEntries(
      MULTIPLES.map((key) => [key, [bound(ranges[key].min), bound(ranges[key].max)]]),
    );
    return results
      .map((r) => ({ ...r, fall: r.windows?.[window_] }))
      .filter((r) => r.fall)
      .filter((r) => (drop == null ? true : r.fall.drop >= drop))
      .filter((r) => (cap == null ? true : r.marketCap != null && r.marketCap >= cap * BILLION))
      .filter((r) => MULTIPLES.every((key) => withinBounds(r[key], ...limits[key])))
      .sort((a, b) => b.fall.drop - a.fall.drop);
  }, [results, window_, minDrop, minCap, ranges]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <button className="stc-panel-fold" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <span className={`stc-fold-chevron ${open ? 'is-open' : ''}`} aria-hidden="true" />
          <span className="stc-panel-title">{t.drawdownScanTitle}</span>
        </button>
        <span style={{ display: 'flex', gap: '6px' }}>
          {open && rows.length > 0 && <CsvButton tableRef={tableRef} name={t.drawdownScanTitle} />}
          <button
            className="stc-btn"
            onClick={() => {
              setOpen(true);
              load(true);
            }}
            disabled={!scan || running}
          >
            {running ? t.drawdownScanProgress(scan.done, scan.total) : results.length ? t.refresh : t.scan}
          </button>
        </span>
      </div>

      {open && (
        <>
          <span className="stc-prose">{t.drawdownScanIntro}</span>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div className="stc-seg" role="group" aria-label={t.drawdownWindowLabel}>
              {WINDOWS.map((id) => (
                <button
                  key={id}
                  className={window_ === id ? 'is-active' : ''}
                  aria-pressed={window_ === id}
                  title={t.drawdownWindowHint[id]}
                  onClick={() => setWindow(id)}
                >
                  {t.drawdownWindows[id]}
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
                id="dd-min-drop"
                label={t.drawdownMinDrop}
                hint={t.drawdownMinDropHint}
                value={minDrop}
                onChange={setMinDrop}
              />
              {MULTIPLES.map((key) => (
                <RangeField
                  key={key}
                  id={`dd-${key}`}
                  label={t.ratioLabels[key]}
                  hint={t.ratioHints[key]}
                  range={ranges[key]}
                  onChange={(next) => setRanges((prev) => ({ ...prev, [key]: next }))}
                  t={t}
                />
              ))}
              <NumberField
                id="dd-min-cap"
                label={t.drawdownMinCap}
                hint={t.drawdownMinCapHint}
                value={minCap}
                onChange={setMinCap}
                width="78px"
              />
            </div>
          )}

          {error && <span style={{ color: 'var(--down)', fontSize: '12px' }}>{error}</span>}
          {scan?.updatedAt && (
            <span style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>{t.drawdownScanUpdated(scan.updatedAt)}</span>
          )}
          {scan && !results.length && !running && <span className="stc-muted">{t.drawdownScanHint}</span>}
          {results.length > 0 && !rows.length && <span className="stc-muted">{t.drawdownNoMatch}</span>}

          {rows.length > 0 && (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                <span className="stc-mono" style={{ fontSize: '12px' }}>
                  {t.drawdownScanCount(rows.length, results.length)}
                </span>
                <div className="stc-seg" role="group" aria-label={t.drawdownViewLabel}>
                  {VIEWS.map((id) => (
                    <button
                      key={id}
                      className={view === id ? 'is-active' : ''}
                      aria-pressed={view === id}
                      onClick={() => setView(id)}
                    >
                      {t.drawdownViews[id]}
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
                      <th style={cell} title={t.colDropTitle}>{t.colDrop}</th>
                      <th style={cell} title={t.colHighAgoTitle}>{t.colHighAgo}</th>
                      {view === 'multiples' ? (
                        MULTIPLES.map((key) => (
                          <th key={key} style={cell} title={t.ratioHints[key]}>
                            {t.ratioLabels[key]}
                          </th>
                        ))
                      ) : (
                        <>
                          <th style={cell} title={t.colChangeTitle}>{t.colChange}</th>
                          <th style={cell} title={t.colReboundTitle}>{t.colRebound}</th>
                          <th style={cell} title={t.colVsMa50Title}>{t.colVsMa50}</th>
                        </>
                      )}
                    </tr>
                  </thead>
                  <tbody className="stc-mono">
                    {rows.map((r) => (
                      <tr
                        key={r.symbol}
                        className="stc-row"
                        onClick={() => onSelectSymbol(r.symbol)}
                        title={r.marketCap == null ? '' : t.drawdownRowCap(r.marketCap / BILLION)}
                      >
                        <td style={{ ...firstCell, color: 'var(--text-strong)', fontWeight: 600 }}>
                          {r.symbol}
                          <SharpFallMark fall={r.sharpFall} />
                        </td>
                        <td style={{ ...cell, color: 'var(--down)', fontWeight: 600 }}>-{r.fall.drop.toFixed(0)}%</td>
                        <td style={{ ...cell, color: 'var(--text-dim)' }} title={r.fall.highDate ?? ''}>
                          {r.fall.daysSinceHigh == null ? '-' : t.daysAgo(r.fall.daysSinceHigh)}
                        </td>
                        {view === 'multiples' ? (
                          MULTIPLES.map((key) => (
                            <td key={key} style={{ ...cell, color: 'var(--text-dim)' }}>
                              {ratio(r[key])}
                            </td>
                          ))
                        ) : (
                          <>
                            <td style={{ ...cell, color: signColor(r.fall.change) }}>{signed(r.fall.change)}</td>
                            <td style={{ ...cell, color: 'var(--text-dim)' }}>
                              {r.fall.rebound == null ? '-' : `+${r.fall.rebound.toFixed(0)}%`}
                            </td>
                            <td style={{ ...cell, color: signColor(r.vsMa50) }}>{signed(r.vsMa50)}</td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <span className="stc-prose" style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>
            {t.drawdownScanNote}
          </span>
        </>
      )}
    </div>
  );
}

export default DrawdownScanWidget;
