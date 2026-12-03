"""
The shape a symbol may have, in one place.

Every endpoint that takes a symbol from the URL passes it through here. The
check is not what stops SQL injection -- the queries are parameterised and the
outbound requests send the symbol as an encoded query parameter, so nothing
escapes today. It is a boundary for tomorrow: the day a symbol reaches a file
name, a URL path or a prompt, the code that puts it there will not be the code
that remembers to validate it.

Letters, digits and the dot, up to twenty characters. Measured against every
symbol the app actually uses -- 563 in tickers.txt, the price cache, the
statement store, the portfolio and the index codes (XU100, XBANK, XUTEK): 573
distinct symbols, none rejected.

Bir sembolün alabileceği biçim, tek yerde.

URL'den sembol alan her uç nokta buradan geçiyor. Bu kontrol SQL enjeksiyonunu
durduran şey değil -- sorgular parametreli ve dışarı giden isteklerde sembol
kodlanmış sorgu parametresi olarak gidiyor, yani bugün hiçbir yerden kaçmıyor.
Bu, yarın için konmuş bir sınır: sembolün bir dosya adına, bir URL yoluna ya da
bir prompt'a ulaştığı gün, onu oraya koyan kod doğrulamayı hatırlayan kod
olmayacak.

Harf, rakam ve nokta, en fazla yirmi karakter. Uygulamanın gerçekten
kullandığı her sembole karşı ölçüldü -- tickers.txt'teki 563, fiyat önbelleği,
mali tablo deposu, portföy ve endeks kodları (XU100, XBANK, XUTEK): 573 farklı
sembol, hiçbiri reddedilmedi.
"""

import re

from fastapi import HTTPException

SYMBOL_RE = re.compile(r"^[A-Za-z0-9.]{1,20}$")


def check_symbol(symbol: str) -> str:
    """The symbol upper-cased, or 400 if it is not shaped like one."""
    if not symbol or not SYMBOL_RE.match(symbol):
        raise HTTPException(status_code=400, detail={"code": "bad_symbol", "value": symbol[:40]})
    return symbol.upper()
