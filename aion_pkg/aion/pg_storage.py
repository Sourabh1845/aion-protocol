import psycopg2
from psycopg2 import pool
import json
import os
from datetime import datetime, timezone
from contextlib import contextmanager

DATABASE_URL = os.environ.get("DATABASE_URL")

connection_pool = None
_last_error = None


def _build_pool():
    """Lazy pool - import pe connect NAHI. Pehli request pe, fail-safe."""
    global connection_pool, _last_error
    if connection_pool is not None:
        return connection_pool
    try:
        if DATABASE_URL:
            connection_pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=10,
                dsn=DATABASE_URL
            )
        else:
            connection_pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=5,
                host=os.environ.get("DB_HOST", "localhost"),
                port=5432,
                database="aion_db",
                user="postgres",
                password=os.environ.get("DB_PASSWORD", "SRS")
            )
        print("PostgreSQL connection pool created")
    except Exception as e:
        _last_error = str(e)
        print(f"PostgreSQL pool unavailable (degraded mode): {e}")
        return None
    return connection_pool


def db_status():
    """Health endpoint ke liye - DB up hai ya nahi, bina crash ke."""
    if connection_pool is not None:
        return "connected"
    return f"unavailable: {_last_error or 'not initialized yet'}"


@contextmanager
def get_conn():
    pool_ = _build_pool()
    if pool_ is None:
        raise RuntimeError(f"DATABASE_UNAVAILABLE: {_last_error}")
    conn = pool_.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool_.putconn(conn)

def init_pg_db():
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS authorities (
                jti TEXT PRIMARY KEY,
                issuer TEXT,
                scope TEXT,
                parent TEXT,
                policy JSONB,
                issued_at TIMESTAMPTZ,
                expires_at TIMESTAMPTZ,
                consumed BOOLEAN DEFAULT FALSE,
                revoked BOOLEAN DEFAULT FALSE
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id SERIAL PRIMARY KEY,
                event TEXT,
                jti TEXT,
                scope TEXT,
                timestamp TIMESTAMPTZ,
                prev_hash TEXT,
                hash TEXT
            )
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_authorities_jti 
            ON authorities(jti)
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_audit_timestamp 
            ON audit_log(timestamp)
        """)
        print("PostgreSQL DB initialized successfully")

def pg_insert_authority(auth: dict):
    import json
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO authorities (jti, issuer, scope, parent, policy, issued_at, expires_at, consumed, revoked, signature)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (jti) DO UPDATE SET
                policy = EXCLUDED.policy,
                consumed = EXCLUDED.consumed
        """, (
            auth["jti"], auth["issuer"], auth["scope"], auth.get("parent"),
            json.dumps(auth.get("policy", {})),
            auth["issued_at"], auth["expires_at"],
            auth.get("consumed", False), auth.get("revoked", False), auth.get("signature")
        ))
def pg_get_authority(jti):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM authorities WHERE jti=%s", (jti,)
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "jti": row[0], "issuer": row[1], "scope": row[2],
        "parent": row[3], "policy": row[4],
        "issued_at": str(row[5]), "expires_at": str(row[6]),
        "consumed": row[7], "revoked": row[8]
    }

def pg_mark_consumed(jti):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE authorities SET consumed=TRUE WHERE jti=%s", (jti,)
        )

def pg_revoke_authority(jti):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE authorities SET revoked=TRUE WHERE jti=%s", (jti,)
        )