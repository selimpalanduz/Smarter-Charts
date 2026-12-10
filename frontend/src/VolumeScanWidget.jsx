import { useRef, useState } from 'react';
import { API_BASE } from './config.js';
import CsvButton from './exportTable.jsx';
import { useT } from './i18n.js';

function formatNum(value, locale) {
  if (value == null) return '-';
  return value.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const cell = { padding: '6px 8px', textAlign: 'right', whiteSpace: 'nowrap' };
const firstCell = { ...cell, textAlign: 'left' };

// Kept in step with STREAK_MIN_RVOL in backend/volume_scanner.py: there it
// decides which symbols get a previous-day reading, here which rows count as
// a second day.
// backend/volume_scanner.py'deki STREAK_MIN_RVOL ile ayni tutuluyor: orada
// hangi sembollerin dun olcumu alacagini, burada hangi satirlarin ikinci gun
// sayilacagini belirliyor.
const STREAK_MIN_RVOL = 3;

const isStreak = (row) => row.RVOL >= STREAK_MIN_RVOL && (row.RVOLPrev ?? 0) >= STREAK_MIN_RVOL;

function VolumeScanWidget({ onSelectSymbol }) {
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [onlyBreakouts, setOnlyBreakouts] = useState(false);
  const [onlyStreak, setOnlyStreak] = useState(false);
  const tableRef = useRef(null);
  const t = useT();

  async function loadScan(refresh = false) {
    setLoading(true);
    setError(null);
    try {
      const url = `${API_BASE}/api/scan/volume${refresh ? '?refresh=true' : ''}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setResults(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const hasScanned = results.length > 0 || error !== null;
  const visibleRows = results.filter(
    (r) => (!onlyBreakouts || r.Breakout != null) && (!onlyStreak || isStreak(r))
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="stc-panel-title">{t.volumeScan}</span>
        <span style={{ display: 'flex', gap: '6px' }}>
          {visibleRows.length > 0 && <CsvButton tableRef={tableRef} name={t.volumeScan} />}
          <button className="stc-btn" onClick={() => loadScan(hasScanned)} disabled={loading}>
            {loading ? '…' : hasScanned ? t.refresh : t.scan}
          </button>
        </span>
      </div>

      {error && <p style={{ color: 'var(--down)', fontSize: '12px', margin: 0 }}>{error}</p>}

      {!hasScanned && !loading && <p className="stc-muted">{t.scanHint(563)}</p>}

      {hasScanned && (
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          <label className="stc-checkbox-row" style={{ fontSize: '13px', padding: '4px 0' }}>
            <input type="checkbox" checked={onlyBreakouts} onChange={(e) => setOnlyBreakouts(e.target.checked)} />
            {t.onlyBreakouts}
          </label>
          <label className="stc-checkbox-row" style={{ fontSize: '13px', padding: '4px 0' }} title={t.streakTitle}>
            <input type="checkbox" checked={onlyStreak} onChange={(e) => setOnlyStreak(e.target.checked)} />
            {t.onlyStreak}
          </label>
        </div>
      )}

      {hasScanned && (
        <div style={{ overflowY: 'auto', maxHeight: '420px', border: '1px solid var(--panel-border)', borderRadius: '3px' }}>
          <table ref={tableRef} style={{ width: '100%', fontSize: '12.5px', borderCollapse: 'collapse' }}>
            <thead>
              <tr className="stc-mono" style={{ color: 'var(--text-dim)', fontSize: '11px', position: 'sticky', top: 0, background: 'var(--panel-bg)' }}>
                <th style={firstCell}>{t.colSymbol}</th>
                <th style={cell}>RVOL</th>
                <th style={cell} title={t.prevRvolTitle}>{t.colPrevRvol}</th>
                <th style={cell}>{t.colClose}</th>
                <th style={cell} title={t.breakoutTitle}>{t.colBreakout}</th>
              </tr>
            </thead>
            <tbody className="stc-mono">
              {visibleRows.map((row) => (
                <tr key={row.Symbol} className="stc-row" onClick={() => onSelectSymbol(row.Symbol)}>
                  <td style={{ ...firstCell, color: 'var(--text-strong)', fontWeight: 600 }}>{row.Symbol}</td>
                  <td style={cell}>{formatNum(row.RVOL, t.locale)}</td>
                  <td style={{ ...cell, color: isStreak(row) ? 'var(--up)' : 'var(--text-dim)' }}>
                    {formatNum(row.RVOLPrev, t.locale)}
                  </td>
                  <td style={cell}>{formatNum(row.Close, t.locale)}</td>
                  <td style={{ ...cell, color: row.Breakout != null ? 'var(--up)' : 'var(--text-dim)' }}>
                    {row.Breakout != null ? `↑ ${formatNum(row.Breakout, t.locale)}` : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default VolumeScanWidget;
