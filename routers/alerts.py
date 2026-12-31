import ipaddress
import math
import re
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, field_validator, model_validator
from db.database import save_subscription, save_alert, delete_alert, get_alerts_by_endpoint, reset_cooldown
import sources as _sources
from main import limiter

_CURRENCY_RE = re.compile(r"^[A-Z]{2,4}$")
MAX_ALERTS_PER_SUBSCRIPTION = 20

router = APIRouter(prefix="/api")


def is_safe_push_endpoint(endpoint: str) -> bool:
    if not endpoint or len(endpoint) > 2048:
        return False
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower().strip(".")
    if host == "localhost" or host.endswith(".local") or host.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_global
    except ValueError:
        return "." in host


def _require_endpoint(header_ep: str | None, query_ep: str | None) -> str:
    endpoint = (header_ep or query_ep or "").strip()
    if not is_safe_push_endpoint(endpoint):
        raise HTTPException(status_code=400, detail="Valid push endpoint is required")
    return endpoint


class SubscribeRequest(BaseModel):
    endpoint: str
    p256dh: str
    auth: str

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v):
        if not is_safe_push_endpoint(v):
            raise ValueError("Invalid push endpoint URL (must be a public HTTPS endpoint)")
        return v


class AlertRequest(SubscribeRequest):
    base: str
    quote: str
    direction: str
    target_rate: float
    source: str = "Frankfurter"

    @field_validator("base", "quote")
    @classmethod
    def validate_currency(cls, v):
        if not _CURRENCY_RE.match(v.upper()):
            raise ValueError(f"Invalid currency code: {v}")
        return v.upper()

    @field_validator("direction")
    @classmethod
    def validate_direction(cls, v):
        if v not in ("above", "below"):
            raise ValueError("direction must be 'above' or 'below'")
        return v

    @field_validator("source")
    @classmethod
    def validate_source(cls, v):
        if v not in _sources.list_sources():
            raise ValueError(f"Unknown source: {v}")
        return v

    @field_validator("target_rate")
    @classmethod
    def validate_target_rate(cls, v):
        if not math.isfinite(v) or v <= 0 or v > 1_000_000:
            raise ValueError("target_rate must be a finite number between 0 and 1,000,000")
        return v

    @model_validator(mode="after")
    def validate_pair(self):
        if self.base == self.quote:
            raise ValueError("base and quote currencies must differ")
        return self


@router.post("/subscribe")
@limiter.limit("10/minute")
async def subscribe(request: Request, req: AlertRequest):
    existing = await get_alerts_by_endpoint(req.endpoint)
    if len(existing) >= MAX_ALERTS_PER_SUBSCRIPTION:
        raise HTTPException(status_code=429, detail=f"Maximum {MAX_ALERTS_PER_SUBSCRIPTION} alerts per subscription")
    sub_id = await save_subscription(req.endpoint, req.p256dh, req.auth)
    alert_id = await save_alert(sub_id, req.base, req.quote, req.direction, req.target_rate, req.source)
    return {"ok": True, "id": alert_id}


@router.post("/my-alerts")
@limiter.limit("30/minute")
async def my_alerts(request: Request, req: SubscribeRequest):
    return await get_alerts_by_endpoint(req.endpoint)


@router.delete("/alerts/{alert_id}")
@limiter.limit("30/minute")
async def delete_alert_route(
    request: Request,
    alert_id: str,
    x_push_endpoint: str | None = Header(default=None),
    endpoint: str | None = Query(default=None),
):
    ep = _require_endpoint(x_push_endpoint, endpoint)
    deleted = await delete_alert(alert_id, ep)
    if not deleted:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}


@router.post("/alerts/{alert_id}/reactivate")
@limiter.limit("10/minute")
async def reactivate_alert(
    request: Request,
    alert_id: str,
    x_push_endpoint: str | None = Header(default=None),
    endpoint: str | None = Query(default=None),
):
    ep = _require_endpoint(x_push_endpoint, endpoint)
    reset = await reset_cooldown(alert_id, ep)
    if not reset:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}
