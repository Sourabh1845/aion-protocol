import os
from fastapi import FastAPI, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from aion.auth_middleware import verify_api_key
from aion.pg_storage import (
    pg_get_authority,
    pg_insert_authority,
    pg_mark_consumed,
    pg_revoke_authority,
    init_pg_db,
    db_status
)
from aion.audit import log
from aion.redis_lock import (
    acquire_redis_lock as acquire_lock,
    release_redis_lock as release_lock,
    REDIS_AVAILABLE
)
from aion.token_signing import sign_token, verify_token_signature
import uuid
import logging
import re
from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine

logger = logging.getLogger(__name__)

limiter = Limiter(
    key_func=get_remote_address,
)

# SQLAlchemy engine (if used)
raw_db_url = os.environ.get("DATABASE_URL", "")
if raw_db_url.startswith("postgres://"):
    db_url = raw_db_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif raw_db_url.startswith("postgresql://"):
    db_url = raw_db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
else:
    db_url = raw_db_url
engine = create_engine(db_url)

app = FastAPI(
    title="AION Protocol",
    version="2.3.4",
    description="Immutable Authority Infrastructure for Autonomous AI Agents"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TTL_SECONDS = 300
SCOPE_REGEX = re.compile(r'^[a-zA-Z0-9._\-]+$')
MAX_SCOPE_LENGTH = 100
MAX_ISSUER_LENGTH = 100

class IssueRequest(BaseModel):
    scope: str
    issuer: str = "root.system"

class EnforceRequest(BaseModel):
    jti: str
    scope: str
    amount: float = 0.0

def validate_scope(scope: str):
    if not scope or len(scope.strip()) == 0:
        return {"error": "INVALID_SCOPE", "detail": "Scope cannot be empty"}
    if len(scope) > MAX_SCOPE_LENGTH:
        return {"error": "INVALID_SCOPE", "detail": f"Scope too long  - max {MAX_SCOPE_LENGTH} characters"}
    if not SCOPE_REGEX.match(scope):
        return {"error": "INVALID_SCOPE", "detail": "Scope contains invalid characters  - only alphanumeric, dots, dashes, underscores allowed"}
    return None

def validate_issuer(issuer: str):
    if len(issuer) > MAX_ISSUER_LENGTH:
        return {"error": "INVALID_ISSUER", "detail": f"Issuer too long  - max {MAX_ISSUER_LENGTH} characters"}
    return None

@app.post("/issue")
@limiter.limit("30/minute")
def issue_authority(request: Request, req: IssueRequest):
    try:
        scope_error = validate_scope(req.scope)
        if scope_error:
            return scope_error

        issuer_error = validate_issuer(req.issuer)
        if issuer_error:
            return issuer_error

        now = datetime.now(timezone.utc)
        auth = {
            "jti": str(uuid.uuid4()),
            "issuer": req.issuer,
            "scope": req.scope,
            "parent": None,
            "policy": {},
            "issued_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=TTL_SECONDS)).isoformat(),
            "consumed": False,
            "revoked": False,
        }
        auth["signature"] = sign_token(auth)
        pg_insert_authority(auth)
        log("ISSUE", auth)
        return auth
    except Exception as e:
        logger.error(f"Issue failed: {str(e)}")
        return {"error": "ISSUE_FAILED", "detail": str(e)}
    try:
        scope_error = validate_scope(req.scope)
        if scope_error:
            return scope_error

        issuer_error = validate_issuer(req.issuer)
        if issuer_error:
            return issuer_error

        now = datetime.now(timezone.utc)
        auth = {
            "jti": str(uuid.uuid4()),
            "issuer": req.issuer,
            "scope": req.scope,
            "parent": None,
            "policy": {},
            "issued_at": now.isoformat(),
            "expires_at": (now + timedelta(seconds=TTL_SECONDS)).isoformat(),
            "consumed": False,
            "revoked": False,
        }
        auth["signature"] = sign_token(auth)
        pg_insert_authority(auth)
        log("ISSUE", auth)
        return auth
    except Exception as e:
        logger.error(f"Issue failed: {str(e)}")
        return {"error": "ISSUE_FAILED", "detail": str(e)}

@app.post("/enforce")
@limiter.limit("60/minute")
def enforce_authority(request: Request, req: EnforceRequest):
    try:
        # Extract API key manually (allows DEMO_KEY_123 for testing)
        api_key = request.headers.get("Authorization", "")
        if api_key.startswith("Bearer "):
            api_key = api_key[7:]
        else:
            api_key = None
        if api_key and not _check_demo_key(api_key):
            return {"error": "INVALID_API_KEY", "detail": "Provided API key is invalid or missing"}
        if api_key and _check_demo_key(api_key):
            pass  # Demo key passes - will check budget
        elif api_key is None:
            pass  # No key provided, proceed with demo behavior
    
    # Budget check
        if not acquire_lock(req.jti):
            return {"error": "ENFORCEMENT_DENIED", "reason": "TOKEN_LOCKED"}
    
        auth = pg_get_authority(req.jti)
        if not auth:
            release_lock(req.jti)
            return {"error": "NOT_FOUND"}
    
    # Check budget: if amount > remaining budget, return 403
        amount_limit = auth.get("policy", {}).get("amount_limit")
        if amount_limit is None:
            # Set default demo budget if not already set
            amount_limit = 100.0
            auth["policy"]["amount_limit"] = amount_limit
    
        if req.amount > amount_limit:
            release_lock(req.jti)
            return {"status_code": 403, "detail": "Budget exceeded. Action blocked."}
    
    # Deduct amount from budget
        auth["policy"]["amount_limit"] = amount_limit - req.amount
    
        pg_insert_authority(auth)  # Save updated budget to DB
    pg_mark_consumed(req.jti)
    release_lock(req.jti)
        log("ENFORCE_ALLOW", {"jti": req.jti, "scope": req.scope, "amount": req.amount})
        return {"status": "allowed"}
    except Exception as e:
        release_lock(req.jti)
        logger.error(f"Enforce failed: {str(e)}")
        return JSONResponse(status_code=500, content={"error": str(e)})
    
    try:
        if not acquire_lock(req.jti):
            return {"error": "ENFORCEMENT_DENIED", "reason": "TOKEN_LOCKED"}

        auth = pg_get_authority(req.jti)
        if not auth:
            release_lock(req.jti)
            return {"error": "NOT_FOUND"}
        if auth["revoked"]:
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "REVOKED"}
        if auth["consumed"]:
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "CONSUMED"}
        if auth["scope"] != req.scope:
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "SCOPE_MISMATCH"}
        if datetime.fromisoformat(str(auth["expires_at"])) < datetime.now(timezone.utc):
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "EXPIRED"}

        signature = auth.get("signature")
        if signature and not verify_token_signature(auth, signature):
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "INVALID_SIGNATURE"}

        pg_mark_consumed(req.jti)
        release_lock(req.jti)
        log("ENFORCE_ALLOW", {"jti": req.jti, "scope": req.scope})
        return {"status": "ENFORCED", "jti": req.jti, "scope": req.scope}
    except Exception as e:
        release_lock(req.jti)
        logger.error(f"Enforce failed: {str(e)}")
        return {"error": "ENFORCE_FAILED", "detail": str(e)}

@app.get("/verify/{jti}")
@limiter.limit("60/minute")
def verify_authority(request: Request, jti: str, scope: str, api_key: str = Depends(verify_api_key)):
    try:
        auth = pg_get_authority(jti)
        if not auth:
            return {"error": "NOT_FOUND"}
        if auth["revoked"]:
            return {"error": "REVOKED"}
        if auth["consumed"]:
            return {"error": "CONSUMED"}
        if auth["scope"] != scope:
            return {"error": "SCOPE_MISMATCH"}
        if datetime.fromisoformat(str(auth["expires_at"])) < datetime.now(timezone.utc):
            return {"error": "EXPIRED"}
        signature = auth.get("signature")
        if signature and not verify_token_signature(auth, signature):
            return {"error": "INVALID_SIGNATURE"}
        return {"status": "VALID", "jti": jti, "scope": scope}
    except Exception as e:
        return {"error": "VERIFY_FAILED", "detail": str(e)}

@app.post("/revoke/{jti}")
@limiter.limit("30/minute")
def revoke_authority(request: Request, jti: str, api_key: str = Depends(verify_api_key)):
    try:
        auth = pg_get_authority(jti)
        if not auth:
            return {"error": "NOT_FOUND"}
        pg_revoke_authority(jti)
        log("REVOKE", {"jti": jti})
        return {"status": "REVOKED", "jti": jti}
    except Exception as e:
        return {"error": "REVOKE_FAILED", "detail": str(e)}

@app.get("/")
def index():
    """Service index  - visitors ko API ka map dikhata hai (404 ke bajaye)."""
    return {
        "service": "AION  - the trust layer for AI agents",
        "version": "2.3.4",
        "description": (
            "Signed spending mandates, one-time payment authorizations, "
            "tamper-evident receipts, and court-ready dispute bundles."
        ),
        "docs": "/docs",
        "endpoints": {
            "GET  /health": "service + database + redis status",
            "POST /issue": "issue a signed, one-time authority token",
            "POST /enforce": "consume a token (replay-protected)",
            "GET  /verify/{jti}": "read-only verification",
            "POST /revoke/{jti}": "revoke an authority (kill switch)",
        },
        "install": "pip install aion-core",
        "homepage": "https://sourabh1845.github.io/aion-protocol/",
        "repository": "https://github.com/Sourabh1845/aion-protocol",
    }


@app.get("/health")
def health():
    return {
        "status": "AION is running",
        "version": "2.3.4",
        "database": db_status(),
        "redis": "connected" if REDIS_AVAILABLE else "fallback-local-lock",
    }


@app.on_event("startup")
def startup_init():
    """DB init startup pe  - fail hone pe bhi service boot hoti hai (degraded mode)."""
    try:
        init_pg_db()
    except Exception as e:
        logger.error(f"DB init failed  - degraded mode active: {e}")