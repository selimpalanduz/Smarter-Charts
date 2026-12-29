import os

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from data_provider import get_price_history, pb_band, pe_band
from volume_scanner import get_scan
from sr_zones import get_last_swing, get_sr_zones
from cost_profile import cost_profile
from earnings import get_earnings
from pattern_search import find_similar
from formations import find_formations
from formation_scores import get_scores
from formation_watch import get_watch
from moves import get_moves
from kap import get_text
from anchors import get_anchors
from symbols import get_symbols
from symbol_check import check_symbol
from relative_strength import relative_strength, sector_map
from reaction import reaction_profile
from fundamentals.router import router as fundamentals_router
from fundamentals import warmer as fundamentals_warmer
from portfolio.router import router as portfolio_router
from notes.router import router as notes_router
import anchor_scanner
import cache_warmer
import drawdown
import formation_scan
import opportunity
import sharp_fall
import squeeze

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Price-Stale", "X-History-Pending"],
)

# Off unless WARM_CACHE is set; see cache_warmer.
# WARM_CACHE verilmedikçe kapalı; bkz. cache_warmer.
cache_warmer.start()

# Off unless WARM_FUNDAMENTALS is set; once on it refills weekly. See fundamentals.warmer.
# WARM_FUNDAMENTALS verilmedikçe kapalı; açıkken haftalık yeniliyor. Bkz. fundamentals.warmer.
fundamentals_warmer.start()

app.include_router(fundamentals_router, prefix="/api/fundamentals", tags=["fundamentals"])
app.include_router(portfolio_router, prefix="/api/portfolio", tags=["portfolio"])
app.include_router(notes_router, prefix="/api/notes", tags=["notes"])


@app.get("/api/price/{symbol}")
def get_price(symbol: str, start: str, end: str, response: Response):
    symbol = check_symbol(symbol)
    try:
        rows, stale, history_pending = get_price_history(symbol, start, end)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
    response.headers["X-Price-Stale"] = "1" if stale else "0"
    response.headers["X-History-Pending"] = "1" if history_pending else "0"
    return rows


@app.get("/api/symbols")
def list_symbols():
    try:
        return get_symbols()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/volume")
def get_volume_scan(refresh: bool = False):
    try:
        return get_scan(force_refresh=refresh)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/anchors")
def get_anchor_scan(start: bool = False):
    try:
        return anchor_scanner.get_scan(start=start)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/squeeze")
def get_squeeze_scan(start: bool = False, mode: str = "percentile", percentile: float = 0.25):
    try:
        return squeeze.get_scan(start=start, mode=mode, percentile=percentile)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/formations")
def get_formation_scan(start: bool = False):
    try:
        return formation_scan.get_scan(start=start)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/drawdown")
def get_drawdown_scan(start: bool = False):
    """
    Every stock below its high, over all four windows, with its multiples; the
    panel filters these rows itself.

    Zirvesinin altındaki her hisse, dört pencere birden, çarpanlarıyla; panel
    bu satırları kendi filtreliyor.
    """
    try:
        return drawdown.get_scan(start=start)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/scan/opportunity")
def get_opportunity_scan(start: bool = False):
    """
    Stocks below their high with the three quiet readings beside them: days
    since the low, how much the daily range contracted, and how much volume
    dried up. The panel sets every threshold itself.

    Zirvesinin altındaki hisseler, yanlarında üç sakinleşme okumasıyla: dipten
    bu yana kaç gün, günlük aralık ne kadar daraldı, hacim ne kadar kurudu.
    Eşiklerin hepsini panel kendi koyuyor.
    """
    try:
        return opportunity.get_scan(start=start)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/squeeze/{symbol}")
def get_squeeze_status(symbol: str, mode: str = "percentile", percentile: float = 0.25):
    symbol = check_symbol(symbol)
    try:
        return squeeze.status_for(symbol, mode=mode, percentile=percentile)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/sr/{symbol}")
def get_sr(symbol: str):
    symbol = check_symbol(symbol)
    try:
        return get_sr_zones(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

@app.get("/api/earnings/{symbol}")
def get_earnings_markers(symbol: str):
    symbol = check_symbol(symbol)
    try:
        return get_earnings(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/swing/{symbol}")
def get_swing(symbol: str):
    """The last prominent swing, for the automatic Fibonacci retracement."""
    symbol = check_symbol(symbol)
    try:
        return get_last_swing(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/pe-band/{symbol}")
def get_pe_band(symbol: str):
    """Where the symbol's P/E stands in its own history."""
    symbol = check_symbol(symbol)
    try:
        return pe_band(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/cost-profile/{symbol}")
def get_cost_profile(symbol: str):
    """Traded volume laid out by price, and how much of it is above water."""
    symbol = check_symbol(symbol)
    try:
        return cost_profile(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/pb-band/{symbol}")
def get_pb_band(symbol: str):
    """Where the symbol's P/B stands in its own history."""
    symbol = check_symbol(symbol)
    try:
        return pb_band(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/relative-strength/{symbol}")
def get_relative_strength(symbol: str):
    """The symbol's return against its sector's peer median and against XU100."""
    symbol = check_symbol(symbol)
    try:
        return relative_strength(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/sectors")
def get_sector_map():
    """Every sector's return against the market's, with its members."""
    try:
        return sector_map()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/reaction/{symbol}")
def get_reaction_profile(symbol: str):
    """Whether the symbol's sharp moves and earnings reactions came back or ran on."""
    symbol = check_symbol(symbol)
    try:
        return reaction_profile(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/patterns/{symbol}")
def get_similar_patterns(symbol: str, start: str, end: str):
    symbol = check_symbol(symbol)
    try:
        return find_similar(symbol, start, end)
    except ValueError as e:
        code, *rest = e.args
        raise HTTPException(status_code=400, detail={"code": code, "limit": rest[0] if rest else None})
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/formations/{symbol}")
def get_formations(symbol: str, start: str, end: str):
    symbol = check_symbol(symbol)
    try:
        return find_formations(symbol, start, end)
    except ValueError as e:
        code, *rest = e.args
        raise HTTPException(status_code=400, detail={"code": code, "limit": rest[0] if rest else None})
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/formation-watch/{symbol}")
def get_formation_watch(symbol: str):
    symbol = check_symbol(symbol)
    try:
        return get_watch(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/formation-scores/{symbol}")
def get_formation_scores(symbol: str, measure: bool = False):
    symbol = check_symbol(symbol)
    try:
        return get_scores(symbol, measure)
    except ValueError as e:
        code, *rest = e.args
        raise HTTPException(status_code=400, detail={"code": code, "limit": rest[0] if rest else None})
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/moves/{symbol}")
def get_sharp_moves(symbol: str):
    symbol = check_symbol(symbol)
    try:
        return get_moves(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/sharp-fall/{symbol}")
def get_sharp_fall(symbol: str):
    """The symbol's recent sharp fall on its own, if there was one."""
    symbol = check_symbol(symbol)
    try:
        return sharp_fall.for_symbol(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/anchors/{symbol}")
def get_anchor_levels(symbol: str):
    symbol = check_symbol(symbol)
    try:
        return get_anchors(symbol)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/kap/disclosure/{disclosure_id}")
def get_disclosure_text(disclosure_id: int):
    try:
        return {"id": disclosure_id, "text": get_text(disclosure_id)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))
