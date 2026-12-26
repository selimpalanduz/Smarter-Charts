import { useEffect, useRef, useState } from 'react';
import { useT } from './i18n.js';
import { CloseIcon } from './icons.jsx';

const DEFAULT_BAND_PCT = '0.5';
const MAX_BAND_PCT = 20;
// Absorbs float noise, so a price sitting exactly on the band's edge counts.
// Kayan nokta hatasını yutuyor; aralığın tam sınırındaki fiyat sayılıyor.
const EPSILON = 1e-6;

function formatDate(iso) {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

// Which of a day's four prices fall inside the band. A high or low counts as a
// wick only when it stands clear of the body; otherwise it is the open or the
// close under a second name.
// Bir günün dört fiyatından hangileri aralığa düşüyor. En yüksek ya da en
// düşük, yalnız gövdenin dışına taşıyorsa iğne sayılıyor; yoksa açılışın veya
// kapanışın ikinci adından ibaret.
function touchesOf(row, low, high) {
  const inside = (value) => value != null && value >= low - EPSILON && value <= high + EPSILON;
  const touches = [];
  if (row.High > Math.max(row.Open, row.Close) + EPSILON && inside(row.High)) touches.push({ kind: 'upper', price: row.High });
  if (row.Low < Math.min(row.Open, row.Close) - EPSILON && inside(row.Low)) touches.push({ kind: 'lower', price: row.Low });
  if (inside(row.Open)) touches.push({ kind: 'open', price: row.Open });
  if (inside(row.Close)) touches.push({ kind: 'close', price: row.Close });
  return touches;
}

function PriceTouchWidget({ price, rows, onSelectDay, onClose }) {
  const t = useT();
  const rootRef = useRef(null);
  const [band, setBand] = useState(DEFAULT_BAND_PCT);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    setSelected(null);
    rootRef.current?.scrollIntoView({ block: 'nearest' });
  }, [price]);

  const pct = Math.min(Math.max(Number(band) || 0, 0), MAX_BAND_PCT);
  const low = price * (1 - pct / 100);
  const high = price * (1 + pct / 100);
  const days = rows
    .map((row) => ({ date: row.Date.slice(0, 10), touches: touchesOf(row, low, high) }))
    .filter((day) => day.touches.length > 0)
    .reverse();

  function handleSelect(day) {
    setSelected(day.date);
    onSelectDay(day.date, day.touches[0].price);
  }

  return (
    <div ref={rootRef} style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12.5px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="stc-panel-title">{t.touchTitle(price.toFixed(2))}</span>
        <button className="stc-icon-btn" onClick={onClose} aria-label={t.close} title={t.close}>
          <CloseIcon size={15} />
        </button>
      </div>

      <label style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <span style={{ color: 'var(--text-dim)' }}>{t.touchBand}</span>
        <input
          className="stc-input"
          type="number"
          min="0"
          max={MAX_BAND_PCT}
          step="0.1"
          value={band}
          onChange={(e) => setBand(e.target.value)}
          style={{ width: '72px' }}
        />
        <span className="stc-mono" style={{ color: 'var(--text-dim)' }}>
          {low.toFixed(2)} – {high.toFixed(2)}
        </span>
      </label>

      {days.length === 0 ? (
        <p className="stc-muted">{t.touchEmpty}</p>
      ) : (
        <div className="stc-touch-list">
          {days.map((day) => (
            <button
              key={day.date}
              className={`stc-touch-row ${selected === day.date ? 'is-active' : ''}`}
              onClick={() => handleSelect(day)}
            >
              <span className="stc-mono">{formatDate(day.date)}</span>
              <span className="stc-touch-prices">
                {day.touches.map((touch) => (
                  <span key={touch.kind}>
                    <span style={{ color: 'var(--text-dim)' }}>{t.touchKinds[touch.kind]}</span>
                    <span className="stc-mono">{touch.price.toFixed(2)}</span>
                  </span>
                ))}
              </span>
            </button>
          ))}
        </div>
      )}

      {rows.length > 0 && (
        <span style={{ fontSize: '12px', color: 'var(--text-faint)' }}>
          {t.touchScope(days.length, formatDate(rows[0].Date.slice(0, 10)))}
        </span>
      )}
    </div>
  );
}

export default PriceTouchWidget;
