"""What the portfolio did, and what the same money would have done elsewhere.

Everything is computed in adjusted units. A trade arrives in the share count
of its own day; `actions.factor_since` converts it, so a pre-bonus buy and
today's price can sit in the same column. Cash amounts need no conversion --
lira paid is lira paid.

Two conventions are worth stating because they change the numbers:

* Cost is average cost, not FIFO. A sale takes its cost from the running
  average of what is held, which is how Turkish brokers show maliyet.
* Dividends are counted as cash received, never reinvested. The benchmark is
  treated the same way, so the two sides stay comparable.
* Every percentage divides by cash paid in -- all buys plus their fees -- not
  by the cost of what is still held. Those two part ways at the first sale,
  and the benchmark's percentage divides by the same number.

The benchmark answers one question: the same lira, on the same days, into
that symbol instead. Not "what did the index do since January" -- with
staged buying that comparison flatters or punishes the portfolio for nothing
but the timing of its deposits.

Portfoy ne yapti, ayni para baska yerde ne yapardi.

Her sey duzeltilmis birimde hesaplaniyor. Islem, kendi gununun hisse
adedinde geliyor; `actions.factor_since` onu ceviriyor, boylece bedelsiz
oncesi bir alim ile bugunun fiyati ayni sutunda durabiliyor. Nakit tutarlar
cevrim istemiyor -- odenen lira odenen liradir.

Iki kabul, rakamlari degistirdigi icin acikca yaziliyor:

* Maliyet, FIFO degil ortalama maliyet. Satis, elde olanin yuruyen
  ortalamasindan maliyet aliyor; Turkiye'deki araci kurumlarin "maliyet"
  gosterme bicimi bu.
* Temettu, alinan nakit olarak sayiliyor, asla yeniden yatirilmiyor. Olcut
  de ayni muameleyi goruyor, boylece iki taraf kiyaslanabilir kaliyor.
* Her yuzde odenen nakde bolunuyor -- butun alimlar arti masraflari -- elde
  kalanin maliyetine degil. Ikisi ilk satista ayrisiyor; olcutun yuzdesi de
  ayni sayiya bolunuyor.

Olcut tek bir soruyu cevapliyor: ayni lira, ayni gunlerde, o hisseye
girseydi. "Endeks ocaktan beri ne yapti" degil -- kademeli alimda o kiyas,
portfoyu yalnizca para yatirma zamanlamasi yuzunden haksizca yukseltir ya da
cezalandirir.
"""

from datetime import date as date_cls

import pandas as pd

import price_cache
from indices import is_index

from . import actions as actions_mod
from . import store


# How far before the first trade the benchmark's prices are fetched, so a
# trade dated on a closed day still has an earlier bar to be priced at. Wide
# enough for a long public holiday on top of a weekend.
# Olcut fiyatlarinin ilk islemden ne kadar oncesinden cekildigi; kapali bir
# gune tarihli islem de fiyatlanacak onceki bir bar bulsun. Hafta sonunun
# ustune binen uzun bir resmi tatile yetecek kadar genis.
BENCHMARK_LOOKBACK_DAYS = 30


def _today() -> str:
    return date_cls.today().strftime("%Y-%m-%d")


def _closes(symbol: str, start: str, end: str) -> tuple[pd.Series, bool]:
    """Daily closes plus whether the last candles are being refreshed.

    A portfolio screen says what a holding is worth *now*, so it goes through
    the same refresh path the price endpoint uses rather than reading the
    cache as it stands. The refresh runs in the background, so the first call
    after a quiet spell still answers from disk and flags itself; the flag is
    what lets the screen say so instead of quietly showing last month.

    Gunluk kapanislar ve son mumlarin tazelenmekte olup olmadigi.

    Portfoy ekrani bir pozisyonun *su anki* degerini soyluyor; bu yuzden
    onbellegi oldugu gibi okumak yerine fiyat uc noktasinin kullandigi
    tazeleme yolundan geciyor. Tazeleme arka planda kostugu icin, uzun bir
    sessizlikten sonraki ilk cagri yine diskten cevapliyor ve kendini
    isaretliyor; o isaret sayesinde ekran durumu soyleyebiliyor, sessizce
    gecen ayi gostermek yerine.
    """
    price_cache.ensure_cached(symbol)
    stale = price_cache.maybe_refresh_recent(symbol, end)
    df = price_cache.query_range(symbol, start, end)
    if df is None or df.empty:
        return pd.Series(dtype=float), stale
    closes = df["Close"].astype(float)
    closes.index = pd.to_datetime(closes.index).normalize()
    return closes[~closes.index.duplicated(keep="last")].sort_index(), stale


def _adjusted_trades(rows: list[dict], bonus: list[tuple[str, float]]) -> list[dict]:
    out = []
    for row in rows:
        factor = actions_mod.factor_since(row["date"], bonus)
        out.append(
            {
                **row,
                "factor": factor,
                "shares_adj": row["quantity"] * factor,
                "price_adj": row["price"] / factor,
            }
        )
    return out


def _dividend_cash(symbol, trades_adj, rows, bonus, until) -> list[dict]:
    """Dividends actually received, per payment.

    Entitlement goes by the shares held *before* the ex-date: a buy on the
    ex-date itself buys the price that already dropped, so it collects
    nothing. A dividend dated ahead of today is declared, not paid, and is
    left out.

    Gercekten alinmis temettuler, odeme basina.

    Hak, ex-tarihinden *once* elde olan adede gore: ex-tarihinde yapilan
    alim, zaten dusmus fiyati aliyor, dolayisiyla bir sey toplamiyor. Bugunun
    ilerisine tarihli temettu ilan edilmis, odenmis degil; disarida kaliyor.
    """
    paid = []
    for row in rows:
        if row["kind"] != "dividend" or row["date"] > until:
            continue
        held = sum(
            t["shares_adj"] if t["side"] == "buy" else -t["shares_adj"]
            for t in trades_adj
            if t["date"] < row["date"]
        )
        if held <= 0:
            continue
        per_share = row["value"] / actions_mod.factor_since(row["date"], bonus)
        paid.append(
            {
                "date": row["date"],
                "symbol": symbol,
                "per_share": per_share,
                "shares": held,
                "amount": per_share * held,
                "source": row.get("source", "feed"),
            }
        )
    return paid


def _position(trades_adj: list[dict]) -> dict:
    """Walk the trades once, carrying average cost."""
    shares = 0.0
    cost = 0.0
    realized = 0.0
    fees = 0.0
    paid_in = 0.0
    taken_out = 0.0
    for t in trades_adj:
        fees += t["fee"]
        if t["side"] == "buy":
            shares += t["shares_adj"]
            cost += t["shares_adj"] * t["price_adj"] + t["fee"]
            paid_in += t["shares_adj"] * t["price_adj"] + t["fee"]
        else:
            if shares <= 1e-9:
                # A sale with nothing held is the user's data to fix, not
                # ours to guess at; _oversold reports it instead.
                # Elde bir sey yokken satis, bizim tahmin edecegimiz degil
                # kullanicinin duzeltecegi veri; _oversold bunu bildiriyor.
                continue
            sold = min(t["shares_adj"], shares)
            unit_cost = cost / shares
            realized += sold * (t["price_adj"] - unit_cost) - t["fee"]
            taken_out += sold * t["price_adj"] - t["fee"]
            cost -= sold * unit_cost
            shares -= sold
    return {
        "shares": shares,
        "cost": cost,
        "realized": realized,
        "fees": fees,
        "paid_in": paid_in,
        "taken_out": taken_out,
    }


def _oversold(trades_adj: list[dict]) -> bool:
    shares = 0.0
    for t in trades_adj:
        shares += t["shares_adj"] if t["side"] == "buy" else -t["shares_adj"]
        if shares < -1e-9:
            return True
    return False


def _share_series(trades_adj: list[dict], index) -> pd.Series:
    held = pd.Series(0.0, index=index)
    for t in trades_adj:
        day = pd.Timestamp(t["date"]).normalize()
        signed = t["shares_adj"] if t["side"] == "buy" else -t["shares_adj"]
        held.loc[held.index >= day] += signed
    return held


def _value_series(closes, shares, dividends, all_trades) -> list[dict]:
    if not closes:
        return []
    index = None
    for s in closes.values():
        index = s.index if index is None else index.union(s.index)
    index = index.sort_values()

    value = pd.Series(0.0, index=index)
    for symbol, series in closes.items():
        price = series.reindex(index).ffill()
        held = shares[symbol].reindex(index).ffill().fillna(0.0)
        value = value.add((price * held).fillna(0.0), fill_value=0.0)

    invested = pd.Series(0.0, index=index)
    # Buys only, never reduced by a sale: the running form of the base every
    # percentage on this screen divides by, so the chart's last point and the
    # return tile are the same figure.
    # Yalnizca alimlar, satisla azalmiyor: bu ekrandaki her yuzdenin boldugu
    # tabanin yuruyen hali; boylece grafigin son noktasi ile getiri kutucugu
    # ayni rakam.
    paid_in = pd.Series(0.0, index=index)
    for t in all_trades:
        day = pd.Timestamp(t["date"]).normalize()
        cash = t["quantity"] * t["price"]
        signed = cash + t["fee"] if t["side"] == "buy" else -(cash - t["fee"])
        invested.loc[invested.index >= day] += signed
        if t["side"] == "buy":
            paid_in.loc[paid_in.index >= day] += signed

    div_cum = pd.Series(0.0, index=index)
    for d in dividends:
        day = pd.Timestamp(d["date"]).normalize()
        div_cum.loc[div_cum.index >= day] += d["amount"]

    return [
        {
            "date": day.strftime("%Y-%m-%d"),
            "value": round(float(value.loc[day]), 2),
            "invested": round(float(invested.loc[day]), 2),
            "paid_in": round(float(paid_in.loc[day]), 2),
            "dividends": round(float(div_cum.loc[day]), 2),
            "total": round(float(value.loc[day] + div_cum.loc[day]), 2),
        }
        for day in index
    ]


def _benchmark(symbol, all_trades, series, start, today, notes, paid_in) -> dict | None:
    """
    The same cash flows, on the same days, into one symbol.

    `paid_in` is the portfolio's own base, handed in rather than derived here,
    because the whole point of the figure is that both percentages divide by
    the same number.

    `paid_in` portfoyun kendi tabani; burada turetilmek yerine disaridan
    geliyor, cunku bu rakamin butun anlami iki yuzdenin ayni sayiya
    bolunmesi.
    """
    symbol = symbol.upper()
    # Fetched from before the first trade, not from it. A trade dated on a day
    # the exchange was shut -- a weekend, a holiday, or just a date written
    # down loosely -- has no bar of its own, and without earlier bars to fall
    # back on there was no price to convert its cash into. Every trade was
    # then skipped and the benchmark came out at zero, reading as -100%.
    # Ilk islemden degil, oncesinden cekiliyor. Borsanin kapali oldugu bir
    # gune tarihli islem -- hafta sonu, tatil, ya da ustunkoru yazilmis bir
    # tarih -- kendi barina sahip degil; geriye donecek bar olmadiginda
    # nakdini cevirecek fiyat da yoktu. O zaman her islem atlaniyor ve olcut
    # sifir cikiyordu, yani -%100.
    fetch_start = (pd.Timestamp(start) - pd.Timedelta(days=BENCHMARK_LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    closes, stale = _closes(symbol, fetch_start, today)
    if closes.empty:
        notes.append({"code": "no_benchmark_prices", "symbol": symbol})
        return None
    if stale:
        notes.append({"code": "prices_refreshing", "symbol": symbol})

    action_rows = actions_mod.actions(symbol)
    bonus = actions_mod.bonus_events(symbol, action_rows)

    shares = 0.0
    bench_trades: list[dict] = []
    short_history = False
    for t in sorted(all_trades, key=lambda r: (r["date"], r["id"])):
        day = pd.Timestamp(t["date"]).normalize()
        window = closes[closes.index <= day]
        if window.empty:
            # The benchmark's history starts after this trade -- a symbol
            # listed later, say. The money goes in at its first price rather
            # than vanishing, and the reader is told the comparison does not
            # cover the whole period.
            # Olcutun gecmisi bu islemden sonra basliyor -- sonradan islem
            # gormeye baslamis bir sembol gibi. Para yok olmak yerine ilk
            # fiyatindan giriyor ve okuyana kiyasin tum donemi kapsamadigi
            # soyleniyor.
            short_history = True
            price = float(closes.iloc[0])
        else:
            price = float(window.iloc[-1])
        cash = t["quantity"] * t["price"]
        cash = cash + t["fee"] if t["side"] == "buy" else -(cash - t["fee"])
        qty = cash / price
        # A sale bigger than the benchmark stake would short it; the stake is
        # emptied instead, which is what "take the money out" means here.
        # Olcut pozisyonundan buyuk bir satis onu aciga satardi; yerine
        # pozisyon bosaltiliyor, burada "parayi cek" bu demek.
        if qty < 0:
            qty = max(qty, -shares)
        shares += qty
        bench_trades.append(
            {
                "date": t["date"],
                "side": "buy" if qty >= 0 else "sell",
                "shares_adj": abs(qty),
                "fee": 0.0,
            }
        )

    if short_history:
        notes.append({"code": "benchmark_history_short", "symbol": symbol,
                      "date": closes.index[0].strftime("%Y-%m-%d")})

    bench_divs = _dividend_cash(symbol, bench_trades, action_rows, bonus, today)
    div_total = sum(d["amount"] for d in bench_divs)
    if div_total == 0 and is_index(symbol):
        # An index carries no dividend of its own: XU100 is a price index, so
        # the portfolio's side of the comparison includes payouts and the
        # benchmark's does not. Saying so is the only honest fix available
        # here -- the return index is a different series we do not hold.
        # Bir endeksin kendi temettusu yok: XU100 fiyat endeksi, yani kiyasin
        # portfoy tarafi odemeleri iceriyor, olcut tarafi icermiyor. Burada
        # yapilabilecek tek durust duzeltme bunu soylemek -- getiri endeksi
        # elimizde olmayan baska bir seri.
        notes.append({"code": "benchmark_without_dividends", "symbol": symbol})
    price_now = float(closes.iloc[-1])
    value = shares * price_now
    invested = series[-1]["invested"] if series else 0.0
    total = value + div_total

    # The same days as the portfolio's own series, so the two lines can be
    # drawn against one axis without the reader aligning dates by eye.
    # Portfoyun kendi serisiyle ayni gunler, boylece iki cizgi tek eksende
    # cizilebiliyor ve okuyan tarihleri gozuyle hizalamak zorunda kalmiyor.
    bench_series: list[dict] = []
    if series:
        index = pd.DatetimeIndex([pd.Timestamp(r["date"]) for r in series])
        # Filled from the closes themselves, so a first day without a bar takes
        # the session before it. A day still empty is one before the symbol
        # was listed: it has no value, and zero would draw a crash.
        # Dogrudan kapanislardan dolduruluyor; bari olmayan ilk gun bir onceki
        # seansi aliyor. Hala bos kalan gun, sembolun islem gormeye baslamasindan
        # oncesi: degeri yok, sifir yazmak cokus cizerdi.
        price_line = closes.reindex(index, method="ffill")
        held = _share_series(bench_trades, index)
        div_cum = pd.Series(0.0, index=index)
        for d in bench_divs:
            day = pd.Timestamp(d["date"]).normalize()
            div_cum.loc[div_cum.index >= day] += d["amount"]
        for day in index:
            if pd.isna(price_line.loc[day]):
                bench_series.append(
                    {"date": day.strftime("%Y-%m-%d"), "value": None, "dividends": 0.0, "total": None}
                )
                continue
            day_value = float(price_line.loc[day] * held.loc[day])
            day_divs = float(div_cum.loc[day])
            bench_series.append(
                {
                    "date": day.strftime("%Y-%m-%d"),
                    "value": round(day_value, 2),
                    "dividends": round(day_divs, 2),
                    "total": round(day_value + day_divs, 2),
                }
            )

    return {
        "symbol": symbol,
        "shares": shares,
        "price": price_now,
        "value": value,
        "dividends": div_total,
        "total": total,
        "total_return": total - invested,
        "total_return_pct": ((total - invested) / paid_in * 100) if paid_in else None,
        "series": bench_series,
    }


def _empty_totals() -> dict:
    out = {
        k: 0.0
        for k in ("cost", "paid_in", "value", "unrealized", "realized", "dividends", "fees", "total_return")
    }
    out["total_return_pct"] = None
    return out


def _totals(rows: list[dict]) -> dict:
    out = _empty_totals()
    for key in ("cost", "paid_in", "value", "unrealized", "realized", "dividends", "fees", "total_return"):
        out[key] = sum((r[key] or 0.0) for r in rows)
    out["total_return_pct"] = (out["total_return"] / out["paid_in"] * 100) if out["paid_in"] else None
    return out


def _position_row(symbol: str, rows: list[dict], pos: dict, divs: list[dict], price: float | None) -> dict:
    """One symbol's position as the screens state it.

    The portfolio table and the chart's position strip both come through here,
    so the return and the base it divides by are defined once. Pulled out of
    the overview's loop when the strip was added, unchanged.

    Tek sembolun pozisyonu, ekranlarin soyledigi bicimde.

    Portfoy tablosu da grafigin pozisyon seridi de buradan geciyor; boylece
    getiri ve boldugu taban bir kez tanimli. Serit eklenirken ozetin
    dongusunden cikarildi, degistirilmeden.
    """
    value = pos["shares"] * price if price is not None else None
    dividend_total = sum(d["amount"] for d in divs)
    unrealized = (value - pos["cost"]) if value is not None else None
    total = None if unrealized is None else unrealized + pos["realized"] + dividend_total
    # Every percentage on this screen divides by what was paid in, never
    # by the cost of what is still held: the benchmark can only be
    # compared against a base it shares, and a sold-out position has a
    # cost of zero while the money it was bought with was still spent.
    # Bu ekrandaki her yuzde odenen paraya bolunuyor, elde kalanin
    # maliyetine degil: olcut ancak paylastigi bir tabana karsi
    # kiyaslanabilir, ve tamamen satilmis bir pozisyonun maliyeti sifirken
    # onu alirken harcanan para yine de harcanmistir.
    basis = pos["paid_in"] if pos["paid_in"] > 1e-9 else 0.0
    return {
        "symbol": symbol,
        "shares": pos["shares"],
        "cost": pos["cost"],
        "paid_in": pos["paid_in"],
        "avg_cost": (pos["cost"] / pos["shares"]) if pos["shares"] > 1e-9 else None,
        "price": price,
        "value": value,
        "unrealized": unrealized,
        "realized": pos["realized"],
        "dividends": dividend_total,
        "fees": pos["fees"],
        "total_return": total,
        "total_return_pct": (total / basis * 100) if total is not None and basis else None,
        "trade_count": len(rows),
    }


def marks(symbol: str) -> dict:
    """One symbol's own trades in adjusted units, for the chart's markers.

    The chart draws the adjusted series, so a trade made before a bonus issue
    has to go through the same factor as the candles before its marker can sit
    on the price it was actually filled at. The raw trade list is what the
    user typed; this is where that typing lands on the chart.

    Tek sembolun kendi islemleri, duzeltilmis birimde, grafigin isaretleri
    icin.

    Grafik duzeltilmis seriyi ciziyor; bu yuzden bedelsizden once yapilan bir
    islem, isareti gercekten gerceklestigi fiyatin uzerine oturabilmek icin
    mumlarla ayni carpandan gecmek zorunda. Ham islem listesi kullanicinin
    yazdigi sey; burasi o yazinin grafikte dustugu yer.
    """
    rows = store.trades(symbol)
    if not rows:
        return {"trades": [], "position": None}
    today = _today()
    action_rows = actions_mod.actions(symbol)
    bonus = actions_mod.bonus_events(symbol, action_rows)
    trades_adj = _adjusted_trades(rows, bonus)
    # The same last close the overview uses, out of the same cache the chart
    # just filled, so the strip and the portfolio table cannot disagree about
    # what today is worth.
    # Ozetin kullandigi ayni son kapanis, grafigin az once doldurdugu ayni
    # onbellekten; boylece serit ile portfoy tablosu bugunun ne ettigi
    # konusunda ayrisamiyor.
    closes, _ = _closes(symbol, min(t["date"] for t in rows), today)
    price = float(closes.iloc[-1]) if not closes.empty else None
    divs = _dividend_cash(symbol, trades_adj, action_rows, bonus, today)
    return {
        "trades": [
            {
                "id": t["id"],
                "date": t["date"],
                "side": t["side"],
                "shares": t["shares_adj"],
                "price": t["price_adj"],
                "fee": t["fee"] or 0.0,
                "note": t["note"],
            }
            for t in trades_adj
        ],
        "position": _position_row(symbol, rows, _position(trades_adj), divs, price),
    }


def overview(benchmark: str | None = None, compare: list[str] | None = None) -> dict:
    """The whole portfolio screen in one answer.

    `compare` holds extra symbols for the chart, each put through the same
    "same money, same days" calculation as the benchmark.

    Portfoy ekraninin tamami tek cevapta. `compare` grafik icin ek semboller;
    her biri olcutle ayni "ayni para, ayni gunler" hesabindan geciyor.
    """
    all_trades = store.trades()
    if not all_trades:
        return {
            "positions": [],
            "totals": _empty_totals(),
            "series": [],
            "benchmark": None,
            "compare": [],
            "dividends": [],
            "notes": [],
        }

    today = _today()
    start = min(t["date"] for t in all_trades)
    notes: list[dict] = []
    by_symbol: dict[str, list[dict]] = {}
    for t in all_trades:
        by_symbol.setdefault(t["symbol"], []).append(t)

    rows_out = []
    dividends_all: list[dict] = []
    close_frames: dict[str, pd.Series] = {}
    share_frames: dict[str, pd.Series] = {}

    for symbol, rows in by_symbol.items():
        action_rows = actions_mod.actions(symbol)
        bonus = actions_mod.bonus_events(symbol, action_rows)
        trades_adj = _adjusted_trades(rows, bonus)
        pos = _position(trades_adj)
        divs = _dividend_cash(symbol, trades_adj, action_rows, bonus, today)
        dividends_all.extend(divs)

        closes, stale = _closes(symbol, start, today)
        price = float(closes.iloc[-1]) if not closes.empty else None

        if stale:
            notes.append({"code": "prices_refreshing", "symbol": symbol})
        # A weekday with no bar of its own: a public holiday, or a gap in the
        # cache. Either way the trade is kept and the user is told, because
        # the record of what they actually did is worth more than our
        # tidiness about it.
        # Kendi barina sahip olmayan bir hafta ici gunu: resmi tatil, ya da
        # onbellekteki bir bosluk. Iki durumda da islem korunuyor ve
        # kullaniciya soyleniyor; cunku gercekten ne yaptiginin kaydi, bizim
        # onunla ilgili derli topluluğumuzdan degerli.
        # A weekend-dated trade can no longer be entered, but one stored before
        # that rule existed still has to account for itself rather than sit
        # there quietly.
        # Hafta sonu tarihli bir islem artik girilemiyor; ama bu kural
        # yokken kaydedilmis olan, orada sessizce durmak yerine kendini izah
        # etmek zorunda.
        if not closes.empty:
            have = {d.strftime("%Y-%m-%d") for d in closes.index}
            for row in rows:
                if row["date"] in have:
                    continue
                weekend = pd.Timestamp(row["date"]).weekday() >= 5
                notes.append(
                    {
                        "code": "trade_on_weekend" if weekend else "trade_on_closed_day",
                        "symbol": symbol,
                        "date": row["date"],
                    }
                )
        if _oversold(trades_adj):
            notes.append({"code": "oversold", "symbol": symbol})
        for r in action_rows:
            if r["kind"] == "rights" and r["date"] >= start:
                notes.append({"code": "rights_issue", "symbol": symbol, "date": r["date"], "value": r["value"]})
        if closes.empty:
            notes.append({"code": "no_prices", "symbol": symbol})

        rows_out.append(_position_row(symbol, rows, pos, divs, price))

        if not closes.empty:
            close_frames[symbol] = closes
            share_frames[symbol] = _share_series(trades_adj, closes.index)

    series = _value_series(close_frames, share_frames, dividends_all, all_trades)
    totals = _totals(rows_out)
    bench = (
        _benchmark(benchmark, all_trades, series, start, today, notes, totals["paid_in"])
        if benchmark
        else None
    )
    compared = [
        _benchmark(symbol, all_trades, series, start, today, notes, totals["paid_in"])
        for symbol in compare or []
        if symbol != (benchmark or "").upper()
    ]

    rows_out.sort(key=lambda r: (r["value"] is None, -(r["value"] or 0)))
    return {
        "positions": rows_out,
        "totals": totals,
        "series": series,
        "benchmark": bench,
        "compare": [c for c in compared if c is not None],
        "dividends": sorted(dividends_all, key=lambda d: d["date"]),
        "notes": notes,
    }
