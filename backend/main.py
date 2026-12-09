"""FastAPI application entrypoint with startup seeding, rate limiting, and error handling."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import os
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api import admin_routes, auth_routes, chat_routes, customer_routes
from backend.config import settings
from backend.database import Base, SessionLocal, engine
from sqlalchemy import inspect, text
from backend.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    columns = [column["name"] for column in inspector.get_columns("customers")]

    if "password_hash" not in columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE customers ADD COLUMN password_hash VARCHAR(255)")
            )
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="VoltKart ShopAssist API",
    version="1.0.0",
    description="AI Customer Support & Sales Agent with strict DB grounding, ownership checks, and human escalation.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Sliding-window rate limiter per client IP
_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/chat"):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait a moment before sending another message."},
            )
        bucket.append(now)
    return await call_next(request)


@app.exception_handler(Exception)
async def safe_global_exception_handler(_request: Request, _exc: Exception):
    """Never expose raw stack traces to clients."""
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal error occurred. Please contact VoltKart support."},
    )


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "VoltKart ShopAssist",
        "llm_mode": "mock_fallback" if settings.use_mock_llm else f"gemini:{settings.gemini_model}",
    }


app.include_router(auth_routes.router)
app.include_router(customer_routes.router)
app.include_router(chat_routes.router)
app.include_router(admin_routes.router)

# Serve built frontend in production / single-command mode if dist exists
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):
    assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "API route not found"})
        target = os.path.join(FRONTEND_DIST, full_path)
        if full_path and os.path.isfile(target):
            return FileResponse(target)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
