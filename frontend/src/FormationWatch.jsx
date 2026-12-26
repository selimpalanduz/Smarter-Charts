import { useEffect, useState } from 'react';
import { API_BASE } from './config.js';
import { useT } from './i18n.js';

function distance(level, close) {
  return Math.abs((level / close - 1) * 100).toFixed(1);
}

function Detail({ formation, close }) {
  const t = useT();
  const dim = { fontSize: '12px', color: 'var(--text-dim)' };
  if (formation.status === 'forming') {
    const { up, down } = formation.levels;
    return (
      <>
        {up != null && <span style={dim}>{t.fwBreaksUp(up.toFixed(2), distance(up, close))}</span>}
        {down != null && <span style={dim}>{t.fwBreaksDown(down.toFixed(2), distance(down, close))}</span>}
      </>
    );
  }
  const { zone, kind, completed, started } = formation;
  const shoulder = kind === 'head_shoulders' || kind === 'inverse_head_shoulders';
  const waiting = shoulder ? t.fwShoulder : zone.side === 'high' ? t.fwTopTouch : t.fwBottomTouch;
  return (
    <>
      <span style={dim}>{`${waiting}: ${zone.low.toFixed(2)} – ${zone.high.toFixed(2)}`}</span>
      {started > 0 && <span style={dim}>{t.fwRecord(completed, started)}</span>}
    </>
  );
}

// What the open symbol is forming today. `version` changes with the last bar,
// so newer candles ask again.
// Açık hissede bugün ne oluşuyor. `version` son barla değişiyor; yeni mumlar
// gelince yeniden soruluyor.
function FormationWatch({ symbol, version, selected, onSelect }) {
  const t = useT();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setData(null);
    setFailed(false);
    if (!version) return undefined;
    let cancelled = false;
    fetch(`${API_BASE}/api/formation-watch/${symbol}`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((body) => !cancelled && setData(body))
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [symbol, version]);

  const shapes = data ? [...data.forming, ...data.possible] : [];
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <span className="stc-section-title" style={{ margin: 0, borderBottom: 'none', paddingBottom: 0 }}>{t.fwTitle}</span>
      {failed && <span style={{ color: 'var(--down)' }}>{t.loadFailed}</span>}
      {!data && !failed && <span style={{ opacity: 0.6 }}>{t.searching}</span>}
      {data && shapes.length === 0 && <span className="stc-muted">{t.fwNone}</span>}
      {shapes.length > 0 && (
        <div className="stc-touch-list">
          {shapes.map((f) => (
            <button
              key={`${f.status}-${f.kind}-${f.start}`}
              className={`stc-touch-row ${selected === f ? 'is-active' : ''}`}
              aria-pressed={selected === f}
              onClick={() => onSelect(f)}
              style={{ flexDirection: 'column', gap: '3px', alignItems: 'stretch' }}
            >
              <span style={{ display: 'flex', justifyContent: 'space-between', gap: '10px' }}>
                <strong style={{ fontWeight: 600 }}>{t.fmKinds[f.kind]}</strong>
                <span style={{ color: f.status === 'forming' ? 'var(--accent)' : 'var(--text-dim)' }}>
                  {f.status === 'forming' ? t.fmForming : t.fwPossible}
                </span>
              </span>
              <Detail formation={f} close={data.close} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default FormationWatch;
