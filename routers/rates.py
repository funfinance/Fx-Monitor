import re
from datetime import datetime
from fastapi import APIRouter, Query, HTTPException, Request
import sources
from main import limiter

router = APIRouter(prefix="/api")

_CURRENCY_RE = re.compile(r"^[A-Z]{2,4}$")
_INTERVAL_ALLOWED = {"1m", "5m", "15m", "30m", "1h", "1d", "1wk", "1mo"}


def _validate_currency(code: str):
    if not _CURRENCY_RE.match(code.upper()):
        raise HTTPException(status_code=400, detail=f"Invalid currency code: {code}")

def _validate_source(name: str):
    if name not in sources.list_sources():
        raise HTTPException(status_code=400, detail=f"Unknown source: {name}")

def _validate_date(date_str: str):
    try:
        datetime.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date format: {date_str}")

def _validate_interval(interval: str):
    if interval not in _INTERVAL_ALLOWED:
        raise HTTPException(status_code=400, detail=f"Invalid interval: {interval}")


@router.get("/sources")
async def get_sources():
    return sources.list_sources()


@router.get("/currencies")
@limiter.limit("30/minute")
async def get_currencies(request: Request, source: str = Query(default="Frankfurter")):
    _validate_source(source)
    return await sources.get_source(source).get_currencies()


@router.get("/rate")
@limiter.limit("60/minute")
async def get_rate(request: Request, base: str, quote: str, source: str = Query(default="Frankfurter")):
    _validate_source(source)
    _validate_currency(base)
    _validate_currency(quote)
    rate = await sources.get_source(source).get_rate(base.upper(), quote.upper())
    return {"base": base.upper(), "quote": quote.upper(), "rate": rate}


@router.get("/history")
@limiter.limit("20/minute")
async def get_history(request: Request, base: str, quote: str, start: str, end: str,
                      source: str = Query(default="Frankfurter"),
                      interval: str = Query(default="1d")):
    _validate_source(source)
    _validate_currency(base)
    _validate_currency(quote)
    _validate_interval(interval)
    _validate_date(start)
    _validate_date(end)
    data = await sources.get_source(source).get_history(base.upper(), quote.upper(), start, end, interval)
    return data
