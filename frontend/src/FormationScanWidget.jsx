import { useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import { useT } from './i18n.js';

const POLL_MS = 2000;
const VIEWS = ['forming', 'possible'];

const cell = { padding: '6px 4px', textAlign: 'right', whiteSpace: 'nowrap' };
const firstCell = { ...cell, paddingLeft: '8px', textAlign: 'left' };
const nameCell = { ...cell, textAlign: 'left', whiteSpace: 'normal' };
const headRow = {
  color: 'var(--text-dim)',
  fontSize: '11px',
  position: 'sticky',
  top: 0,
  background: 'var(--panel-bg)',
};

async function fetchScan(start) {
  const res = await fetch(`${API_BASE}/api/scan/formations${start ? '?start=true' : ''}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function levelTitle(t, { formation, close }) {
  const away = (level) => Math.abs((level / close - 1) * 100).toFixed(1);
  const { up, down } = formation.levels;
  return [
    up != null && t.fwBreaksUp(up.toFixed(2), away(up)),
    down != null && t.fwBreaksDown(down.toFixed(2), away(down)),
  ]
    .filter(Boolean)
    .join('\n');
}

function zoneTitle(t, { kind, zone }) {
  if (kind === 'head_shoulders' || kind === 'inverse_head_shoulders') return t.fwShoulder;
  return zone.side === 'high' ? t.fwTopTouch : t.fwBottomTouch;
}

// Every symbol's "Right now", nearest first. A row opens the symbol and draws
// its shape.
// Bütün hisselerin "Şu an"ı, en yakın olan üstte. Satır hisseyi açıp şekli
// çiziyor.
function FormationScanWidget({ selected, onSelect }) {
  const t = useT();
  const [scan, setScan] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(false);
  const [view, setView] = useState('forming');
  const timerRef = useRef(null);
  const tableRef = useRef(null);

  async function load(start = false) {
    clearTimeout(timerRef.current);
    try {
      const data = await fetchScan(start);
      // Polling keeps the old rows until new ones exist, so the selected row
      // stays the same object.
      // Yoklama, yenisi gelene kadar eski satırları koruyor; seçili satır aynı
      // nesne olarak kalıyor.
      setScan((prev) => (prev?.updatedAt === data.updatedAt ? { ...data, results: prev.results } : data));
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
  const rows = useMemo(() => results.filter((r) => r.formation.status === view), [results, view]);
  const running = scan?.running;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <button className="stc-panel-fold" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <span className={`stc-fold-chevron ${open ? 'is-open' : ''}`} aria-hidden="true" />
          <span className="stc-panel-title">{t.fcTitle}</span>
        </button>
        <span style={{ display: 'flex', gap: '6px' }}>
          {open && rows.length > 0 && <CsvButton tableRef={tableRef} name={t.fcTitle} />}
          <button
            className="stc-btn"
            onClick={() => {
              setOpen(true);
              load(true);
            }}
            disabled={!scan || running}
          >
            {running ? `${scan.done}/${scan.total || '…'}` : scan?.updatedAt ? t.refresh : t.scan}
          </button>
        </span>
      </div>

      {open && (
        <>
          <span className="stc-prose">{t.fcIntro}</span>
          {error && <span style={{ color: 'var(--down)', fontSize: '12px' }}>{error}</span>}
          {scan && !scan.updatedAt && !running && <span className="stc-muted">{t.fcEmpty}</span>}

          {scan?.updatedAt && (
            <>
              <div className="stc-seg" role="group" style={{ alignSelf: 'flex-start' }}>
                {VIEWS.map((id) => (
                  <button
                    key={id}
                    className={view === id ? 'is-active' : ''}
                    aria-pressed={view === id}
                    title={t.fcViewHint[id]}
                    onClick={() => setView(id)}
                  >
                    {`${id === 'forming' ? t.fmForming : t.fwPossible} ${results.filter((r) => r.formation.status === id).length}`}
                  </button>
                ))}
              </div>
              <span style={{ fontSize: '12.5px', color: 'var(--text-faint)' }}>{t.fcUpdated(scan.updatedAt)}</span>
              {rows.length === 0 && <span className="stc-muted">{t.fwNone}</span>}
            </>
          )}

          {rows.length > 0 && (
            <div style={{ overflowY: 'auto', maxHeight: '420px', border: '1px solid var(--panel-border)', borderRadius: '3px' }}>
              <table ref={tableRef} style={{ width: '100%', fontSize: '12.5px', borderCollapse: 'collapse' }}>
                <thead>
                  <tr className="stc-mono" style={headRow}>
                    <th style={firstCell}>{t.colSymbol}</th>
                    <th style={nameCell}>{t.fcShape}</th>
                    <th style={cell} title={view === 'forming' ? t.fcBreakTitle : t.fcZoneTitle}>
                      {view === 'forming' ? t.fcBreak : t.fcZone}
                    </th>
                    <th style={{ ...cell, paddingRight: '8px' }} title={t.fcAwayTitle}>{t.fcAway}</th>
                  </tr>
                </thead>
                <tbody className="stc-mono">
                  {rows.map((r) => {
                    const { formation } = r;
                    const isForming = formation.status === 'forming';
                    return (
                      <tr
                        key={`${r.symbol}-${formation.kind}-${formation.start}`}
                        className="stc-row"
                        style={selected === formation ? { background: 'var(--accent-soft)' } : undefined}
                        title={isForming ? levelTitle(t, r) : zoneTitle(t, formation)}
                        onClick={() => onSelect(r.symbol, formation)}
                      >
                        <td style={{ ...firstCell, color: 'var(--text-strong)', fontWeight: 600 }}>{r.symbol}</td>
                        <td style={{ ...nameCell, color: 'var(--text-dim)' }}>{t.fmKinds[formation.kind]}</td>
                        {isForming ? (
                          <td style={{ ...cell, color: r.side === 'up' ? 'var(--up)' : 'var(--down)' }}>
                            {`${r.side === 'up' ? '↑' : '↓'} ${r.level.toFixed(2)}`}
                          </td>
                        ) : (
                          <td style={{ ...cell, color: 'var(--text-dim)' }}>
                            {`${formation.zone.low.toFixed(2)}–${formation.zone.high.toFixed(2)}`}
                          </td>
                        )}
                        <td style={{ ...cell, paddingRight: '8px' }}>{!isForming && r.distance === 0 ? t.fcInside : `${r.distance.toFixed(1)}%`}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <span style={{ fontSize: '12px', color: 'var(--text-faint)' }}>{t.fmNote}</span>
        </>
      )}
    </div>
  );
}

export default FormationScanWidget;
