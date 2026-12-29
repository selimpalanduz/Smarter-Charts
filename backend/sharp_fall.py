"""
Marks a stock that recently fell sharply on its own.

The one rule in strategy_test.py that held up: after a day down more than 9%
while XU100 was not down 3%, a stock trailed the others over the next 20
trading days 64-71% of the time, against 55-60% for any stock. It held in all
three periods for the 250 most traded stocks, faded after 20 days, and was not
reliable below that turnover, so the mark stops at both limits. It says a cheap
looking price tended to be early, not that the stock will fall.

Yakınlarda tek başına sert düşmüş hisseyi işaretler.

strategy_test.py'de ayakta kalan tek kural: XU100 %3 düşmemişken bir günde
%9'dan çok düşen hisse, sonraki 20 işlem gününde %64-71 olasılıkla
diğerlerinin gerisinde kaldı; herhangi bir hissede bu oran %55-60. En çok işlem
gören 250 hissede üç dönemde de tuttu, 20 günden sonra söndü, daha az işlem
görenlerde güvenilir değildi; işaret bu iki sınırda duruyor. Hissenin
düşeceğini değil, ucuz görünen fiyatın genelde erken olduğunu söylüyor.
"""

import threading
import time
from datetime import datetime, timedelta

import pandas as pd

import indices
import price_cache

INDEX_SYMBOL = "XU100"
FALL_PCT = -9.0
# Beyond the exchange's daily limit; a data error, as in the test.
# Borsanın günlük sınırının ötesi; testteki gibi veri hatası sayılıyor.
ERROR_PCT = -25.0
INDEX_FALL_PCT = -3.0
WATCH_DAYS = 20
TURNOVER_DAYS = 60
# Median daily turnover of the 250th most traded stock on 28.12.2026 was 26.6
# million lira. / 28.12.2026'da en çok işlem gören 250. hissenin medyan cirosu.
MIN_TURNOVER = 25e6
HISTORY_DAYS = 150
INDEX_TTL = 300

_index: tuple[float, pd.Series] | None = None
_index_lock = threading.Lock()


def _index_change() -> pd.Series:
    """XU100's daily change in percent, by date. / XU100'ün güne göre yüzde değişimi."""
    global _index
    with _index_lock:
        if _index is None or time.time() - _index[0] > INDEX_TTL:
            _index = (time.time(), _daily_change(_cached(INDEX_SYMBOL)))
        return _index[1]


def _cached(symbol: str) -> pd.DataFrame:
    today = datetime.now()
    end = today.strftime("%Y-%m-%d")
    price_cache.ensure_cached(symbol)
    price_cache.maybe_refresh_recent(symbol, end)
    return price_cache.query_range(symbol, (today - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d"), end)


def _daily_change(df: pd.DataFrame) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float)
    change = df["Close"].pct_change(fill_method=None) * 100
    change.index = change.index.normalize()
    return change


def find(df: pd.DataFrame) -> dict | None:
    """
    The latest such fall within WATCH_DAYS bars, or None. `df` needs Close and
    Volume and a timezone-free date index.

    WATCH_DAYS bar içindeki en son düşüş, yoksa None. `df` Close ve Volume
    kolonları ile saat dilimsiz tarih indeksi istiyor.
    """
    if len(df) < 2:
        return None
    recent = _daily_change(df.iloc[-(WATCH_DAYS + 1):]).iloc[1:]
    falls = recent[(recent < FALL_PCT) & (recent > ERROR_PCT)]
    if falls.empty:
        return None
    if (df["Close"] * df["Volume"]).iloc[-TURNOVER_DAYS:].median() < MIN_TURNOVER:
        return None

    index = _index_change()
    alone = [day for day in falls.index if day in index.index and index[day] > INDEX_FALL_PCT]
    if not alone:
        return None
    day = alone[-1]
    return {
        "date": day.strftime("%Y-%m-%d"),
        "pct": round(float(falls[day]), 1),
        "daysAgo": int((recent.index > day).sum()),
    }


def for_symbol(symbol: str) -> dict:
    if indices.is_index(symbol):
        return {"fall": None}
    return {"fall": find(_cached(symbol))}
