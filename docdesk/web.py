"""DocDesk web entry point. The workspace and both data routes require sign-in."""
import os
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from . import auth, rag

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="DocDesk", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "*.vercel.app"])
app.mount("/assets", StaticFiles(directory=STATIC), name="assets")

@app.middleware("http")
async def protect(request: Request, call_next):
    response = await call_next(request)
    for k,v in {
        "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer",
        "Cache-Control":"no-store", "X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    }.items():
        response.headers[k]=v
    return response

def same_origin(request):
    origin = request.headers.get("origin")
    scheme = "https" if rag.HOSTED else request.url.scheme
    if origin != scheme + "://" + request.url.netloc:
        raise HTTPException(403, "Open this page directly and try again.")

def signed_in(request: Request):
    if not auth.valid(request.cookies.get(auth.COOKIE)):
        raise HTTPException(401, "Sign in to use DocDesk.")

class Login(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    retrieval_only: bool = False

@app.get("/")
def home(request: Request):
    return FileResponse(STATIC.parent / "templates" / ("index.html" if auth.valid(request.cookies.get(auth.COOKIE)) else "login.html"))

@app.post("/api/login")
def login(body: Login, request: Request):
    same_origin(request)
    if not auth.config():
        raise HTTPException(503, "Owner sign-in is not configured.")
    ip = request.client.host if request.client else "unknown"
    if rag.HOSTED:
        forwarded = request.headers.get("x-vercel-forwarded-for")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
    try:
        allowed = auth.reserve_login(ip)
    except Exception:
        raise HTTPException(503, "Sign-in is temporarily unavailable.")
    if not allowed:
        raise HTTPException(429, "Too many attempts. Wait ten minutes and try again.")
    if not auth.check(body.name.strip(),body.password):
        raise HTTPException(401,"Username or password is incorrect.")
    r = JSONResponse({"ok":True})
    r.set_cookie(auth.COOKIE, auth.sign(), max_age=auth.MAX_AGE, httponly=True,
                 secure=rag.HOSTED, samesite="strict", path="/")
    return r

@app.post("/api/logout")
def logout(request: Request):
    same_origin(request)
    r = JSONResponse({"ok":True})
    r.delete_cookie(auth.COOKIE,path="/",secure=rag.HOSTED,httponly=True,samesite="strict")
    return r

@app.get("/api/sources",dependencies=[Depends(signed_in)])
def sources():
    return {"sources": rag.MANUAL}

@app.post("/api/ask",dependencies=[Depends(signed_in)])
def ask(body: Question, request: Request):
    same_origin(request)
    q = body.question.strip()
    if not q:
        raise HTTPException(422, "Type a question first.")
    try:
        return rag.ask(q, with_answer=not (
            body.retrieval_only or os.environ.get("DOCDESK_RETRIEVAL_ONLY") == "1"
        ))
    except Exception:
        raise HTTPException(503, "The document search or model is temporarily unavailable.")
