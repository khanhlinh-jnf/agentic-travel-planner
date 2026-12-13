"""Application-owned Postgres pools and schema; no database work at import time."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from app.config import settings

sync_pool = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS travel_preferences (
    user_id TEXT PRIMARY KEY,
    data JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS travel_sessions (
    thread_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    messages JSONB NOT NULL DEFAULT '[]',
    runs JSONB NOT NULL DEFAULT '[]',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS travel_sessions_user_updated
    ON travel_sessions (user_id, updated_at DESC);
CREATE TABLE IF NOT EXISTS travel_daily_actions (
    day DATE PRIMARY KEY,
    actions INTEGER NOT NULL CHECK (actions >= 0)
);
"""


def enabled() -> bool:
    return sync_pool is not None


@asynccontextmanager
async def database_runtime():
    global sync_pool
    if not settings.database_url:
        if settings.database_required or settings.public_demo:
            raise RuntimeError("DATABASE_URL is required for this deployment.")
        yield None
        return

    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    from app import schemas

    kwargs = {"autocommit": True, "prepare_threshold": None, "row_factory": dict_row,
              "connect_timeout": 10}
    synchronous = ConnectionPool(
        settings.database_url, kwargs=kwargs, min_size=0, max_size=4,
        open=False, timeout=15, max_idle=60, check=ConnectionPool.check_connection,
    )
    allowed = [("app.schemas", name) for name, value in vars(schemas).items()
               if isinstance(value, type) and value.__module__ == "app.schemas"]
    saver = PostgresSaver(synchronous, serde=JsonPlusSerializer(allowed_msgpack_modules=allowed))

    def initialize():
        synchronous.open()
        with synchronous.connection() as connection:
            connection.execute(SCHEMA, prepare=False)
        saver.setup()

    try:
        await asyncio.to_thread(initialize)
        sync_pool = synchronous
    except Exception:
        await asyncio.to_thread(synchronous.close)
        raise RuntimeError(
            "Postgres initialization failed. Check DATABASE_URL, SSL and database availability."
        ) from None
    try:
        from app.services.postgres_checkpoint import ThreadedPostgresSaver

        yield ThreadedPostgresSaver(saver)
    finally:
        sync_pool = None
        await asyncio.to_thread(synchronous.close)


async def fetch_one(query, params=()):
    if sync_pool is None:
        return None

    def fetch():
        with sync_pool.connection() as connection:
            return connection.execute(query, params).fetchone()

    return await asyncio.to_thread(fetch)


async def execute(query, params=()):
    if sync_pool is not None:
        def query_database():
            with sync_pool.connection() as connection:
                connection.execute(query, params)

        await asyncio.to_thread(query_database)


async def register_trip(thread_id, user_id):
    await execute(
        "INSERT INTO travel_sessions (thread_id, user_id) VALUES (%s, %s)",
        (thread_id, user_id),
    )


async def save_run(thread_id, record):
    if not enabled():
        return
    from psycopg.types.json import Jsonb

    await execute(
        "UPDATE travel_sessions SET runs = runs || %s, updated_at = now() WHERE thread_id = %s",
        (Jsonb([record]), thread_id),
    )


async def append_turn(thread_id, user_text, assistant_text):
    if not enabled():
        return
    from psycopg.types.json import Jsonb

    await execute(
        "UPDATE travel_sessions SET messages = messages || %s, updated_at = now() "
        "WHERE thread_id = %s",
        (Jsonb([{"role": "user", "text": user_text},
                {"role": "assistant", "text": assistant_text}]), thread_id),
    )


async def session(thread_id):
    return await fetch_one("SELECT * FROM travel_sessions WHERE thread_id = %s", (thread_id,))


async def sessions(user_id):
    if not enabled():
        return []
    def fetch():
        with sync_pool.connection() as connection:
            return connection.execute(
                "SELECT thread_id, updated_at FROM travel_sessions "
                "WHERE user_id = %s ORDER BY updated_at DESC LIMIT 12", (user_id,),
            ).fetchall()

    return await asyncio.to_thread(fetch)


async def reserve_public_action() -> bool:
    row = await fetch_one(
        "INSERT INTO travel_daily_actions (day, actions) VALUES (CURRENT_DATE, 1) "
        "ON CONFLICT (day) DO UPDATE SET actions = travel_daily_actions.actions + 1 "
        "WHERE travel_daily_actions.actions < %s RETURNING actions",
        (settings.demo_daily_action_limit,),
    )
    return row is not None
