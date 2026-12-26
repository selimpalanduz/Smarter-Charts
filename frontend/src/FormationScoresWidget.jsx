import { Fragment, useEffect, useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import { useT } from './i18n.js';

const HORIZONS = ['5', '20', '60'];
const DEFAULT_HORIZON = '20';
// Below this many a rate is listed but dimmed and ranked last.
// Bu sayının altında oran yazılıyor ama soluk ve en altta.
const MIN_SAMPLE = 10;

const cell = { padding: '6px 6px', textAlign: 'right', whiteSpace: 'nowrap' };
const firstCell = { ...cell, textAlign: 'left', whiteSpace: 'normal' };

function formatDate(iso) {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

function formatMove(pct) {
  return pct == null ? '-' : `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`;
}

async function fetchScores(symbol, measure) {
  const res = await fetch(`${API_BASE}/api/formation-scores/${symbol}${measure ? '?measure=true' : ''}`);
  if (!res.ok) {
    const detail = await res.json().then((body) => body?.detail).catch(() => null);
    const err = new Error(typeof detail === 'string' ? detail : `HTTP ${res.status}`);
    err.code = detail?.code;
    err.limit = detail?.limit;
    throw err;
  }
  return res.json();
}

function ranked(kinds, horizon) {
  const rank = (k) => {
    const s = k.horizons[horizon];
    if (!s) return -2000;
    return s.held - s.ordinaryHeld - (s.count < MIN_SAMPLE ? 1000 : 0);
  };
  return [...kinds].sort((a, b) => rank(b) - rank(a));
}

function ScoreCells({ row, horizon }) {
  const s = row.horizons[horizon];
  if (!s) {
    return (
      <>
        <td style={cell}>{row.count}</td>
        <td style={cell}>-</td>
        <td style={cell}>-</td>
        <td style={cell}>-</td>
      </>
    );
  }
  const color = s.clear ? (s.held > s.ordinaryHeld ? 'var(--up)' : 'var(--down)') : 'var(--text-strong)';
  return (
    <>
      <td style={cell}>{s.count}</td>
      <td style={{ ...cell, color, fontWeight: 600 }}>{s.held.toFixed(0)}%</td>
      <td style={{ ...cell, color: 'var(--text-dim)' }}>{s.ordinaryHeld.toFixed(0)}%</td>
      <td style={cell}>{formatMove(s.typical)}</td>
    </>
  );
}

// The one symbol's record: every kind of formation over its whole history.
// Tek hissenin sicili: bütün geçmişinde her formasyon türü.
function FormationScoresWidget({ symbol, selected, onSelect }) {
  const t = useT();
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [measuring, setMeasuring] = useState(false);
  const [horizon, setHorizon] = useState(DEFAULT_HORIZON);
  const [openKind, setOpenKind] = useState(null);
  const tableRef = useRef(null);
  const requestRef = useRef(0);

  async function load(measure) {
    const requestId = ++requestRef.current;
    setMeasuring(measure);
    setError(null);
    try {
      const data = await fetchScores(symbol, measure);
      if (requestId === requestRef.current) setResult(data);
    } catch (err) {
      if (requestId === requestRef.current) setError(t.patternErrors[err.code]?.(err.limit) ?? err.message);
    } finally {
      if (requestId === requestRef.current) setMeasuring(false);
    }
  }

  useEffect(() => {
    setResult(null);
    setOpenKind(null);
    load(false);
    return () => {
      requestRef.current += 1;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12.5px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="stc-panel-title">{t.fsTitle}</span>
        <span style={{ display: 'flex', gap: '6px' }}>
          {result && <CsvButton tableRef={tableRef} name={`${symbol} ${t.fsTitle}`} />}
          <button className="stc-btn" onClick={() => load(true)} disabled={measuring}>
            {measuring ? t.fsMeasuring : result ? t.refresh : t.fsMeasure}
          </button>
        </span>
      </div>

      {error && <span style={{ color: 'var(--down)' }}>{error}</span>}
      {!result && !error && <p className="stc-muted">{t.fsEmpty(symbol)}</p>}

      {result && (
        <>
          <span style={{ color: 'var(--text-dim)' }}>
            {t.fsScope(formatDate(result.start), formatDate(result.end), result.total.count)}
          </span>
          <div className="stc-seg" role="group" aria-label={t.fsHorizon} style={{ alignSelf: 'flex-start' }}>
            {HORIZONS.map((h) => (
              <button key={h} className={horizon === h ? 'is-active' : ''} aria-pressed={horizon === h} onClick={() => setHorizon(h)}>
                {t.daysLater(h)}
              </button>
            ))}
          </div>
          <table ref={tableRef} style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ color: 'var(--text-dim)', fontSize: '11px' }}>
                <th style={firstCell}>{t.fsKind}</th>
                <th style={cell}>{t.fsCount}</th>
                <th style={cell} title={t.fsHeldTitle}>{t.fsHeld}</th>
                <th style={cell} title={t.fsOrdinaryTitle}>{t.fsOrdinary}</th>
                <th style={cell} title={t.fsMoveTitle}>{t.fsMove}</th>
              </tr>
            </thead>
            <tbody>
              <tr className="stc-mono" style={{ borderTop: '1px solid var(--panel-border)' }}>
                <td style={{ ...firstCell, fontFamily: "'Archivo', sans-serif", fontWeight: 600 }}>{t.fsAll}</td>
                <ScoreCells row={result.total} horizon={horizon} />
              </tr>
              {ranked(result.kinds, horizon).map((kind) => {
                const thin = (kind.horizons[horizon]?.count ?? 0) < MIN_SAMPLE;
                const open = openKind === kind.kind;
                return (
                  <Fragment key={kind.kind}>
                    <tr
                      className={`stc-mono ${kind.count ? 'stc-row' : ''}`}
                      style={{ borderTop: '1px solid var(--panel-border)', opacity: thin ? 0.55 : 1 }}
                      onClick={kind.count ? () => setOpenKind(open ? null : kind.kind) : undefined}
                    >
                      <td style={{ ...firstCell, fontFamily: "'Archivo', sans-serif" }}>
                        {kind.count ? (
                          <button className="stc-score-kind" aria-expanded={open}>
                            {t.fmKinds[kind.kind]}
                          </button>
                        ) : (
                          t.fmKinds[kind.kind]
                        )}
                      </td>
                      <ScoreCells row={kind} horizon={horizon} />
                    </tr>
                    {open && (
                      <tr>
                        <td colSpan={5} style={{ padding: '0 0 8px' }}>
                          <div className="stc-touch-list" style={{ maxHeight: '220px' }}>
                            {kind.events.map((event) => {
                              const move = event.moves[horizon];
                              return (
                                <button
                                  key={`${event.start}-${event.stop}`}
                                  className={`stc-touch-row stc-mono ${selected === event ? 'is-active' : ''}`}
                                  aria-pressed={selected === event}
                                  onClick={() => onSelect(event)}
                                >
                                  <span>
                                    {formatDate(event.stop)} {event.direction === 'up' ? '↑' : '↓'}
                                  </span>
                                  <span style={{ color: move == null ? 'var(--text-dim)' : move > 0 ? 'var(--up)' : 'var(--down)' }}>
                                    {move == null ? t.fsPending : `${move > 0 ? t.fsDidHold : t.fsDidNot} ${formatMove(move)}`}
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
          <span style={{ fontSize: '12px', color: 'var(--text-faint)' }}>{t.fsNote}</span>
        </>
      )}
    </div>
  );
}

export default FormationScoresWidget;
