import os
import uuid
import aiosqlite

DB_PATH = os.getenv("DB_PATH", "fx_monitor.db")


async def _connect():
    db = await aiosqlite.connect(DB_PATH)
    await db.execute("PRAGMA foreign_keys = ON")
    await db.execute("PRAGMA busy_timeout = 5000")
    return db


async def init_db():
    db = await _connect()
    try:
        await db.execute("PRAGMA journal_mode = WAL")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscriptions (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                endpoint  TEXT UNIQUE NOT NULL,
                p256dh    TEXT NOT NULL,
                auth      TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id               TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
                sub_id           INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
                base             TEXT NOT NULL,
                quote            TEXT NOT NULL,
                direction        TEXT NOT NULL CHECK(direction IN ('above','below')),
                target_rate      REAL NOT NULL,
                source           TEXT NOT NULL DEFAULT 'Frankfurter',
                created_at       TEXT NOT NULL DEFAULT (datetime('now')),
                last_notified_at TEXT
            )
        """)
        await db.commit()
    finally:
        await db.close()


async def save_subscription(endpoint: str, p256dh: str, auth: str) -> int:
    db = await _connect()
    try:
        # Upsert keys so browser push-subscription key rotation takes effect immediately.
        await db.execute(
            """
            INSERT INTO subscriptions (endpoint, p256dh, auth) VALUES (?,?,?)
            ON CONFLICT(endpoint) DO UPDATE SET p256dh=excluded.p256dh, auth=excluded.auth
            """,
            (endpoint, p256dh, auth),
        )
        await db.commit()
        row = await (await db.execute(
            "SELECT id FROM subscriptions WHERE endpoint=?", (endpoint,)
        )).fetchone()
        return row[0]
    finally:
        await db.close()


async def save_alert(sub_id: int, base: str, quote: str, direction: str, target_rate: float, source: str) -> str:
    alert_id = str(uuid.uuid4())
    db = await _connect()
    try:
        await db.execute(
            "INSERT INTO alerts (id, sub_id, base, quote, direction, target_rate, source) VALUES (?,?,?,?,?,?,?)",
            (alert_id, sub_id, base, quote, direction, target_rate, source),
        )
        await db.commit()
        return alert_id
    finally:
        await db.close()


async def get_alerts_by_endpoint(endpoint: str) -> list[dict]:
    db = await _connect()
    try:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute("""
            SELECT a.id, a.base, a.quote, a.direction, a.target_rate, a.source, a.created_at, a.last_notified_at
            FROM alerts a JOIN subscriptions s ON a.sub_id = s.id
            WHERE s.endpoint = ?
        """, (endpoint,))).fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def get_all_alerts() -> list[dict]:
    db = await _connect()
    try:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute("""
            SELECT a.id, a.base, a.quote, a.direction, a.target_rate, a.source,
                   a.last_notified_at, s.endpoint, s.p256dh, s.auth
            FROM alerts a JOIN subscriptions s ON a.sub_id = s.id
        """)).fetchall()
        return [dict(r) for r in rows]
    finally:
        await db.close()


async def reset_cooldown(alert_id: str, endpoint: str) -> bool:
    db = await _connect()
    try:
        cursor = await db.execute(
            """
            UPDATE alerts SET last_notified_at = NULL
            WHERE id=? AND sub_id IN (SELECT id FROM subscriptions WHERE endpoint=?)
            """,
            (alert_id, endpoint),
        )
        await db.commit()
        return cursor.rowcount > 0
    finally:
        await db.close()


async def update_notified(alert_id: str):
    db = await _connect()
    try:
        await db.execute(
            "UPDATE alerts SET last_notified_at = datetime('now') WHERE id=?", (alert_id,)
        )
        await db.commit()
    finally:
        await db.close()


async def delete_alert(alert_id: str, endpoint: str) -> bool:
    db = await _connect()
    try:
        cursor = await db.execute(
            """
            DELETE FROM alerts
            WHERE id=? AND sub_id IN (SELECT id FROM subscriptions WHERE endpoint=?)
            """,
            (alert_id, endpoint),
        )
        await db.commit()
        return cursor.rowcount > 0
    finally:
        await db.close()


async def delete_subscription_by_endpoint(endpoint: str):
    db = await _connect()
    try:
        row = await (await db.execute(
            "SELECT id FROM subscriptions WHERE endpoint=?", (endpoint,)
        )).fetchone()
        if row:
            await db.execute("DELETE FROM alerts WHERE sub_id=?", (row[0],))
            await db.execute("DELETE FROM subscriptions WHERE id=?", (row[0],))
            await db.commit()
    finally:
        await db.close()
