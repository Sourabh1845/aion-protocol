import re
import os

api_path = 'aion_pkg/aion/api.py'
pg_path = 'aion_pkg/aion/pg_storage.py'

# 1. Fix api.py (Add consumed check)
if os.path.exists(api_path):
    with open(api_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    old_block = """auth = pg_get_authority(req.jti)
        if not auth:
            release_lock(req.jti)
            return {"error": "NOT_FOUND"}"""
    
    new_block = """auth = pg_get_authority(req.jti)
        if not auth:
            release_lock(req.jti)
            return {"error": "NOT_FOUND"}
        if auth.get("consumed"):
            release_lock(req.jti)
            return {"error": "ENFORCEMENT_DENIED", "reason": "TOKEN_ALREADY_CONSUMED"}"""
    
    if old_block in content:
        content = content.replace(old_block, new_block)
        with open(api_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print("✅ api.py fixed: Added consumed check.")
    else:
        print("⚠️ api.py: Block not found, manual check needed.")

# 2. Fix pg_storage.py (Make it UPDATE instead of INSERT)
if os.path.exists(pg_path):
    with open(pg_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Naya function jo database mein update karega
    new_func = '''def pg_insert_authority(auth: dict):
    import json
    with get_conn() as conn:
        cur = conn.cursor()
        # Pehle UPDATE try karo
        cur.execute("""
            UPDATE authorities 
            SET policy = %s, consumed = %s, revoked = %s 
            WHERE jti = %s
        """, (json.dumps(auth.get("policy", {})), auth.get("consumed", False), auth.get("revoked", False), auth["jti"]))
        
        # Agar record nahi mila (naya token), toh INSERT karo
        if cur.rowcount == 0:
            cur.execute("""
                INSERT INTO authorities (jti, issuer, scope, parent, policy, issued_at, expires_at, consumed, revoked, signature)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                auth["jti"], auth["issuer"], auth["scope"], auth.get("parent"),
                json.dumps(auth.get("policy", {})),
                auth["issued_at"], auth["expires_at"],
                auth.get("consumed", False), auth.get("revoked", False), auth.get("signature")
            ))
'''
    # Regex se purana function dhoondh kar replace karo
    pattern = r"def pg_insert_authority\(auth: dict\):.*?(?=\ndef |\nasync def |\Z)"
    if re.search(pattern, content, flags=re.DOTALL):
        content = re.sub(pattern, new_func, content, flags=re.DOTALL)
        with open(pg_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print("✅ pg_storage.py fixed: Replaced with UPDATE/INSERT logic.")
    else:
        print("⚠️ pg_storage.py: Function not found, manual check needed.")