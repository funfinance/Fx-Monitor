import os
from dotenv import load_dotenv
load_dotenv()

VAPID_PRIVATE_KEY_PATH = os.getenv("VAPID_PRIVATE_KEY_PATH", "vapid_private.pem")
VAPID_PUBLIC_KEY       = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_CLAIMS           = {"sub": os.getenv("VAPID_EMAIL", "mailto:admin@example.com")}

POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "60"))
