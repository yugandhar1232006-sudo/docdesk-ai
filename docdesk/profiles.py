"""Present only verified account details and sign-in times for that account."""
from datetime import datetime, timezone
from hashlib import sha256
import re

from . import rag

PROFILE_PLACEHOLDERS = re.compile(r"@@(ACCOUNT_NAME|ACCOUNT_EMAIL|ACCOUNT_CREATED|ACCOUNT_LAST_SIGN_IN|ACCOUNT_HISTORY|ACCOUNT_HISTORY_SCOPE|PROFILE_FIELDS_STATE)@@")


def valid_user_id(user_id):
    return isinstance(user_id, str) and bool(re.fullmatch(
        r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", user_id
    ))


def history_scope(user_id):
    if not valid_user_id(user_id):
        return ""
    return sha256(("docdesk-question-history-v1:" + user_id).encode()).hexdigest()


def clean_string(value):
    return value.strip()[:254] if isinstance(value, str) else ""


def iso_timestamp(value):
    try:
        date = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        return date.astimezone(timezone.utc).isoformat() if date.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def display_date(value):
    if not value:
        return "Not available"
    return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M UTC")


def audit_history(user_id):
    if not rag.HOSTED or not valid_user_id(user_id):
        return None
    try:
        with rag.connect() as conn:
            rows = conn.execute(
                """
                SELECT created_at
                FROM auth.audit_log_entries
                WHERE (payload->>'action') = 'login'
                  AND (payload->>'actor_id') = %s
                  AND created_at IS NOT NULL
                ORDER BY created_at DESC
                LIMIT 15
                """,
                (user_id,),
            ).fetchall()
        return [date for (raw,) in rows if (date := iso_timestamp(raw))]
    except Exception:
        # Profile metadata is still available when the audit table is inaccessible.
        return None


def save_sign_in(conn, user_id, latest):
    if latest:
        conn.execute(
            "INSERT INTO docdesk.profile_sign_ins (owner_id, signed_in_at) VALUES (%s, %s) "
            "ON CONFLICT (owner_id, signed_in_at) DO NOTHING",
            (user_id, latest),
        )


def record_sign_in(account):
    if not rag.HOSTED or not account:
        return
    user_id = account.get("id")
    latest = iso_timestamp(account.get("last_sign_in_at"))
    if not valid_user_id(user_id) or not latest:
        return
    try:
        with rag.connect() as conn:
            save_sign_in(conn, user_id, latest)
    except Exception:
        # A sign-in history failure must never block the account session.
        pass


def recorded_history(user_id, latest):
    if not rag.HOSTED or not valid_user_id(user_id):
        return None
    try:
        with rag.connect() as conn:
            # Seed the existing account's newest verified sign-in, never the
            # current page-view time. Repeated profile visits are idempotent.
            save_sign_in(conn, user_id, latest)
            rows = conn.execute(
                "SELECT signed_in_at FROM docdesk.profile_sign_ins "
                "WHERE owner_id = %s ORDER BY signed_in_at DESC LIMIT 15",
                (user_id,),
            ).fetchall()
        return [date for (raw,) in rows if (date := iso_timestamp(raw))]
    except Exception:
        return None


def for_user(account):
    metadata = account.get("user_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    name = next(
        (name for key in ("full_name", "name", "preferred_username")
         if (name := clean_string(metadata.get(key)))),
        None,
    )
    user_id = account.get("id")
    latest = iso_timestamp(account.get("last_sign_in_at"))
    history = recorded_history(user_id, latest)
    if not history:
        audit = audit_history(user_id)
        if audit is not None:
            history = audit
    # The provider's latest successful sign-in is authoritative even if
    # no audit rows were retained (e.g. Log Explorer-only configuration).
    partial = history is None
    if latest and not history:
        history = [latest]
    return {
        "name": name,
        "email": clean_string(account.get("email")) or None,
        "created_at": iso_timestamp(account.get("created_at")),
        "last_sign_in_at": latest,
        "sign_ins": history or [],
        "history_available": not partial,
    }
