"""Supabase Auth integration. Tokens are stored in HTTP-only cookies by the web layer."""
import base64
import hashlib
import json
import os
import re
import secrets
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class ProviderError(Exception):
    def __init__(self, status=503):
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def provider_url():
    return (os.getenv("DOCDESK_SUPABASE_URL") or os.getenv("SUPABASE_URL") or "").rstrip("/")


def publishable_key():
    return os.getenv("DOCDESK_SUPABASE_KEY") or os.getenv("SUPABASE_PUBLISHABLE_KEY") or ""


def app_origin():
    explicit = os.getenv("DOCDESK_ORIGIN", "").rstrip("/")
    alias = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "")
    if explicit:
        return explicit
    return "https://" + alias if re.fullmatch(r"[a-z0-9-]+\.vercel\.app", alias) else ""


def enabled():
    root, key, origin = provider_url(), publishable_key(), app_origin()
    localhost = local_test() and root == "http://127.0.0.1:54329"
    if not ((localhost or re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", root)) and key and origin):
        return False
    parsed = urlsplit(origin)
    return (parsed.scheme == "https" or
            (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"))) and (
            bool(parsed.netloc) and not (parsed.username or parsed.path or parsed.query or parsed.fragment))


def local_test():
    return (os.getenv("DOCDESK_LOCAL_AUTH_TEST") == "1" and os.getenv("DOCDESK_HOSTED") != "1"
            and not os.getenv("VERCEL"))


def base():
    root = provider_url()
    return root if local_test() and root == "http://127.0.0.1:54329" else root + "/auth/v1"


def call(path, body=None, *, token=None, method="POST"):
    if not enabled():
        raise ProviderError()
    headers = {"apikey": publishable_key(), "Content-Type":"application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(base()+path, None if body is None else json.dumps(body).encode(), headers, method=method)
    try:
        with build_opener(NoRedirect()).open(req, timeout=10) as res:
            data = res.read(65536)
            return json.loads(data) if data else {}
    except HTTPError as e:
        raise ProviderError(e.code) from None
    except (URLError, TimeoutError, ValueError):
        raise ProviderError() from None


def google():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    url = base() + "/authorize?" + urlencode({
        "provider":"google", "redirect_to":app_origin() + "/auth/google/callback",
        "code_challenge":challenge, "code_challenge_method":"s256",
    })
    return url, verifier


def access(result):
    token = result.get("access_token")
    try:
        seconds = min(3600, int(result.get("expires_in", 3600)))
    except (ValueError, TypeError):
        raise ProviderError() from None
    if not isinstance(token, str) or not 20 <= len(token) <= 3500 or not re.fullmatch(r"[A-Za-z0-9._-]+",token) or seconds < 1:
        raise ProviderError()
    return token, seconds
