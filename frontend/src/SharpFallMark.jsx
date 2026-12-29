import { useT } from './i18n.js';
import { WarningIcon } from './icons.jsx';

// Set by backend/sharp_fall.py on a stock that fell sharply on its own within
// the last 20 trading days: an icon in the scan tables, icon and text on the
// chart.
// backend/sharp_fall.py, son 20 işlem gününde tek başına sert düşen hissede
// dolduruyor: tarama tablolarında ikon, grafikte ikon ve yazı.
export default function SharpFallMark({ fall, withText = false }) {
  const t = useT();
  if (!fall) return null;
  const text = t.sharpFallText(Math.abs(fall.pct).toFixed(1), fall.daysAgo);
  return (
    <span
      role="img"
      aria-label={`${text}. ${t.sharpFallHint}`}
      title={`${text}. ${t.sharpFallHint}`}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '5px',
        marginLeft: withText ? 0 : '4px',
        verticalAlign: '-1px',
        fontSize: '12px',
        fontWeight: 500,
        whiteSpace: 'nowrap',
        color: 'var(--down)',
        pointerEvents: 'auto',
      }}
    >
      <WarningIcon size={withText ? 13 : 11} />
      {withText && text}
    </span>
  );
}
