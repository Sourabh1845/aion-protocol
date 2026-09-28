from datetime import datetime

from aion.paths import db_file as _db_file
from aion.store_guard import StoreUnavailable, open_store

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
    """
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event TEXT,
        jti TEXT,
        scope TEXT,
        timestamp TEXT,
        prev_hash TEXT,
        hash TEXT
    )
    """,
)


def get_conn():
    """Open the authority store, or fail closed with a fix-it message."""
    return open_store(_db_file(), AUTHORITY_SCHEMA)

def init_db():
    conn = get_conn()
    conn.commit()
    conn.close()

def insert_authority(auth):
    import json
    conn = get_conn()
    conn.execute("""
        INSERT INTO authorities VALUES (?,?,?,?,?,?,?,?,?)
    """, (
        auth["jti"], auth["issuer"], auth["scope"],
        auth.get("parent"), json.dumps(auth.get("policy", {})),
        auth["issued_at"], auth["expires_at"],
        int(auth["consumed"]), int(auth["revoked"])
    ))
    conn.commit()
    conn.close()

def get_authority(jti):
    import json
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM authorities WHERE jti=?", (jti,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "jti": row[0], "issuer": row[1], "scope": row[2],
        "parent": row[3], "policy": json.loads(row[4]),
        "issued_at": row[5], "expires_at": row[6],
        "consumed": bool(row[7]), "revoked": bool(row[8])
    }

def mark_consumed(jti):
    conn = get_conn()
    conn.execute(
        "UPDATE authorities SET consumed=1 WHERE jti=?", (jti,)
    )
    conn.commit()
    conn.close()

def revoke_authority(jti):
    conn = get_conn()
    conn.execute(
        "UPDATE authorities SET revoked=1 WHERE jti=?", (jti,)
    )
    conn.commit()
    conn.close()

def _sync_init():
    """Create the schema on import.

    Must never raise: a user with a broken store still needs the CLI and
    `aion doctor` to start, so they can read the fix-it message. The failure
    resurfaces, fail-closed, on the first real store access.
    """
    try:
        conn = get_conn()
        conn.close()
    except StoreUnavailable:
        pass

_sync_init()
