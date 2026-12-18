"""Single owner sign-in. Password hash and signing key are server-only configuration."""
import base64
import hashlib
import hmac
import os
import secrets
import time

COOKIE = "docdesk_owner"
MAX_AGE = 8 * 3600


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                         n=16384, r=8, p=1, dklen=32)
    return salt + ":" + key.hex()


def config():
    name = os.environ.get("DOCDESK_OWNER", "")
    stored = os.environ.get("DOCDESK_PASSWORD_HASH", "")
    secret = os.environ.get("DOCDESK_SESSION_KEY", "")
    try:
        salt, key = stored.split(":")
        if len(bytes.fromhex(salt)) != 16 or len(bytes.fromhex(key)) != 32:
            return None
    except ValueError:
        return None
    return (name, stored, secret.encode()) if name and len(secret) >= 32 else None


def check(name, password):
    c = config()
    if not c:
        return False
    hashed = password_hash(password, c[1].split(":")[0])
    return hmac.compare_digest(name.encode(), c[0].encode()) & hmac.compare_digest(hashed, c[1])


def sign():
    name, hashed, secret = config()
    payload = f"{int(time.time()) + MAX_AGE}.{secrets.token_urlsafe(18)}"
    mac = hmac.new(secret, (payload + "\0" + name + "\0" + hashed).encode(), hashlib.sha256).hexdigest()
    return payload + "." + mac


def valid(token):
    c = config()
    if not c or not token or len(token)>150:
        return False
    try:
        expires, nonce, mac = token.split(".")
        ttl = int(expires) - int(time.time())
        expected = hmac.new(c[2], (expires + "." + nonce + "\0" + c[0] + "\0" + c[1]).encode(),
                            hashlib.sha256).hexdigest()
        return 0 < ttl <= MAX_AGE and mac.isascii() and hmac.compare_digest(mac, expected)
    except ValueError:
        return False


def reserve_login(ip):
    """Atomic PostgreSQL limit: 8 attempts per client / ten-minute window."""
    from .rag import connect
    key = hmac.new(config()[2], ip.encode(), hashlib.sha256).hexdigest()
    bucket = int(time.time()) // 600
    with connect() as db:
        db.execute("DELETE FROM docdesk_login_attempts WHERE bucket < %s", (bucket - 2,))
        value = db.execute("""INSERT INTO docdesk_login_attempts (client,bucket,attempts)
            VALUES (%s,%s,1) ON CONFLICT (client,bucket) DO UPDATE
            SET attempts = docdesk_login_attempts.attempts + 1
            WHERE docdesk_login_attempts.attempts < 8
            RETURNING attempts""", (key,bucket)).fetchone()
    return value is not None
