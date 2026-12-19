"""Owner preview on localhost; managed email and Google accounts when configured."""
import os
from html import escape
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import accounts, auth, handbook, profiles, rag

STATIC = Path(__file__).parent / "static"
APP_TOKEN = "dd_account"
RESET_TOKEN = "dd_recovery"
PKCE = "dd_google_flow"
app = FastAPI(title="DocDesk", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "*.vercel.app"])
app.mount("/assets", StaticFiles(directory=STATIC), name="assets")

@app.middleware("http")
async def protect(request: Request, call_next):
    gateway_token = rag.gateway_token.set(request.headers.get("x-vercel-oidc-token") if rag.HOSTED else None)
    try:
        response = await call_next(request)
    finally:
        rag.gateway_token.reset(gateway_token)
    for k,v in {
        "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer",
        "Cache-Control":"no-store", "X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    }.items():
        response.headers[k]=v
    return response

def same_origin(request):
    expected = accounts.app_origin() if accounts.enabled() else (
        ("https" if rag.HOSTED else request.url.scheme) + "://" + request.url.netloc)
    if request.headers.get("origin") != expected:
        raise HTTPException(403, "Open this page directly and try again.")

def confirmed_account(user):
    return isinstance(user, dict) and user.get("id") and user.get("email_confirmed_at")


def verified_account(token):
    try:
        user = accounts.call("/user", token=token, method="GET")
        return user if confirmed_account(user) else None
    except accounts.ProviderError:
        return None


def get_account(request: Request):
    token = request.cookies.get(APP_TOKEN)
    return verified_account(token) if token and accounts.enabled() else None


def record_login(exchange, token):
    if not rag.HOSTED:
        return
    # This user object is returned by the successful Supabase token exchange,
    # not by the browser. /user is the verified fallback for lean responses.
    user = exchange.get("user")
    if not confirmed_account(user) or not profiles.iso_timestamp(user.get("last_sign_in_at")):
        user = verified_account(token)
    profiles.record_sign_in(user)

def get_user(request: Request):
    if accounts.enabled():
        account = get_account(request)
        return str(account["id"]) if account else None
    return "owner" if not rag.HOSTED and auth.valid(request.cookies.get(auth.COOKIE)) else None


def signed_in(request: Request):
    user = get_user(request)
    if not user:
        raise HTTPException(401, "Sign in to use DocDesk.")
    return user

def account_configured():
    if not accounts.enabled():
        raise HTTPException(503, "Online accounts aren't connected yet. The Mac preview uses your existing owner sign-in.")

def cookie(r, name, token, ttl, *, samesite="lax"):
    r.set_cookie(name, token, max_age=ttl, httponly=True,
                 secure=rag.HOSTED or accounts.app_origin().startswith("https://"),
                 samesite=samesite, path="/")
    return r

def remove_cookie(r, name):
    r.delete_cookie(name,path="/")
    return r

class Login(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)

class Email(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

class Signup(Email):
    password: str = Field(min_length=12, max_length=72)

class Verify(Email):
    code: str = Field(pattern=r"^[0-9]{6,8}$")

class NewPassword(BaseModel):
    password: str = Field(min_length=12, max_length=72)

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    retrieval_only: bool = False

def template_text(name):
    return (STATIC.parent / "templates" / name).read_text(encoding="utf-8")


def profile_fields(replacements):
    return profiles.PROFILE_PLACEHOLDERS.sub(
        lambda item: replacements.get(item.group(1), ""), template_text("profile-fields.html")
    )


def workspace_page(name, account=None):
    if name == "login.html":
        return FileResponse(STATIC.parent / "templates" / name)
    scope = profiles.history_scope(account.get("id")) if account else ""
    dialog = template_text("profile-dialog.html").replace(
        "@@PROFILE_FIELDS@@", profile_fields({"PROFILE_FIELDS_STATE": " hidden"}), 1
    )
    return HTMLResponse(template_text(name)
        .replace("<body>", f'<body data-history-scope="{scope}">', 1)
        .replace("@@PROFILE_DIALOG@@", dialog, 1))


@app.get("/")
def home(request: Request):
    account = get_account(request)
    allowed = account or (not accounts.enabled() and get_user(request))
    return workspace_page("workspace.html" if allowed else "login.html", account)

@app.get("/handbook")
def handbook_page(request: Request):
    account = get_account(request)
    if not account and (accounts.enabled() or not get_user(request)):
        return RedirectResponse("/", status_code=303)
    return workspace_page("index.html", account)

@app.get("/profile")
def profile_page(request: Request):
    account = get_account(request)
    if not account:
        if not accounts.enabled() and get_user(request) == "owner":
            return HTMLResponse(
                '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Profile | DocDesk</title>'
                '<link rel="stylesheet" href="/assets/app.css"></head><body><main><section class="intro">'
                '<h1>Profile</h1><p>This offline owner preview does not have a managed account or sign-in history.</p>'
                '<p><a href="/">Back to workspace</a></p></section></main></body></html>'
            )
        return RedirectResponse("/", status_code=303)
    profile = profiles.for_user(account)
    date_items = "".join(
        f'<li><time datetime="{escape(stamp, quote=True)}">{escape(profiles.display_date(stamp))}</time></li>'
        for stamp in profile["sign_ins"]
    )
    if date_items:
        history = '<ol class="profile-history">' + date_items + '</ol>'
        if not profile["history_available"]:
            history += '<p class="muted">Older sign-in history is unavailable right now.</p>'
    elif profile["history_available"]:
        history = '<p class="muted">No sign-ins have been recorded yet.</p>'
    else:
        history = '<p class="muted">Sign-in history is unavailable right now.</p>'
    replacements = {
        "ACCOUNT_NAME": escape(profile["name"] or "Not provided by your sign-in provider"),
        "ACCOUNT_EMAIL": escape(profile["email"] or "Not provided by your sign-in provider"),
        "ACCOUNT_CREATED": escape(profiles.display_date(profile["created_at"])),
        "ACCOUNT_LAST_SIGN_IN": escape(profiles.display_date(profile["last_sign_in_at"])),
        "ACCOUNT_HISTORY": history,
        "ACCOUNT_HISTORY_SCOPE": profiles.history_scope(account.get("id")),
    }
    template = template_text("profile.html")
    # Fill the full template once so account metadata can never become a template token.
    template = template.replace("@@PROFILE_FIELDS@@", template_text("profile-fields.html"), 1)
    replacements["PROFILE_FIELDS_STATE"] = ""
    return HTMLResponse(profiles.PROFILE_PLACEHOLDERS.sub(lambda item: replacements[item.group(1)], template))

@app.get("/api/profile")
def profile_api(request: Request):
    account = get_account(request)
    if not account:
        raise HTTPException(401, "Sign in to view your profile.")
    return {**profiles.for_user(account), "history_scope": profiles.history_scope(account.get("id"))}

@app.get("/privacy")
def privacy():
    return FileResponse(STATIC.parent / "templates" / "privacy.html")

@app.get("/demo-terms")
def demo_terms():
    return FileResponse(STATIC.parent / "templates" / "demo-terms.html")

@app.get("/api/account-options")
def account_options():
    return {"mode":"accounts" if accounts.enabled() else "local_owner", "local_test":accounts.local_test()}

@app.post("/api/login")
def login(body: Login, request: Request):
    same_origin(request)
    if accounts.enabled():
        try:
            exchange = accounts.call("/token?grant_type=password",
                {"email":body.name.strip(), "password":body.password})
            token, ttl = accounts.access(exchange)
            record_login(exchange, token)
            return cookie(JSONResponse({"ok":True}), APP_TOKEN, token, ttl)
        except accounts.ProviderError as e:
            if e.status >= 500:
                raise HTTPException(503, "Sign-in is temporarily unavailable.")
            if e.status == 429:
                raise HTTPException(429, "Too many attempts. Try again later.")
            raise HTTPException(401, "Check your email and password, and confirm your email first.")
    if rag.HOSTED or not auth.config():
        raise HTTPException(503, "Online accounts have not been configured.")
    ip = request.client.host if request.client else "unknown"
    try:
        allowed = auth.reserve_login(ip)
    except Exception:
        raise HTTPException(503, "Sign-in is temporarily unavailable.")
    if not allowed:
        raise HTTPException(429, "Too many attempts. Wait ten minutes and try again.")
    if not auth.check(body.name.strip(),body.password):
        raise HTTPException(401,"Username or password is incorrect.")
    return cookie(JSONResponse({"ok":True}), auth.COOKIE, auth.sign(), auth.MAX_AGE, samesite="strict")

@app.post("/api/signup")
def signup(body: Signup, request: Request):
    same_origin(request)
    account_configured()
    try:
        # Deliberately ignore any token. The user must confirm email before app login.
        accounts.call("/signup", {"email":body.email, "password":body.password})
    except accounts.ProviderError as e:
        if e.status == 429:
            raise HTTPException(429, "Please wait before requesting another code.")
        if e.status >= 500:
            raise HTTPException(503, "Account creation is temporarily unavailable.")
        # Don't disclose whether the email already has an account.
    return {"ok":True}

@app.post("/api/signup/confirm")
def confirm_signup(body: Verify, request: Request):
    same_origin(request)
    account_configured()
    try:
        accounts.call("/verify", {"type":"email","email":body.email,"token":body.code})
    except accounts.ProviderError:
        raise HTTPException(400, "That code is invalid or expired.")
    return {"ok":True}

@app.post("/api/recover")
def recover(body: Email, request: Request):
    same_origin(request)
    account_configured()
    try:
        accounts.call("/recover", {"email":body.email})
    except accounts.ProviderError as e:
        if e.status >= 500:
            raise HTTPException(503, "Password recovery is temporarily unavailable.")
        # Same result for unknown addresses, invalid targets, and provider throttling.
    return {"ok":True}

@app.post("/api/recover/confirm")
def confirm_recovery(body: Verify, request: Request):
    same_origin(request)
    account_configured()
    try:
        token, ttl = accounts.access(accounts.call("/verify",
            {"type":"recovery","email":body.email,"token":body.code}))
    except accounts.ProviderError:
        raise HTTPException(400, "That code is invalid or expired.")
    return cookie(JSONResponse({"ok":True}), RESET_TOKEN, token, min(ttl, 600), samesite="strict")

@app.post("/api/recover/password")
def change_password(body: NewPassword, request: Request):
    same_origin(request)
    account_configured()
    token = request.cookies.get(RESET_TOKEN)
    if not token:
        raise HTTPException(401, "Request a new password reset code first.")
    try:
        accounts.call("/user", {"password":body.password}, token=token, method="PUT")
    except accounts.ProviderError:
        raise HTTPException(400, "The password could not be updated. Request a fresh reset code or use a different password.")
    try:
        accounts.call("/logout?scope=global", token=token)
    except accounts.ProviderError:
        pass
    r = JSONResponse({"ok":True})
    for name in (RESET_TOKEN, APP_TOKEN, auth.COOKIE):
        remove_cookie(r, name)
    return r

@app.post("/api/google")
def google_start(request: Request):
    same_origin(request)
    account_configured()
    if accounts.local_test():
        raise HTTPException(503,"Test accounts and email are local. Google sign-in requires the hosted configuration.")
    url, verifier = accounts.google()
    return cookie(JSONResponse({"url":url}), PKCE, verifier, 600)

@app.get("/auth/google/callback")
def google_callback(request: Request, code: str = ""):
    failed = RedirectResponse("/?auth=google-error", status_code=303)
    verifier = request.cookies.get(PKCE)
    if not (accounts.enabled() and verifier and 0 < len(code) <= 256 and 43 <= len(verifier) <= 128):
        return remove_cookie(failed, PKCE)
    try:
        exchange = accounts.call("/token?grant_type=pkce", {
            "auth_code":code, "code_verifier":verifier})
        token, ttl = accounts.access(exchange)
    except accounts.ProviderError:
        return remove_cookie(failed, PKCE)
    record_login(exchange, token)
    r = cookie(RedirectResponse("/",status_code=303), APP_TOKEN, token, ttl)
    return remove_cookie(r, PKCE)

@app.post("/api/logout")
def logout(request: Request):
    same_origin(request)
    token = request.cookies.get(APP_TOKEN)
    if accounts.enabled() and token:
        try:
            accounts.call("/logout?scope=local", token=token)
        except accounts.ProviderError:
            pass
    r = JSONResponse({"ok":True})
    for name in (APP_TOKEN, RESET_TOKEN, auth.COOKIE, PKCE):
        remove_cookie(r, name)
    return r

@app.get("/api/sources",dependencies=[Depends(signed_in)])
def sources():
    return {"sources": rag.MANUAL, "sample_questions_only": False, "private_handbook_search": rag.GEMINI}

@app.post("/api/ask")
def ask(body: Question, request: Request, user: str = Depends(signed_in)):
    same_origin(request)
    q = body.question.strip()
    if not q:
        raise HTTPException(422, "Type a question first.")
    if rag.GEMINI and q not in rag.DEMO_QUESTIONS:
        return handbook.ask(q, rag.MANUAL, retrieval_only=body.retrieval_only)
    try:
        if rag.HOSTED and not rag.reserve_usage(user):
            raise HTTPException(429, "DocDesk has reached its daily question limit.")
        result = rag.ask(q, with_answer=not (
            body.retrieval_only or os.environ.get("DOCDESK_RETRIEVAL_ONLY") == "1"
        ))
        return dict(result, mode="gemini_sample" if rag.GEMINI else "local_model")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "The document search or model is temporarily unavailable.")
