import { useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import { useT } from './i18n.js';

const POLL_MS = 2000;
const MODES = ['percentile', 'classic', 'both'];
const VIEWS = ['busy', 'all'];
const DEFAULTS = { rvol: '2', pe: '', pb: '' };
const LIMITS = Object.keys(DEFAULTS);

// Below this the range has compressed enough to be worth marking.
// Bunun altında aralık, işaretlemeye değecek kadar daralmış.
const TIGHT_MARK = 25;

const cell = { padding: '6px 3px', textAlign: 'right', whiteSpace: 'nowrap' };
const firstCell = { ...cell, paddingLeft: '8px', textAlign: 'left' };
const headRow = {
  color: 'var(--text-dim)',
  fontSize: '11px',
  position: 'sticky',
  top: 0,
  background: 'var(--panel-bg)',
};

// An empty or half-typed box is no bound.
// Boş ya da yarı yazılmış kutu sınır sayılmaz.
const bound = (text) => {
  const value = Number.parseFloat(text);
  return Number.isFinite(value) ? value : null;
};
const atMost = (value, high) => high == null || (value != null && value <= high);
const fixed = (value, digits) => (value == null ? '-' : value.toFixed(digits));

const changeColor = (v) => (v > 0 ? 'var(--up)' : v < 0 ? 'var(--down)' : 'var(--text-dim)');

async function fetchScan(mode, start) {
  const params = new URLSearchParams({ mode });
  if (start) params.set('start', 'true');
  const res = await fetch(`${API_BASE}/api/scan/squeeze?${params}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// Folded shut by default, like the two widgets above it in the Scan tab.
// Tara sekmesinde üstündeki iki widget gibi varsayılan kapalı.
function SqueezeScanWidget({ onSelectSymbol }) {
  const [scan, setScan] = useState(null);
  const [error, setError] = useState(null);
  const [mode, setMode] = useState('percentile');
  const [open, setOpen] = useState(false);
  const [view, setView] = useState('busy');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [limits, setLimits] = useState(DEFAULTS);
  const timerRef = useRef(null);
  const modeRef = useRef(mode);
  const t = useT();

  useEffect(() => {
    modeRef.current = mode;
  }, [mode]);

  async function load(start = false) {
    clearTimeout(timerRef.current);
    try {
      const data = await fetchScan(modeRef.current, start);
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

  const running = scan?.running;
  const results = useMemo(() => scan?.results ?? [], [scan]);
  const busy = view === 'busy';
  // The limits belong to the volume view; the other one is the plain squeeze list.
  // Sınırlar hacim görünümüne ait; diğeri düz sıkışma listesi.
  const rows = useMemo(() => {
    if (!busy) return results;
    const rvol = bound(limits.rvol) ?? 0;
    const pe = bound(limits.pe);
    const pb = bound(limits.pb);
    return results
      .filter((r) => r.rvol != null && r.rvol >= rvol && atMost(r.pe, pe) && atMost(r.pb, pb))
      .sort((a, b) => b.rvol - a.rvol);
  }, [results, busy, limits]);
  const nowCount = results.filter((r) => r.squeezeNow).length;
  const tableRef = useRef(null);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <button className="stc-panel-fold" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <span className={`stc-fold-chevron ${open ? 'is-open' : ''}`} aria-hidden="true" />
          <span className="stc-panel-title">{t.squeezeScanTitle}</span>
        </button>
        <span style={{ display: 'flex', gap: '6px' }}>
          {open && rows.length > 0 && <CsvButton tableRef={tableRef} name={t.squeezeScanTitle} />}
          <button
            className="stc-btn"
            onClick={() => {
              setOpen(true);
              load(true);
            }}
            disabled={!scan || running}
          >
            {running ? t.squeezeScanProgress(scan.done, scan.total) : results.length ? t.refresh : t.scan}
          </button>
        </span>
      </div>

      {open && (
        <>
          <span className="stc-prose">{t.squeezeScanIntro}</span>

          {/* The saved scan was run in one mode, so switching modes needs a new
              scan rather than a re-read of the same rows. */}
          {/* Kayıtlı tarama tek modda çalıştı; mod değiştirmek aynı satırları
              yeniden okumayı değil yeni bir tarama gerektiriyor. */}
          <div className="stc-seg" role="group" style={{ alignSelf: 'flex-start' }}>
            {MODES.map((id) => (
              <button
                key={id}
                className={mode === id ? 'is-active' : ''}
                aria-pressed={mode === id}
                title={t.squeezeModeHint[id]}
                onClick={() => setMode(id)}
              >
                {t.squeezeModes[id]}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <div className="stc-seg" role="group">
              {VIEWS.map((id) => (
                <button
                  key={id}
                  className={view === id ? 'is-active' : ''}
                  aria-pressed={view === id}
                  title={t.squeezeViewHint[id]}
                  onClick={() => setView(id)}
                >
                  {t.squeezeViews[id]}
                </button>
              ))}
            </div>
            {busy && (
              <button
                className="stc-panel-fold"
                onClick={() => setFiltersOpen((o) => !o)}
                aria-expanded={filtersOpen}
                style={{ fontSize: '12px', color: 'var(--text-dim)' }}
              >
                <span className={`stc-fold-chevron ${filtersOpen ? 'is-open' : ''}`} aria-hidden="true" />
                {t.oppFilters}
              </button>
            )}
          </div>

          {busy && filtersOpen && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {LIMITS.map((key) => (
                <label
                  key={key}
                  title={t.squeezeLimitHint[key]}
                  style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-dim)' }}
                >
                  <span style={{ flexGrow: 1 }}>{t.squeezeLimits[key]}</span>
                  <input
                    className="stc-input"
                    type="number"
                    step="any"
                    style={{ width: '58px', height: '24px', padding: '0 6px', fontSize: '12px' }}
                    value={limits[key]}
                    onChange={(e) => setLimits((prev) => ({ ...prev, [key]: e.target.value }))}
                  />
                </label>
              ))}
            </div>
          )}

          {error && <span style={{ color: 'var(--down)', fontSize: '12px' }}>{error}</span>}
          {scan?.updatedAt && (
            <span style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>
              {t.squeezeScanUpdated(scan.updatedAt)}
              {scan.mode !== mode && ` · ${t.squeezeModes[scan.mode]}`}
            </span>
          )}
          {scan && !results.length && !running && <span className="stc-muted">{t.squeezeScanHint}</span>}

          {results.length > 0 && !rows.length && <span className="stc-muted">{t.squeezeNoBusy}</span>}

          {rows.length > 0 && (
            <>
              <span className="stc-mono" style={{ fontSize: '12px' }}>
                {busy ? t.squeezeBusyCount(rows.length, results.length) : t.squeezeScanCount(nowCount, results.length)}
              </span>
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
                      {busy ? (
                        <>
                          <th style={cell} title={t.squeezeColVolumeTitle}>{t.squeezeColVolume}</th>
                          <th style={cell} title={t.squeezeColDayTitle}>{t.squeezeColDay}</th>
                        </>
                      ) : (
                        <th style={cell} title={t.colTightTitle}>{t.colTight}</th>
                      )}
                      <th style={cell} title={scan.mode === 'both' ? t.colSqueezeDaysBothTitle : t.colSqueezeDaysTitle}>{t.colSqueezeDays}</th>
                      {busy ? (
                        <>
                          <th style={cell} title={t.ratioHints.pe}>{t.ratioLabels.pe}</th>
                          <th style={cell} title={t.ratioHints.pb}>{t.ratioLabels.pb}</th>
                        </>
                      ) : (
                        <>
                          <th style={cell} title={t.colAdxTitle}>ADX</th>
                          <th style={cell} title={t.colRsiTitle}>RSI</th>
                        </>
                      )}
                    </tr>
                  </thead>
                  <tbody className="stc-mono">
                    {rows.map((r) => (
                      <tr key={r.symbol} className="stc-row" onClick={() => onSelectSymbol(r.symbol)}>
                        <td style={{ ...firstCell, color: 'var(--text-strong)', fontWeight: 600 }}>
                          {r.symbol}
                          {r.squeezeNow && (
                            <span style={{ marginLeft: '6px', fontSize: '10px', fontWeight: 400, color: 'var(--accent)' }}>
                              {t.squeezeNowTag}
                            </span>
                          )}
                        </td>
                        {busy ? (
                          <>
                            <td style={{ ...cell, color: 'var(--text-strong)', fontWeight: 600 }}>{fixed(r.rvol, 1)}x</td>
                            <td style={{ ...cell, color: changeColor(r.change) }}>
                              {r.change > 0 ? '+' : ''}
                              {fixed(r.change, 1)}%
                            </td>
                          </>
                        ) : (
                          <td
                            style={{
                              ...cell,
                              color: r.tightness != null && r.tightness <= TIGHT_MARK ? 'var(--text-strong)' : 'var(--text-dim)',
                              fontWeight: r.tightness != null && r.tightness <= TIGHT_MARK ? 600 : 400,
                            }}
                          >
                            {fixed(r.tightness, 0)}
                          </td>
                        )}
                        <td style={cell}>{r.squeezeDays}</td>
                        <td style={{ ...cell, color: 'var(--text-dim)' }}>{fixed(busy ? r.pe : r.adx, 1)}</td>
                        <td style={{ ...cell, color: 'var(--text-dim)' }}>{fixed(busy ? r.pb : r.rsi, 1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <span className="stc-prose" style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>
            {t.squeezeScanNote}
          </span>
        </>
      )}
    </div>
  );
}

export default SqueezeScanWidget;
