import re
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, field_validator
from db.database import save_subscription, save_alert, delete_alert, get_alerts_by_endpoint, reset_cooldown
import sources as _sources
from main import limiter

_CURRENCY_RE = re.compile(r"^[A-Z]{2,4}$")
MAX_ALERTS_PER_SUBSCRIPTION = 20

router = APIRouter(prefix="/api")


class SubscribeRequest(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


class AlertRequest(BaseModel):
    endpoint: str
    p256dh: str
    auth: str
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
        if v <= 0 or v > 1_000_000:
            raise ValueError("target_rate must be between 0 and 1,000,000")
        return v

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v):
        if len(v) > 2048:
            raise ValueError("endpoint too long")
        return v


@router.post("/subscribe")
@limiter.limit("10/minute")
async def subscribe(request: Request, req: AlertRequest):
    existing = await get_alerts_by_endpoint(req.endpoint)
    if len(existing) >= MAX_ALERTS_PER_SUBSCRIPTION:
        raise HTTPException(status_code=429, detail=f"Maximum {MAX_ALERTS_PER_SUBSCRIPTION} alerts per subscription")
    sub_id = await save_subscription(req.endpoint, req.p256dh, req.auth)
    await save_alert(sub_id, req.base, req.quote, req.direction, req.target_rate, req.source)
    return {"ok": True}


@router.post("/my-alerts")
@limiter.limit("30/minute")
async def my_alerts(request: Request, req: SubscribeRequest):
    return await get_alerts_by_endpoint(req.endpoint)


@router.delete("/alerts/{alert_id}")
@limiter.limit("30/minute")
async def delete_alert_route(request: Request, alert_id: str):
    deleted = await delete_alert(alert_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}


@router.post("/alerts/{alert_id}/reactivate")
@limiter.limit("10/minute")
async def reactivate_alert(request: Request, alert_id: str):
    reset = await reset_cooldown(alert_id)
    if not reset:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}
