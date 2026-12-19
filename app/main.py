"""ASGI application composition, lifespan, and browser security headers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import router
from .config import ALLOWED_HOSTS, DEMO_DEPLOYMENT, ROOT
from .database import init_db


@asynccontextmanager
async def lifespan(app):
    init_db()
    if DEMO_DEPLOYMENT:
        from .api import load_demo

        load_demo()
    yield


app = FastAPI(
    title="RepoAtlas",
    version="1.0.0",
    description="Source-grounded codebase intelligence",
    redoc_url=None,
    lifespan=lifespan,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"] if DEMO_DEPLOYMENT else ALLOWED_HOSTS)
app.include_router(router)


@app.middleware("http")
async def protect_local_app(request: Request, call_next):
    # Local single-user application. Block cross-origin browser mutations.
    origin = request.headers.get("origin")
    if (
        origin
        and origin != str(request.base_url).rstrip("/")
        and not (DEMO_DEPLOYMENT and origin == f"https://{request.headers.get('host')}")
    ):
        return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    )
    if request.url.path in {"/docs", "/docs/oauth2-redirect"}:
        # FastAPI's Swagger UI loads its viewer assets from jsDelivr.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
    return response


@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
