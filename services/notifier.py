import json
import logging
from urllib.parse import urlparse
from pywebpush import webpush, WebPushException
from config import VAPID_PRIVATE_KEY_PATH, VAPID_CLAIMS
from db.database import delete_subscription_by_endpoint

logger = logging.getLogger(__name__)


async def send_push(alert: dict) -> bool:
    payload = json.dumps({
        "title": f"FX Alert: {alert['base']}/{alert['quote']}",
        "body": f"Rate is {alert['direction']} {alert['target_rate']}",
    })
    parsed = urlparse(alert["endpoint"])
    aud = f"{parsed.scheme}://{parsed.netloc}"
    claims = {**VAPID_CLAIMS, "aud": aud}
    try:
        webpush(
            subscription_info={
                "endpoint": alert["endpoint"],
                "keys": {"p256dh": alert["p256dh"], "auth": alert["auth"]},
            },
            data=payload,
            vapid_private_key=VAPID_PRIVATE_KEY_PATH,
            vapid_claims=claims,
            ttl=86400,
            headers={} if alert["endpoint"].startswith("https://web.push.apple.com") else {"Topic": alert['id'].replace('-', '')[:32]},
        )
        return True
    except WebPushException as e:
        if e.response is not None and e.response.status_code == 410:
            logger.info(f"Subscription expired, cleaning up endpoint for alert {alert['id']}")
            await delete_subscription_by_endpoint(alert["endpoint"])
        else:
            logger.warning(f"Push failed for alert {alert['id']}: {e}")
        return False
