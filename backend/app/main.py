"""
Livro Football Intelligence Platform — FastAPI application entry point.
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram, make_asgi_app
import time

from app.core.config import settings
from app.core.logging import setup_logging, logger
from app.db.database import create_all_tables
from app.api.routes import matches, alerts, auth, admin, websocket
from app.services.websocket_manager import RedisPubSubBridge, manager


# Prometheus metrics
REQUEST_COUNT = Counter("livro_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_LATENCY = Histogram("livro_request_duration_seconds", "Request duration", ["endpoint"])

_pubsub_bridge: RedisPubSubBridge = None
_pubsub_task: asyncio.Task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("livro_starting", version=settings.APP_VERSION, env=settings.ENVIRONMENT)

    # Create DB tables
    await create_all_tables()
    logger.info("database_ready")

    # Start Redis pub/sub bridge (WebSocket broadcaster)
    global _pubsub_bridge, _pubsub_task
    _pubsub_bridge = RedisPubSubBridge(manager)
    _pubsub_task = asyncio.create_task(_pubsub_bridge.start())
    logger.info("pubsub_bridge_started")

    yield

    # Cleanup
    if _pubsub_bridge:
        _pubsub_bridge.stop()
    if _pubsub_task:
        _pubsub_task.cancel()
    logger.info("livro_shutdown")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered live football betting intelligence platform",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging + metrics middleware
@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration = time.perf_counter() - start
    path = request.url.path
    REQUEST_COUNT.labels(request.method, path, response.status_code).inc()
    REQUEST_LATENCY.labels(path).observe(duration)
    logger.debug("http_request", method=request.method, path=path, status=response.status_code, duration_ms=round(duration * 1000, 1))
    return response


# Rate limiting middleware (simple in-memory; use Redis for distributed)
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    from app.db.redis_client import get_redis, RedisCache
    client_ip = request.client.host if request.client else "unknown"
    redis = await get_redis()
    cache = RedisCache(redis)
    count = await cache.incr_rate(f"rl:{client_ip}", window=60)
    if count > 300:  # 300 req/min per IP
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)


# Routes
app.include_router(auth.router, prefix="/v1")
app.include_router(matches.router, prefix="/v1")
app.include_router(alerts.router, prefix="/v1")
app.include_router(admin.router, prefix="/v1")
app.include_router(websocket.router)

# Prometheus metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)


@app.get("/")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "operational",
    }


@app.get("/health")
async def health():
    return {"status": "ok"}
