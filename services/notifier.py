import asyncio
import ipaddress
import json
import logging
import socket
from urllib.parse import urlparse

from pywebpush import webpush, WebPushException
from config import VAPID_PRIVATE_KEY_PATH, VAPID_CLAIMS
from db.database import delete_subscription_by_endpoint

logger = logging.getLogger(__name__)
PUSH_TIMEOUT_SECONDS = 10


def _resolves_to_public_https(endpoint: str) -> bool:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower().strip(".")
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


async def send_push(alert: dict) -> bool:
    endpoint = alert["endpoint"]
    if not await asyncio.to_thread(_resolves_to_public_https, endpoint):
        logger.warning(f"Blocked unsafe push endpoint for alert {alert['id']}")
        return False

    payload = json.dumps({
        "title": f"FX Alert: {alert['base']}/{alert['quote']}",
        "body": f"Rate is {alert['direction']} {alert['target_rate']}",
    })
    parsed = urlparse(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    claims = {**VAPID_CLAIMS, "aud": aud}
    headers = {} if endpoint.startswith("https://web.push.apple.com") else {"Topic": alert["id"].replace("-", "")[:32]}

    try:
        await asyncio.to_thread(
            webpush,
            subscription_info={
                "endpoint": endpoint,
                "keys": {"p256dh": alert["p256dh"], "auth": alert["auth"]},
            },
            data=payload,
            vapid_private_key=VAPID_PRIVATE_KEY_PATH,
            vapid_claims=claims,
            ttl=86400,
            headers=headers,
            timeout=PUSH_TIMEOUT_SECONDS,
        )
        return True
    except WebPushException as e:
        if e.response is not None and e.response.status_code == 410:
            logger.info(f"Subscription expired, cleaning up endpoint for alert {alert['id']}")
            await delete_subscription_by_endpoint(endpoint)
        else:
            logger.warning(f"Push failed for alert {alert['id']}: {e}")
        return False
    except Exception as e:
        logger.warning(f"Unexpected push error for alert {alert['id']}: {e}")
        return False
