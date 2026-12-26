import { useT } from './i18n.js';
import { CloseIcon } from './icons.jsx';

export const FORMATION_PERIODS = [3, 6, 12, 24];

function formatDate(iso) {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

function StatusLine({ formation }) {
  const t = useT();
  if (formation.status === 'forming') return <span style={{ color: 'var(--accent)' }}>{t.fmForming}</span>;
  const up = formation.direction === 'up';
  return (
    <span style={{ color: up ? 'var(--up)' : 'var(--down)' }}>
      {up ? t.fmBrokeUp(formatDate(formation.stop)) : t.fmBrokeDown(formatDate(formation.stop))}
    </span>
  );
}

function FormationsWidget({ state, watch, selected, onSearch, onSelect, onClose }) {
  const t = useT();
  const { loading, error, data, months } = state ?? {};
  const errorText = error && (t.patternErrors[error.code]?.(error.limit) ?? error.message);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '12.5px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="stc-panel-title">{t.fmTitle}</span>
        {state && (
          <button className="stc-icon-btn" onClick={onClose} aria-label={t.close} title={t.close}>
            <CloseIcon size={15} />
          </button>
        )}
      </div>

      {watch}

      <div className="stc-seg" role="group" aria-label={t.fmPeriod} style={{ alignSelf: 'flex-start' }}>
        {FORMATION_PERIODS.map((m) => (
          <button key={m} className={months === m ? 'is-active' : ''} aria-pressed={months === m} onClick={() => onSearch(m)}>
            {t.fmPeriods[m]}
          </button>
        ))}
      </div>

      {!state && <p className="stc-muted">{t.fmEmpty}</p>}
      {loading && <span style={{ opacity: 0.6 }}>{t.searching}</span>}
      {error && <span style={{ color: 'var(--down)' }}>{errorText}</span>}

      {data && (
        <>
          <span style={{ opacity: 0.7 }}>
            {formatDate(data.start)} – {formatDate(data.end)}
          </span>
          {data.formations.length === 0 ? (
            <p className="stc-muted">{t.fmNone}</p>
          ) : (
            <div className="stc-touch-list">
              {data.formations.map((f) => (
                <button
                  key={`${f.kind}-${f.start}-${f.end}`}
                  className={`stc-touch-row ${selected === f ? 'is-active' : ''}`}
                  aria-pressed={selected === f}
                  onClick={() => onSelect(f)}
                  style={{ flexDirection: 'column', gap: '3px', alignItems: 'stretch' }}
                >
                  <span style={{ display: 'flex', justifyContent: 'space-between', gap: '10px' }}>
                    <strong style={{ fontWeight: 600 }}>{t.fmKinds[f.kind]}</strong>
                    <StatusLine formation={f} />
                  </span>
                  <span className="stc-mono" style={{ fontSize: '12px', color: 'var(--text-dim)' }}>
                    {formatDate(f.start)} – {formatDate(f.end)}
                  </span>
                </button>
              ))}
            </div>
          )}
          <span style={{ fontSize: '12px', color: 'var(--text-faint)' }}>{t.fmNote}</span>
        </>
      )}
    </div>
  );
}

export default FormationsWidget;
