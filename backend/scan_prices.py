"""
Daily bars for the scans, kept between runs.

A scan reads every stock, and downloading them is nearly all of its time. Each
stock's bars are stored here as one file and reused until they can have changed.

Separate from price_cache on purpose: there, a symbol's presence means its full
history was fetched, and these are only the last two years. A stock is always
downloaded whole rather than extended by a day, since a bonus issue rewrites the
earlier prices.

Taramaların günlük barları, taramalar arasında saklanıyor.

Tarama her hisseyi okuyor ve süresinin neredeyse tamamı indirme. Her hissenin
barları burada tek dosya olarak duruyor ve değişmiş olabilecekleri ana kadar
yeniden kullanılıyor.

price_cache'ten bilerek ayrı: orada bir sembolün varlığı bütün geçmişinin
çekildiği anlamına geliyor, buradakiler yalnız son iki yıl. Hisse bir gün
eklenerek değil her zaman baştan indiriliyor, çünkü bedelsiz sermaye artırımı
önceki fiyatları değiştiriyor.
"""

import os
from datetime import datetime, time, timedelta
from pathlib import Path

import borsapy as bp
import numpy as np
import pandas as pd

STORE = Path(__file__).parent / "data" / "scan_prices"
HISTORY_DAYS = 730

SESSION_OPEN = time(9, 55)
# By this time the day's bar is final.
# Bu saatte günün barı kesinleşmiş oluyor.
SESSION_DONE = time(18, 30)
# While the session runs the last bar keeps moving.
# Seans sürerken son bar değişmeye devam ediyor.
INTRADAY_TTL = timedelta(minutes=30)

COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


def is_fresh(fetched: datetime, now: datetime) -> bool:
    """
    Whether bars fetched then still hold now. Public holidays are treated as
    sessions, which only costs a needless download.

    O zaman çekilen barlar şimdi hâlâ geçerli mi. Resmi tatiller seans
    sayılıyor; bedeli yalnızca gereksiz bir indirme.
    """
    finished = datetime.combine(now.date(), SESSION_DONE)
    while finished > now or finished.weekday() >= 5:
        finished -= timedelta(days=1)
    if fetched < finished:
        return False
    in_session = now.weekday() < 5 and SESSION_OPEN <= now.time() < SESSION_DONE
    return not in_session or now - fetched < INTRADAY_TTL


# Plain arrays rather than a pickled frame, which another pandas version may
# not be able to read.
# Pickle yerine düz diziler; pickle'ı başka bir pandas sürümü okuyamayabiliyor.
def _read(path: Path) -> pd.DataFrame:
    with np.load(path) as saved:
        index = pd.DatetimeIndex(saved["dates"], name="Date")
        return pd.DataFrame(saved["values"], index=index, columns=COLUMNS)


def _write(path: Path, df: pd.DataFrame) -> None:
    with open(path, "wb") as f:
        np.savez(f, dates=df.index.to_numpy("datetime64[ns]"), values=df.to_numpy(float))


def get(symbol: str) -> pd.DataFrame | None:
    """
    Two years of bars, None when the provider has none. A failed download
    raises, so a scan can count it instead of dropping the stock silently.

    İki yıllık bar, sağlayıcıda yoksa None. Başarısız indirme hata fırlatıyor;
    tarama böylece hisseyi sessizce düşürmek yerine sayabiliyor.
    """
    path = STORE / f"{symbol}.npz"
    now = datetime.now()
    if path.exists() and is_fresh(datetime.fromtimestamp(path.stat().st_mtime), now):
        return _read(path)

    start = (now - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%d")
    df = bp.Ticker(symbol).history(start=start)
    if df is None or df.empty:
        return None
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df[COLUMNS]

    STORE.mkdir(exist_ok=True)
    # Written aside and moved into place, so a reader never sees half a file.
    # The time is that of the request, not of the write.
    # Yana yazılıp yerine taşınıyor; okuyan yarım dosya görmüyor. Zaman damgası
    # yazmanın değil isteğin zamanı.
    part = path.with_suffix(f".{os.getpid()}.{id(df)}.part")
    _write(part, df)
    os.utime(part, (now.timestamp(), now.timestamp()))
    os.replace(part, path)
    return df
