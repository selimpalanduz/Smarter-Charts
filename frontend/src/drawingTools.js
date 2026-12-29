import { colors } from './theme.js';

class BasePaneView {
  constructor(source) {
    this._source = source;
  }
  update() {}
  renderer() {
    const source = this._source;
    return {
      draw: (target) => {
        target.useMediaCoordinateSpace(({ context, mediaSize }) => {
          source._draw(context, mediaSize);
        });
      },
    };
  }
}

// Same view, but painted under the series instead of over it — for fills
// solid enough to hide a candle.
// Aynı görünüm, serinin üstüne değil altına boyanıyor — bir mumu örtecek
// kadar koyu dolgular için.
class UnderlayPaneView extends BasePaneView {
  zOrder() {
    return 'bottom';
  }
}

// All three shapes draw their endpoints with this, so the size is set once.
// Üç şekil de uçlarını bununla çiziyor, boyut bir kez ayarlanıyor.
const HANDLE_RADIUS = 6;

// A rectangle's fill is its own colour, thinned. Written out rather than
// relying on an 8-digit hex, which older canvas implementations read as
// opaque.
// Dikdörtgenin dolgusu kendi renginin inceltilmişi. 8 haneli hex'e
// güvenmek yerine açık yazıldı; eski canvas uygulamaları onu opak okuyor.
function withAlpha(hex, alpha) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

function drawHandle(ctx, x, y, color) {
  ctx.save();
  ctx.beginPath();
  ctx.arc(x, y, HANDLE_RADIUS, 0, Math.PI * 2);
  ctx.fillStyle = colors().chartBg;
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = color;
  ctx.stroke();
  ctx.restore();
}

function distanceToSegment(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lengthSq = dx * dx + dy * dy;
  let t = lengthSq === 0 ? 0 : ((px - x1) * dx + (py - y1) * dy) / lengthSq;
  t = Math.max(0, Math.min(1, t));
  const closestX = x1 + t * dx;
  const closestY = y1 + t * dy;
  return Math.hypot(px - closestX, py - closestY);
}

// A handle is grabbed from a little further out than the circle it draws, so
// it can be caught without landing exactly on the dot.
// Tutamak, çizdiği çemberden biraz daha geniş bir alandan yakalanıyor; böylece
// tam noktanın üstüne basmadan tutulabiliyor.
const HANDLE_GRAB = HANDLE_RADIUS + 5;

// The three two-point shapes move the same way, so they share one set of
// methods rather than carrying three copies. A shape exposes its endpoints
// only while selected: an unselected line is dragged by its body, and handles
// that cannot be seen should not be grabbable either.
// Üç iki-noktalı şekil aynı şekilde taşınıyor, bu yüzden üç kopya taşımak
// yerine tek bir metot kümesini paylaşıyorlar. Şekil uçlarını yalnız seçiliyken
// açıyor: seçili olmayan çizgi gövdesinden sürükleniyor ve görünmeyen tutamak
// tutulabilir de olmamalı.
const twoPointDrag = {
  // A locked shape stays visible, selectable and deletable; what it stops
  // doing is moving. Dragging is the only thing a lock takes away, so the
  // single thing it changes is that no handle and no body is ever grabbed.
  // Kilitli şekil görünür, seçilebilir ve silinebilir kalıyor; bıraktığı şey
  // yer değiştirmek. Kilidin aldığı tek şey sürükleme, o yüzden değiştirdiği
  // tek şey ne bir tutamağın ne gövdenin asla tutulamaması.
  setLocked(value) {
    this._locked = value === true;
    this._requestUpdate?.();
  },
  isLocked() {
    return this._locked === true;
  },
  hitHandle(x, y) {
    if (!this._selected || this._locked) return null;
    const c = this._coords();
    if (!c) return null;
    if (Math.hypot(x - c.x1, y - c.y1) <= HANDLE_GRAB) return 'p1';
    if (Math.hypot(x - c.x2, y - c.y2) <= HANDLE_GRAB) return 'p2';
    return null;
  },
  getPoints() {
    return { p1: { ...this._p1 }, p2: { ...this._p2 } };
  },
  setPoints(p1, p2) {
    this._p1 = p1;
    this._p2 = p2;
    this._requestUpdate?.();
  },
  movePoint(which, point) {
    if (which === 'p1') this._p1 = point;
    else this._p2 = point;
    this._requestUpdate?.();
  },
  // One setter for all three, because each shape reads a different key: the
  // line and the ladder draw with `color`, the rectangle with `borderColor`
  // and `fillColor`. Writing all of them keeps the mixin from needing an
  // override, which Object.assign would overwrite anyway. `null` clears them,
  // and the shape falls back to the theme's drawing colour.
  // Üçü için tek setter, çünkü her şekil başka bir anahtarı okuyor: çizgi ve
  // merdiven `color` ile, dikdörtgen `borderColor` ve `fillColor` ile
  // çiziyor. Hepsini yazmak, mixin'in bir override'a ihtiyaç duymasını
  // engelliyor; zaten Object.assign onu ezerdi. `null` hepsini siliyor ve
  // şekil temanın çizim rengine düşüyor.
  setColor(color) {
    this._options.color = color ?? undefined;
    this._options.borderColor = color ?? undefined;
    this._options.fillColor = color ? withAlpha(color, 0.12) : undefined;
    this._requestUpdate?.();
  },
  getColor() {
    return this._options.color ?? null;
  },
  // Placed rather than drawn by hand (read back from storage, or put back by
  // an undo), so it has to ask for its first paint.
  // Elle çizilmek yerine yerleştirildi (depodan geri okundu ya da geri alma
  // koydu), o yüzden ilk boyamasını istemek zorunda.
  requestRedraw() {
    this._requestUpdate?.();
  },
  // Where each endpoint sits on screen right now. A body drag works in pixels
  // and converts back once, so the shape keeps its shape instead of being
  // rebuilt from two independently rounded times.
  // Her ucun şu an ekranda nerede olduğu. Gövde sürüklemesi piksel üstünde
  // çalışıp sonunda bir kez geri çeviriyor; böylece şekil, ayrı ayrı
  // yuvarlanmış iki zamandan yeniden kurulmak yerine biçimini koruyor.
  handleCoords() {
    return this._coords();
  },
};

export class TrendLinePrimitive {
  // What the shape is called when it is written down and read back. The
  // persisted drawings name their tool by this, so renaming one breaks what is
  // already saved -- loadDrawings drops a kind it does not know.
  // Şekil kaydedilip geri okunurken taşıdığı ad. Saklanan çizimler aracını
  // bununla söylüyor; biri yeniden adlandırılırsa saklanmış olan bozulur --
  // loadDrawings tanımadığı bir türü atıyor.
  kind = 'trendline';
  constructor(p1, p2, options = {}) {
    this._p1 = p1;
    this._p2 = p2;
    this._options = { lineWidth: 2, preview: false, ...options };
    this._selected = false;
    this._extendLeft = false;
    this._extendRight = false;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  setSecondPoint(p2) {
    this._p2 = p2;
    this._requestUpdate?.();
  }
  setSelected(selected) {
    this._selected = selected;
    this._requestUpdate?.();
  }
  setExtendLeft(value) {
    this._extendLeft = value;
    this._requestUpdate?.();
  }
  setExtendRight(value) {
    this._extendRight = value;
    this._requestUpdate?.();
  }
  getExtend() {
    return { left: this._extendLeft, right: this._extendRight };
  }
  _coords() {
    if (!this._chart || !this._series) return null;
    const x1 = this._chart.timeScale().timeToCoordinate(this._p1.time);
    const y1 = this._series.priceToCoordinate(this._p1.price);
    const x2 = this._chart.timeScale().timeToCoordinate(this._p2.time);
    const y2 = this._series.priceToCoordinate(this._p2.price);
    if (x1 === null || y1 === null || x2 === null || y2 === null) return null;
    return { x1, y1, x2, y2 };
  }
  hitTest(x, y) {
    const c = this._coords();
    if (!c) return false;
    return distanceToSegment(x, y, c.x1, c.y1, c.x2, c.y2) <= 6;
  }
  _draw(ctx, mediaSize) {
    const c = this._coords();
    if (!c) return;
    const { x1, y1, x2, y2 } = c;

    let leftX = x1, leftY = y1, rightX = x2, rightY = y2;
    if (x1 > x2) {
      leftX = x2; leftY = y2; rightX = x1; rightY = y1;
    }

    if ((this._extendLeft || this._extendRight) && rightX !== leftX) {
      const slope = (rightY - leftY) / (rightX - leftX);
      if (this._extendLeft) {
        leftY = leftY + slope * (0 - leftX);
        leftX = 0;
      }
      if (this._extendRight) {
        rightY = rightY + slope * (mediaSize.width - rightX);
        rightX = mediaSize.width;
      }
    }

    ctx.save();
    ctx.strokeStyle = this._options.color ?? colors().drawing;
    ctx.lineWidth = this._selected ? this._options.lineWidth + 1.5 : this._options.lineWidth;
    if (this._options.preview) {
      ctx.setLineDash([6, 4]);
      ctx.globalAlpha = 0.7;
    }
    ctx.beginPath();
    ctx.moveTo(leftX, leftY);
    ctx.lineTo(rightX, rightY);
    ctx.stroke();
    ctx.restore();

    if (this._selected && !this._locked) {
      drawHandle(ctx, x1, y1, this._options.color ?? colors().drawing);
      drawHandle(ctx, x2, y2, this._options.color ?? colors().drawing);
    }
  }
}

// The retracement levels, as fractions of the move between the two anchors.
// 0 sits on the first point and 1 on the second, so a high-to-low drag reads
// downwards and a low-to-high drag reads upwards without a separate case.
// Düzeltme seviyeleri, iki çıpa arasındaki hareketin kesirleri olarak. 0 ilk
// noktada, 1 ikincisinde; böylece tepeden dibe çekiş aşağı, dipten tepeye
// çekiş yukarı okunuyor, ayrı bir durum yazmaya gerek kalmıyor.
export const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
const FIB_LABEL_PAD = 4;

export class FibonacciPrimitive {
  kind = 'fib';
  constructor(p1, p2, options = {}) {
    this._p1 = p1;
    this._p2 = p2;
    this._options = { lineWidth: 1, preview: false, ...options };
    this._selected = false;
    this._extendLeft = options.extendLeft === true;
    this._extendRight = options.extendRight === true;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  setSecondPoint(p2) {
    this._p2 = p2;
    this._requestUpdate?.();
  }
  setSelected(selected) {
    this._selected = selected;
    this._requestUpdate?.();
  }
  // Attaching alone does not repaint, so an instance that is placed rather
  // than drawn by hand has to ask for it.
  // Eklemek tek başına yeniden boyamıyor, elle çizilmek yerine yerleştirilen
  // bir örneğin bunu istemesi gerekiyor.
  requestRedraw() {
    this._requestUpdate?.();
  }
  setExtendLeft(value) {
    this._extendLeft = value;
    this._requestUpdate?.();
  }
  setExtendRight(value) {
    this._extendRight = value;
    this._requestUpdate?.();
  }
  getExtend() {
    return { left: this._extendLeft, right: this._extendRight };
  }
  _coords() {
    if (!this._chart || !this._series) return null;
    const x1 = this._chart.timeScale().timeToCoordinate(this._p1.time);
    const y1 = this._series.priceToCoordinate(this._p1.price);
    const x2 = this._chart.timeScale().timeToCoordinate(this._p2.time);
    const y2 = this._series.priceToCoordinate(this._p2.price);
    if (x1 === null || y1 === null || x2 === null || y2 === null) return null;
    return { x1, y1, x2, y2 };
  }
  // Anywhere inside the ladder, not just on a line: the lines are a pixel
  // wide and the thing the reader thinks they are clicking is the block.
  // Merdivenin içinde herhangi bir yer, yalnızca çizgi üstü değil: çizgiler
  // bir piksel ve okurun tıkladığını sandığı şey bloğun kendisi.
  hitTest(x, y) {
    const c = this._coords();
    if (!c) return false;
    const left = Math.min(c.x1, c.x2);
    const right = Math.max(c.x1, c.x2);
    const top = Math.min(c.y1, c.y2);
    const bottom = Math.max(c.y1, c.y2);
    return x >= left - 6 && x <= right + 6 && y >= top - 6 && y <= bottom + 6;
  }
  _draw(ctx, mediaSize) {
    const c = this._coords();
    if (!c) return;
    const blockLeft = Math.min(c.x1, c.x2);
    const blockRight = Math.max(c.x1, c.x2);
    // The lines run to the pane edge when extended; the labels stay on the
    // block, because a level is read off the move it measures and a label at
    // the far edge no longer says which ladder it belongs to.
    // Uzatıldığında çizgiler panelin kenarına kadar gidiyor; etiketler blokta
    // kalıyor, çünkü bir seviye ölçtüğü hareketin üstünden okunuyor ve uzak
    // kenardaki bir etiket hangi merdivene ait olduğunu artık söylemiyor.
    const left = this._extendLeft ? 0 : blockLeft;
    const right = this._extendRight ? mediaSize.width : blockRight;

    ctx.save();
    const color = this._options.color ?? colors().drawing;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = this._options.lineWidth;
    ctx.font = '11px ui-monospace, monospace';
    ctx.textBaseline = 'bottom';
    if (this._options.preview) {
      ctx.setLineDash([6, 4]);
      ctx.globalAlpha = 0.7;
    }

    // The two anchors keep the full line; the levels between them are drawn
    // a step back, so the move being measured stays the stronger shape without
    // the levels themselves being hard to read. They sat at 0.55 and were too
    // faint against the candles.
    // İki çıpa tam çizgiyi koruyor; aralarındaki seviyeler bir adım geride
    // çiziliyor ki ölçülen hareket baskın şekil olsun ama seviyelerin kendisi
    // de zor okunmasın. 0,55'teydiler ve mumların üstünde fazla soluktu.
    FIB_LEVELS.forEach((level) => {
      const y = c.y1 + (c.y2 - c.y1) * level;
      const anchor = level === 0 || level === 1;
      ctx.globalAlpha = this._options.preview ? 0.7 : anchor ? 1 : 0.8;
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right, y);
      ctx.stroke();

      const price = this._p1.price + (this._p2.price - this._p1.price) * level;
      const text = `${level.toFixed(3).replace(/0+$/, '').replace(/\.$/, '')}  ${price.toFixed(2)}`;
      ctx.fillText(text, blockLeft + FIB_LABEL_PAD, y - 2);
    });
    ctx.restore();

    if (this._selected && !this._locked) {
      drawHandle(ctx, c.x1, c.y1, this._options.color ?? colors().drawing);
      drawHandle(ctx, c.x2, c.y2, this._options.color ?? colors().drawing);
    }
  }
}

export class RectanglePrimitive {
  kind = 'rectangle';
  constructor(p1, p2, options = {}) {
    this._p1 = p1;
    this._p2 = p2;
    this._options = {
      preview: false,
      ...options,
    };
    this._selected = false;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  setSecondPoint(p2) {
    this._p2 = p2;
    this._requestUpdate?.();
  }
  setSelected(selected) {
    this._selected = selected;
    this._requestUpdate?.();
  }
  _coords() {
    if (!this._chart || !this._series) return null;
    const x1 = this._chart.timeScale().timeToCoordinate(this._p1.time);
    const y1 = this._series.priceToCoordinate(this._p1.price);
    const x2 = this._chart.timeScale().timeToCoordinate(this._p2.time);
    const y2 = this._series.priceToCoordinate(this._p2.price);
    if (x1 === null || y1 === null || x2 === null || y2 === null) return null;
    return {
      left: Math.min(x1, x2),
      right: Math.max(x1, x2),
      top: Math.min(y1, y2),
      bottom: Math.max(y1, y2),
      x1, y1, x2, y2,
    };
  }
  hitTest(x, y) {
    const c = this._coords();
    if (!c) return false;
    return x >= c.left && x <= c.right && y >= c.top && y <= c.bottom;
  }
  _draw(ctx) {
    const c = this._coords();
    if (!c) return;

    ctx.save();
    if (this._options.preview) {
      ctx.setLineDash([6, 4]);
      ctx.globalAlpha = 0.7;
    }
    ctx.fillStyle = this._options.fillColor ?? colors().drawingFill;
    ctx.fillRect(c.left, c.top, c.right - c.left, c.bottom - c.top);
    ctx.strokeStyle = this._options.borderColor ?? colors().drawing;
    ctx.lineWidth = this._selected ? 2.5 : 1;
    ctx.strokeRect(c.left, c.top, c.right - c.left, c.bottom - c.top);
    ctx.restore();

    if (this._selected && !this._locked) {
      drawHandle(ctx, c.x1, c.y1, this._options.borderColor ?? colors().drawing);
      drawHandle(ctx, c.x2, c.y2, this._options.borderColor ?? colors().drawing);
    }
  }
}

// Auto-detected support/resistance zone — a filled horizontal band spanning
// the full chart width, drawn from data (not user-placed like the tools
// above), so it has no hitTest/selection behavior.
export class SRZonePrimitive {
  constructor(zone, options = {}) {
    this._zone = zone;
    this._options = { fillColor: 'rgba(150,150,150,0.1)', lineColor: '#888888', label: '', ...options };
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  // attachPrimitive/detachPrimitive don't repaint the chart by themselves.
  // Detaching asks for the repaint here; attaching leaves it to the caller,
  // which attaches a whole set at once.
  detached() {
    this._requestUpdate?.();
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  requestRedraw() {
    this._requestUpdate?.();
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  _draw(ctx, mediaSize) {
    if (!this._series) return;
    const yTop = this._series.priceToCoordinate(this._zone.max);
    const yBottom = this._series.priceToCoordinate(this._zone.min);
    if (yTop === null || yBottom === null) return;
    const yMean = this._series.priceToCoordinate(this._zone.mean);

    ctx.save();
    ctx.fillStyle = this._options.fillColor ?? colors().drawingFill;
    ctx.fillRect(0, yTop, mediaSize.width, Math.max(1, yBottom - yTop));

    if (yMean !== null) {
      ctx.strokeStyle = this._options.lineColor;
      ctx.lineWidth = 1;
      ctx.globalAlpha = 0.6;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(0, yMean);
      ctx.lineTo(mediaSize.width, yMean);
      ctx.stroke();
    }

    if (this._options.label) {
      ctx.globalAlpha = 0.9;
      ctx.setLineDash([]);
      ctx.fillStyle = this._options.lineColor;
      ctx.font = '10px ui-monospace, Consolas, monospace';
      ctx.textBaseline = 'bottom';
      ctx.fillText(this._options.label, 4, yTop - 2);
    }
    ctx.restore();
  }
}

// The line's own price, shown on the price axis where it sits.
// Çizginin fiyatı, durduğu yerde fiyat ekseninde.
class HorizontalLineAxisView {
  constructor(source) {
    this._source = source;
  }
  _y() {
    const series = this._source._series;
    return series ? series.priceToCoordinate(this._source._price) : null;
  }
  coordinate() {
    const y = this._y();
    return y == null ? -1000 : y;
  }
  text() {
    const series = this._source._series;
    if (!series) return '';
    return series.priceFormatter().format(this._source._price);
  }
  textColor() {
    return colors().chartBg;
  }
  backColor() {
    return this._source._options.color ?? colors().drawing;
  }
  visible() {
    return this._y() != null;
  }
  tickVisible() {
    return true;
  }
}

export class HorizontalLinePrimitive {
  kind = 'horizontal';
  constructor(price, options = {}) {
    this._price = price;
    this._options = { lineWidth: 1, ...options };
    this._selected = false;
    this._paneViews = [new BasePaneView(this)];
    this._axisViews = [new HorizontalLineAxisView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  priceAxisViews() {
    return this._axisViews;
  }
  setSelected(selected) {
    this._selected = selected;
    this._requestUpdate?.();
  }
  hitTest(x, y) {
    if (!this._series) return false;
    const lineY = this._series.priceToCoordinate(this._price);
    if (lineY === null) return false;
    return Math.abs(y - lineY) <= 6;
  }
  // It spans the whole width, so there is no end to grab and nothing to drag
  // sideways; the body carries it, in price only.
  // Tüm genişliği kapladığı için tutulacak bir uç ve yana sürüklenecek bir şey
  // yok; gövdesi taşıyor, yalnız fiyatta.
  hitHandle() {
    return null;
  }
  setColor(color) {
    this._options.color = color ?? undefined;
    this._requestUpdate?.();
  }
  getColor() {
    return this._options.color ?? null;
  }
  setLocked(value) {
    this._locked = value === true;
    this._requestUpdate?.();
  }
  isLocked() {
    return this._locked === true;
  }
  // Placed rather than drawn by hand (read back from storage, or put back by
  // an undo), so it has to ask for its first paint the way the auto shapes do.
  // Elle çizilmek yerine yerleştirildi (depodan geri okundu ya da geri alma
  // koydu), o yüzden ilk boyamasını otomatik şekiller gibi istemek zorunda.
  requestRedraw() {
    this._requestUpdate?.();
  }
  getPrice() {
    return this._price;
  }
  setPrice(price) {
    this._price = price;
    this._requestUpdate?.();
  }
  handleCoords() {
    if (!this._series) return null;
    const y = this._series.priceToCoordinate(this._price);
    return y === null ? null : { x1: 0, y1: y, x2: 0, y2: y };
  }
  _draw(ctx, mediaSize) {
    if (!this._chart || !this._series) return;
    const y = this._series.priceToCoordinate(this._price);
    if (y === null) return;

    ctx.save();
    ctx.strokeStyle = this._options.color ?? colors().drawing;
    ctx.lineWidth = this._selected ? this._options.lineWidth + 1.5 : this._options.lineWidth;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(mediaSize.width, y);
    ctx.stroke();
    ctx.restore();
  }
}
// Daily % change of the last bar, shown on the price axis below the last price label.
// Son barın günlük % değişimi, fiyat ekseninde son fiyat etiketinin altında.
const DAILY_CHANGE_LABEL_OFFSET = 20;

export class DailyChangePrimitive {
  constructor() {
    this._series = null;
    this._value = null;
    this._axisViews = [new DailyChangeAxisView(this)];
  }
  attached({ series }) {
    this._series = series;
  }
  detached() {
    this._series = null;
  }
  setValue(value) {
    this._value = value;
  }
  updateAllViews() {}
  priceAxisViews() {
    return this._axisViews;
  }
}

class DailyChangeAxisView {
  constructor(source) {
    this._source = source;
  }
  _y() {
    const { _series: series, _value: value } = this._source;
    if (!series || !value) return null;
    return series.priceToCoordinate(value.price);
  }
  coordinate() {
    const y = this._y();
    return y == null ? -1000 : y + DAILY_CHANGE_LABEL_OFFSET;
  }
  text() {
    const pct = this._source._value?.pct;
    if (pct == null) return '';
    return `${pct > 0 ? '+' : ''}${pct.toFixed(2)}%`;
  }
  textColor() {
    return colors().chartBg;
  }
  backColor() {
    const pct = this._source._value?.pct;
    return pct >= 0 ? colors().up : colors().down;
  }
  visible() {
    return this._y() != null;
  }
  tickVisible() {
    return false;
  }
}


// The traded volume of the last two years laid out by price: a horizontal
// histogram pinned to the left edge, bars below the last close in the up
// colour and above it in the down colour.
//
// Drawn, not drawable — no handles, not in drawingsRef, replaced wholesale
// when the symbol changes, the same as the automatic Fibonacci.
//
// It marks nothing as support or resistance and carries no such colouring
// of its own: the two tints say "cheaper than today" and "dearer than
// today", which is what the figures underneath actually mean.
//
// Son iki yılın işlem hacminin fiyata göre dizilişi: sol kenara sabitlenmiş
// yatay histogram; son kapanışın altındaki çubuklar yükseliş renginde,
// üstündekiler düşüş renginde.
//
// Çizilen bir şey, çizilebilir değil — tutamağı yok, drawingsRef'te durmuyor,
// sembol değişince toptan yenileniyor; otomatik Fibonacci gibi.
//
// Hiçbir yeri destek ya da direnç diye işaretlemiyor ve kendinden öyle bir
// renklendirme taşımıyor: iki ton "bugünden ucuz" ve "bugünden pahalı"
// diyor, altındaki rakamların gerçekten anlattığı şey bu.
export class CostProfilePrimitive {
  constructor(profile, options = {}) {
    this._profile = profile;
    this._options = { widthFraction: 0.22, label: '', ...options };
    this._paneViews = [new UnderlayPaneView(this)];
    this._series = null;
    this._requestUpdate = null;
  }
  attached({ series, requestUpdate }) {
    this._series = series;
    this._requestUpdate = requestUpdate;
  }
  detached() {
    this._requestUpdate?.();
    this._series = null;
    this._requestUpdate = null;
  }
  requestRedraw() {
    this._requestUpdate?.();
  }
  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }
  paneViews() {
    return this._paneViews;
  }
  _draw(ctx, mediaSize) {
    if (!this._series) return;
    const bins = this._profile?.bins ?? [];
    if (!bins.length) return;

    const heaviest = Math.max(...bins.map((b) => b.share));
    if (!(heaviest > 0)) return;
    const maxWidth = mediaSize.width * this._options.widthFraction;
    const close = this._profile.close;

    ctx.save();
    bins.forEach((bin) => {
      const yTop = this._series.priceToCoordinate(bin.high);
      const yBottom = this._series.priceToCoordinate(bin.low);
      if (yTop === null || yBottom === null) return;

      // One pixel of gap keeps the rows legible; below that the bars merge
      // into a block and the shape is lost.
      // Bir piksellik boşluk satırları okunur tutuyor; altında çubuklar tek
      // bir bloğa dönüşüp biçim kayboluyor.
      const height = Math.max(1, yBottom - yTop - 1);
      const width = (bin.share / heaviest) * maxWidth;
      ctx.fillStyle = bin.high <= close ? colors().upSoft : colors().downSoft;
      ctx.globalAlpha = 0.5;
      ctx.fillRect(0, yTop, width, height);
    });

    if (this._options.label) {
      ctx.globalAlpha = 0.9;
      ctx.fillStyle = colors().chartText;
      ctx.font = '10px ui-monospace, Consolas, monospace';
      ctx.textBaseline = 'top';
      ctx.fillText(this._options.label, 4, 4);
    }
    ctx.restore();
  }
}

Object.assign(TrendLinePrimitive.prototype, twoPointDrag);
Object.assign(FibonacciPrimitive.prototype, twoPointDrag);
Object.assign(RectanglePrimitive.prototype, twoPointDrag);

// A found formation: its boundary lines, the path through its swings, and
// names over the points that have one. Nothing here can be grabbed or saved.
// A zone is where a missing swing would have to land, drawn dashed after the
// last bar.
// Bulunan formasyon: sınır çizgileri, dönüşlerinden geçen yol ve adı olan
// noktaların üstünde adları. Tutulamıyor, saklanmıyor. Bölge, eksik dönüşün
// düşmesi gereken yer; son bardan sonra kesikli çiziliyor.
export class FormationPrimitive {
  constructor(lines, path, labels = [], zone = null) {
    this._zone = zone;
    this._lines = lines;
    this._path = path;
    this._labels = labels;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
  }

  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }

  paneViews() {
    return this._paneViews;
  }

  requestRedraw() {
    this._requestUpdate?.();
  }

  _xy(point) {
    const x = this._chart.timeScale().timeToCoordinate(point.time);
    const y = this._series.priceToCoordinate(point.price);
    return x === null || y === null ? null : { x, y };
  }

  _stroke(ctx, points) {
    const coords = points.map((p) => this._xy(p));
    if (coords.length < 2 || coords.includes(null)) return;
    ctx.beginPath();
    coords.forEach(({ x, y }, i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.stroke();
  }

  _drawZone(ctx) {
    if (!this._zone) return;
    const from = this._xy({ time: this._zone.time, price: this._zone.high });
    const bottom = this._series.priceToCoordinate(this._zone.low);
    if (!from || bottom === null) return;
    const spacing = this._chart.timeScale().options().barSpacing;
    const width = Math.max(28, Math.min(this._zone.bars, 30) * spacing);
    ctx.fillStyle = colors().accentSoft;
    ctx.fillRect(from.x + spacing, from.y, width, bottom - from.y);
    ctx.strokeRect(from.x + spacing, from.y, width, bottom - from.y);
  }

  _draw(ctx) {
    if (!this._chart || !this._series) return;
    ctx.save();
    ctx.strokeStyle = colors().accent;
    ctx.lineWidth = 2;
    this._lines.forEach((line) => this._stroke(ctx, line));
    ctx.lineWidth = 1.5;
    ctx.setLineDash([5, 4]);
    this._stroke(ctx, this._path);
    this._drawZone(ctx);
    ctx.font = "600 12px 'Archivo', sans-serif";
    ctx.textAlign = 'center';
    ctx.fillStyle = colors().accent;
    this._labels.forEach(({ point, text, above }) => {
      const at = this._xy(point);
      if (at) ctx.fillText(text, at.x, at.y + (above ? -8 : 18));
    });
    ctx.restore();
  }
}

// The change between two days' closes: a band over the days, a line from close
// to close and a label with the result. Temporary, so it cannot be grabbed and
// is never saved.
// İki günün kapanışı arasındaki değişim: günlerin üstünde bir bant, kapanıştan
// kapanışa bir çizgi ve sonucu yazan etiket. Geçici; tutulamıyor, saklanmıyor.
const MEASURE_LABEL_HEIGHT = 44;
const MEASURE_LABEL_MARGIN = 8;

export class MeasurePrimitive {
  constructor(start, end, describe) {
    this._start = start;
    this._end = end;
    this._describe = describe;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
    requestUpdate();
  }

  detached() {
    this._requestUpdate?.();
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }

  paneViews() {
    return this._paneViews;
  }

  setEnd(end) {
    this._end = end;
    this._requestUpdate?.();
  }

  _draw(ctx, mediaSize) {
    if (!this._chart || !this._series) return;
    // The earlier day is always the base, whichever was clicked first.
    // Hangisi önce tıklanırsa tıklansın, temel hep erken olan gün.
    const [from, to] = this._start.time <= this._end.time ? [this._start, this._end] : [this._end, this._start];
    const x1 = this._chart.timeScale().timeToCoordinate(from.time);
    const x2 = this._chart.timeScale().timeToCoordinate(to.time);
    const y1 = this._series.priceToCoordinate(from.price);
    const y2 = this._series.priceToCoordinate(to.price);
    if (x1 === null || x2 === null || y1 === null || y2 === null) return;

    const rising = to.price >= from.price;
    const color = rising ? colors().up : colors().down;

    ctx.save();
    ctx.globalAlpha = 0.4;
    ctx.fillStyle = rising ? colors().upSoft : colors().downSoft;
    ctx.fillRect(x1, 0, x2 - x1, mediaSize.height);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    [x1, x2].forEach((x) => {
      ctx.moveTo(x, 0);
      ctx.lineTo(x, mediaSize.height);
    });
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
    ctx.fillStyle = color;
    [[x1, y1], [x2, y2]].forEach(([x, y]) => {
      ctx.beginPath();
      ctx.arc(x, y, 3.5, 0, Math.PI * 2);
      ctx.fill();
    });

    if (from.time !== to.time) this._drawLabel(ctx, mediaSize, (x1 + x2) / 2, Math.min(y1, y2), color, this._describe(from, to));
    ctx.restore();
  }

  _drawLabel(ctx, mediaSize, centerX, topY, color, { result, span }) {
    const resultFont = "600 14px 'JetBrains Mono', monospace";
    const spanFont = "11px 'JetBrains Mono', monospace";
    ctx.font = resultFont;
    const resultWidth = ctx.measureText(result).width;
    ctx.font = spanFont;
    const width = Math.max(resultWidth, ctx.measureText(span).width) + 20;
    const clamp = (value, max) => Math.max(MEASURE_LABEL_MARGIN, Math.min(value, max - MEASURE_LABEL_MARGIN));
    const left = clamp(centerX - width / 2, mediaSize.width - width);
    const top = clamp(topY - MEASURE_LABEL_HEIGHT - 14, mediaSize.height - MEASURE_LABEL_HEIGHT);

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(left, top, width, MEASURE_LABEL_HEIGHT, 4);
    ctx.fill();
    ctx.fillStyle = colors().chartBg;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = resultFont;
    ctx.fillText(result, left + width / 2, top + 15);
    ctx.font = spanFont;
    ctx.fillText(span, left + width / 2, top + 32);
  }
}

// Stands left of the oldest bar once there is no more history to load: a chick
// hatching, with a caption and the date under it.
// Yüklenecek geçmiş kalmayınca en eski barın solunda duruyor: yumurtadan çıkan
// bir civciv, altında yazısı ve tarihi.
const HATCH_GAP = 84;
const HATCH_MARGIN = 60;

export class HistoryStartPrimitive {
  constructor(point, caption, date) {
    this._point = point;
    this._caption = caption;
    this._date = date;
    this._paneViews = [new BasePaneView(this)];
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  attached({ chart, series, requestUpdate }) {
    this._chart = chart;
    this._series = series;
    this._requestUpdate = requestUpdate;
    requestUpdate();
  }

  detached() {
    this._chart = null;
    this._series = null;
    this._requestUpdate = null;
  }

  updateAllViews() {
    this._paneViews.forEach((v) => v.update());
  }

  paneViews() {
    return this._paneViews;
  }

  setCaption(caption) {
    this._caption = caption;
    this._requestUpdate?.();
  }

  _draw(ctx, mediaSize) {
    if (!this._chart || !this._series) return;
    const barX = this._chart.timeScale().timeToCoordinate(this._point.time);
    const barY = this._series.priceToCoordinate(this._point.price);
    if (barX === null || barY === null) return;
    const x = barX - HATCH_GAP;
    const y = Math.min(Math.max(barY, HATCH_MARGIN), mediaSize.height - HATCH_MARGIN);

    ctx.save();
    ctx.translate(x, y);
    this._drawChick(ctx);
    ctx.textAlign = 'center';
    ctx.fillStyle = colors().chartText;
    ctx.font = "600 12px 'Archivo', sans-serif";
    ctx.fillText(this._caption, 0, 38);
    ctx.font = '11px ui-monospace, Consolas, monospace';
    ctx.fillText(this._date, 0, 53);
    ctx.restore();
  }

  _drawChick(ctx) {
    const shape = (fill, trace) => {
      ctx.beginPath();
      trace();
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    };
    const dot = (fill, x, y, r) => shape(fill, () => ctx.arc(x, y, r, 0, Math.PI * 2));

    // Head, tuft, eyes, cheeks, beak.
    // Baş, perçem, gözler, yanaklar, gaga.
    ctx.strokeStyle = '#e0a800';
    ctx.lineWidth = 2;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(0, -21);
    ctx.quadraticCurveTo(-1, -27, -5, -28);
    ctx.moveTo(0, -21);
    ctx.quadraticCurveTo(1, -27, 5, -27);
    ctx.stroke();
    dot('#ffd23f', 0, -7, 15);
    dot('#2b2b2b', -5.5, -10, 2.2);
    dot('#2b2b2b', 5.5, -10, 2.2);
    dot('#ffffff', -4.8, -10.8, 0.8);
    dot('#ffffff', 6.2, -10.8, 0.8);
    dot('#ff9f8a', -10, -5, 2.2);
    dot('#ff9f8a', 10, -5, 2.2);
    shape('#f08a24', () => {
      ctx.moveTo(-3.5, -7);
      ctx.lineTo(3.5, -7);
      ctx.lineTo(0, -2.5);
    });

    // The lower half of the shell, its broken edge in front of the chick.
    // Kabuğun alt yarısı; kırık kenarı civcivin önünde.
    shape('#f6efe0', () => {
      ctx.moveTo(-18, 0);
      [[-12, 5], [-7, -1], [-1, 5], [5, -1], [11, 5], [18, 0]].forEach(([px, py]) => ctx.lineTo(px, py));
      ctx.bezierCurveTo(18, 14, 10, 22, 0, 22);
      ctx.bezierCurveTo(-10, 22, -18, 14, -18, 0);
    });
    ctx.strokeStyle = '#b9a988';
    ctx.lineWidth = 1.2;
    ctx.lineJoin = 'round';
    ctx.stroke();
    dot('#e3d5b8', -7, 13, 1.8);
    dot('#e3d5b8', 6, 11, 1.4);
    dot('#e3d5b8', 2, 17, 1.2);
  }
}
