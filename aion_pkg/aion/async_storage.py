import aiosqlite
import contextlib
import json
import sqlite3

from aion.paths import db_file as _db_file
from aion.store_guard import StoreUnavailable, describe, open_store

AUTHORITY_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS authorities (
        jti TEXT PRIMARY KEY,
        issuer TEXT,
        scope TEXT,
        parent TEXT,
        policy TEXT,
        issued_at TEXT,
        expires_at TEXT,
        consumed INTEGER DEFAULT 0,
        revoked INTEGER DEFAULT 0
    )
    """,
)


def _init():
    """Create the schema on import - never crash the CLI on a broken store."""
    try:
        conn = open_store(_db_file(), AUTHORITY_SCHEMA)
        conn.close()
    except StoreUnavailable:
        pass

_init()


@contextlib.asynccontextmanager
async def _store():
    """Async store handle, failing closed with the same fix-it message as the CLI."""
    path = _db_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = await aiosqlite.connect(str(path))
    except Exception as exc:  # noqa: BLE001 - re-raised as a clear fail-closed error
        raise StoreUnavailable(describe(path, exc)) from exc

    try:
        for statement in AUTHORITY_SCHEMA:
            await db.execute(statement)
    except Exception as exc:  # noqa: BLE001 - corrupt/read-only store
        await db.close()
        raise StoreUnavailable(describe(path, exc)) from exc

    try:
        yield db
    except sqlite3.Error as exc:
        raise StoreUnavailable(describe(path, exc)) from exc
    finally:
        await db.close()


async def async_get_authority(jti):
    async with _store() as db:
        async with db.execute(
            "SELECT * FROM authorities WHERE jti=?", (jti,)
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return None
    return {
        "jti": row[0], "issuer": row[1], "scope": row[2],
        "parent": row[3], "policy": json.loads(row[4]),
        "issued_at": row[5], "expires_at": row[6],
        "consumed": bool(row[7]), "revoked": bool(row[8])
    }

async def async_insert_authority(auth):
    async with _store() as db:
        await db.execute("""
            INSERT OR REPLACE INTO authorities 
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            auth["jti"], auth["issuer"], auth["scope"],
            auth.get("parent"), json.dumps(auth.get("policy", {})),
            auth["issued_at"], auth["expires_at"],
            int(auth["consumed"]), int(auth["revoked"])
        ))
        await db.commit()

async def async_mark_consumed(jti):
    async with _store() as db:
        await db.execute(
            "UPDATE authorities SET consumed=1 WHERE jti=?", (jti,)
        )
        await db.commit()

async def async_revoke_authority(jti):
    async with _store() as db:
        await db.execute(
            "UPDATE authorities SET revoked=1 WHERE jti=?", (jti,)
        )
        await db.commit()
