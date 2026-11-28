import { useEffect, useRef, useState } from 'react';
import { addTrade } from './portfolioApi.js';

const WIDTH = 236;
// Roughly the panel's own height. Used only to keep it off the bottom edge, so
// being a few pixels out costs nothing.
// Kabaca panelin kendi yüksekliği. Yalnızca alt kenardan uzak tutmak için, yani
// birkaç piksel şaşması bir şeye mal olmuyor.
const HEIGHT = 232;

// The bar's own four prices, as one-tap corrections to the level that was
// clicked. Clicking a candle lands wherever the pointer was; a real fill is
// usually one of these four.
// Barın kendi dört fiyatı, tıklanan seviyeye tek dokunuşluk düzeltme olarak.
// Muma tıklamak imlecin olduğu yere düşüyor; gerçek bir gerçekleşme ise
// genelde bu dördünden biri.
const BAR_FIELDS = [
  ['Open', 'tkOpen'],
  ['High', 'tkHigh'],
  ['Low', 'tkLow'],
  ['Close', 'tkClose'],
];

function displayDate(iso) {
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

function TradeTicket({ symbol, ticket, str, width, height, onClose, onSaved }) {
  const [side, setSide] = useState('buy');
  const [quantity, setQuantity] = useState('');
  const [price, setPrice] = useState(() => ticket.price.toFixed(2));
  const [fee, setFee] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const panelRef = useRef(null);
  const qtyRef = useRef(null);

  // Opened by a click on the chart, so the first field is focused: the date and
  // the price already came from that click, the share count never can.
  // Grafikte bir tıklamayla açılıyor, o yüzden ilk alan odakta: tarih ve fiyat
  // o tıklamadan geldi, adet hiçbir zaman gelemez.
  useEffect(() => {
    qtyRef.current?.focus();
  }, []);

  // A click anywhere else on the page closes it. Mousedown rather than click,
  // so it does not also count as a click on the chart underneath.
  // Sayfanın başka bir yerine tıklamak kapatıyor. Click değil mousedown; böylece
  // altındaki grafiğe tıklama olarak da sayılmıyor.
  useEffect(() => {
    function onDown(e) {
      if (!panelRef.current?.contains(e.target)) onClose();
    }
    document.addEventListener('mousedown', onDown, true);
    return () => document.removeEventListener('mousedown', onDown, true);
  }, [onClose]);

  async function submit() {
    setError(null);
    const qty = Number(quantity);
    const unit = Number(price);
    if (!(qty > 0) || !(unit >= 0)) {
      setError(str.pfNeedNumbers);
      return;
    }
    setBusy(true);
    try {
      await addTrade({
        symbol,
        side,
        date: ticket.date,
        quantity: qty,
        price: unit,
        fee: Number(fee) || 0,
        note: null,
      });
      onSaved();
    } catch (e) {
      setError(str.pfSaveFailed(e.detail?.code ?? e.status));
      setBusy(false);
    }
  }

  const field = (label, value, setValue, ref) => (
    <label style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
      <span style={{ width: '58px', color: 'var(--text-dim)', fontSize: '11px' }}>{label}</span>
      <input
        ref={ref}
        className="stc-input"
        type="number"
        min="0"
        step="any"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') submit();
        }}
        style={{ flex: 1, width: 0, padding: '4px 7px', textAlign: 'right' }}
      />
    </label>
  );

  return (
    <div
      ref={panelRef}
      className="stc-header"
      role="dialog"
      aria-label={str.tkTitle(symbol)}
      style={{
        position: 'absolute',
        left: Math.max(8, Math.min(ticket.x + 14, width - WIDTH - 8)),
        top: Math.max(8, Math.min(ticket.y - 20, height - HEIGHT - 8)),
        zIndex: 40,
        flexDirection: 'column',
        alignItems: 'stretch',
        gap: '7px',
        padding: '10px',
        width: `${WIDTH}px`,
        fontSize: '12px',
        color: 'var(--text)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'baseline', gap: '6px' }}>
        <strong style={{ fontSize: '13px', color: 'var(--text-strong)' }}>{symbol}</strong>
        <span style={{ color: 'var(--text-dim)' }}>{str.tkOn(displayDate(ticket.date))}</span>
      </div>

      <div className="stc-seg" role="group" aria-label={str.pfSide}>
        {['buy', 'sell'].map((option) => (
          <button
            key={option}
            type="button"
            className={side === option ? 'is-active' : ''}
            aria-pressed={side === option}
            onClick={() => setSide(option)}
            style={{ flex: 1 }}
          >
            {option === 'buy' ? str.pfBuy : str.pfSell}
          </button>
        ))}
      </div>

      {field(str.pfQuantity, quantity, setQuantity, qtyRef)}
      {field(str.pfPrice, price, setPrice)}
      {field(str.pfFee, fee, setFee)}

      <div style={{ display: 'flex', gap: '4px' }}>
        {BAR_FIELDS.map(([key, labelKey]) => (
          <button
            key={key}
            type="button"
            className="stc-btn"
            onClick={() => setPrice(ticket.bar[key].toFixed(2))}
            title={`${str[labelKey]} ${ticket.bar[key].toFixed(2)}`}
            style={{ flex: 1, height: '24px', padding: 0, fontSize: '10px' }}
          >
            {str[labelKey]}
          </button>
        ))}
      </div>

      {error && <span style={{ color: 'var(--down)' }}>{error}</span>}

      <div style={{ display: 'flex', gap: '6px' }}>
        <button type="button" className="stc-btn" onClick={onClose} style={{ flex: 1 }}>
          {str.tkCancel}
        </button>
        <button
          type="button"
          className="stc-btn stc-btn-primary"
          onClick={submit}
          disabled={busy}
          style={{ flex: 1 }}
        >
          {busy ? str.pfSaving : str.pfSave}
        </button>
      </div>
    </div>
  );
}

export default TradeTicket;
