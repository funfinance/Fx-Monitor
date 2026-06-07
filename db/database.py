import uuid
import aiosqlite

import os
DB_PATH = os.getenv("DB_PATH", "fx_monitor.db")


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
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
                sub_id           INTEGER NOT NULL REFERENCES subscriptions(id),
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


async def save_subscription(endpoint: str, p256dh: str, auth: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT OR IGNORE INTO subscriptions (endpoint, p256dh, auth) VALUES (?,?,?)",
            (endpoint, p256dh, auth)
        )
        await db.commit()
        if cursor.lastrowid:
            return cursor.lastrowid
        row = await (await db.execute(
            "SELECT id FROM subscriptions WHERE endpoint=?", (endpoint,)
        )).fetchone()
        return row[0]


async def save_alert(sub_id: int, base: str, quote: str, direction: str, target_rate: float, source: str):
    alert_id = str(uuid.uuid4())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO alerts (id, sub_id, base, quote, direction, target_rate, source) VALUES (?,?,?,?,?,?,?)",
            (alert_id, sub_id, base, quote, direction, target_rate, source)
        )
        await db.commit()


async def get_alerts_by_endpoint(endpoint: str) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute("""
            SELECT a.id, a.base, a.quote, a.direction, a.target_rate, a.source, a.created_at, a.last_notified_at
            FROM alerts a JOIN subscriptions s ON a.sub_id = s.id
            WHERE s.endpoint = ?
        """, (endpoint,))).fetchall()
        return [dict(r) for r in rows]


async def get_all_alerts() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await (await db.execute("""
            SELECT a.id, a.base, a.quote, a.direction, a.target_rate, a.source,
                   a.last_notified_at, s.endpoint, s.p256dh, s.auth
            FROM alerts a JOIN subscriptions s ON a.sub_id = s.id
        """)).fetchall()
        return [dict(r) for r in rows]


async def reset_cooldown(alert_id: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "UPDATE alerts SET last_notified_at = NULL WHERE id=?", (alert_id,)
        )
        await db.commit()
        return cursor.rowcount > 0


async def update_notified(alert_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE alerts SET last_notified_at = datetime('now') WHERE id=?", (alert_id,)
        )
        await db.commit()


async def delete_alert(alert_id: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("DELETE FROM alerts WHERE id=?", (alert_id,))
        await db.commit()
        return cursor.rowcount > 0


async def delete_subscription_by_endpoint(endpoint: str):
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (await db.execute(
            "SELECT id FROM subscriptions WHERE endpoint=?", (endpoint,)
        )).fetchone()
        if row:
            await db.execute("DELETE FROM alerts WHERE sub_id=?", (row[0],))
            await db.execute("DELETE FROM subscriptions WHERE id=?", (row[0],))
            await db.commit()
