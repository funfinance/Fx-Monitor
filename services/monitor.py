import asyncio
import logging

from db.database import get_all_alerts, update_notified
from services.notifier import send_push
import sources

logger = logging.getLogger(__name__)

from config import POLL_INTERVAL
POLL_INTERVAL_SECONDS = POLL_INTERVAL


async def check_all_alerts():
    alerts = await get_all_alerts()
    if not alerts:
        return

    # skip alerts that have already been notified — user must reactivate
    active = [a for a in alerts if not a.get("last_notified_at")]

    if not active:
        return

    # deduplicate: only fetch each (source, base, quote) pair once
    pairs: dict[tuple, float] = {}
    for alert in active:
        key = (alert["source"], alert["base"], alert["quote"])
        if key not in pairs:
            try:
                pairs[key] = await sources.get_source(alert["source"]).get_rate(alert["base"], alert["quote"])
            except Exception as e:
                logger.warning(f"Failed to fetch {key}: {e}")

    for alert in active:
        key = (alert["source"], alert["base"], alert["quote"])
        rate = pairs.get(key)
        if rate is None:
            continue
        triggered = (
            (alert["direction"] == "above" and rate >= alert["target_rate"]) or
            (alert["direction"] == "below" and rate <= alert["target_rate"])
        )
        if not triggered:
            continue
        logger.info(f"Poll: triggered — {alert['base']}/{alert['quote']} {alert['direction']} {alert['target_rate']} rate={rate:.4f}")
        success = await send_push(alert)
        if success:
            await update_notified(alert["id"])


async def poll_loop():
    while True:
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        try:
            await check_all_alerts()
        except Exception as e:
            logger.error(f"Monitor error: {e}", exc_info=True)
