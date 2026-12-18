"""Generate configuration for one owner on a trusted private terminal."""
from getpass import getpass
from secrets import token_urlsafe
from docdesk.auth import password_hash

if __name__ == "__main__":
    p = getpass("Owner password (at least 16 characters): ")
    if len(p) < 16 or len(p) > 256 or getpass("Repeat password: ") != p:
        raise SystemExit("The passwords did not match or were outside the length limits.")
    print("DOCDESK_PASSWORD_HASH=" + password_hash(p))
    print("DOCDESK_SESSION_KEY=" + token_urlsafe(48))
