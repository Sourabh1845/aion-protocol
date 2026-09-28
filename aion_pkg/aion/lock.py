import sqlite3
import time

from aion.paths import db_file as _db_file
from aion.store_guard import StoreUnavailable, open_store

LOCK_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS token_locks (
        jti TEXT PRIMARY KEY,
        locked_at REAL,
        expires_at REAL
    )
    """,
)


def _get_conn():
    """Open the lock store, or fail closed with a fix-it message."""
    return open_store(_db_file(), LOCK_SCHEMA)

def init_lock_table():
    """Schema is applied on every open; never crash import on a broken store."""
    try:
        conn = _get_conn()
        conn.close()
    except StoreUnavailable:
        pass

def acquire_lock(jti: str, ttl_seconds: float = 5.0) -> bool:
    conn = _get_conn()
    now = time.time()
    expires = now + ttl_seconds
    try:
        # Clean expired locks first
        conn.execute(
            "DELETE FROM token_locks WHERE expires_at < ?", (now,)
        )
        # Try to insert lock
        conn.execute(
            "INSERT INTO token_locks (jti, locked_at, expires_at) VALUES (?, ?, ?)",
            (jti, now, expires)
        )
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def release_lock(jti: str):
    conn = _get_conn()
    conn.execute("DELETE FROM token_locks WHERE jti=?", (jti,))
    conn.commit()
    conn.close()

init_lock_table()