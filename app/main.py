from fastapi import FastAPI
import redis.asyncio as redis
import logging
from contextlib import asynccontextmanager
from app.core.redis_config import init_redis_pool,redis_pool
from app.routes.authentication_routes import router as auth_router
from app.routes.company_routes import router as company_router
from app.routes.website_url_routes import router as website_url_router
from app.routes.competitor_routes import router as competitor_router
from app.routes.instagram_routes import router as instagram_router
from app.routes.instagram_compitetors_routes import router as instagram_competitor_router
from app.routes.google_ads_routes import router as google_ads_routes
from app.routes.dashboard_routes import router as dashboard_routes
# Rate Limiting
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.core.limiter import limiter
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import ALLOWED_ORIGINS

#Celery
from app.core.celery_config import celery_app

from app.routes.crawling_progress_routes import router as progress_router
from app.routes.progress_ws_routes import router as progress_ws_router


@asynccontextmanager
async def lifespan(app:FastAPI):
    # Boot up the pool
    init_redis_pool()
    yield
    # Shut down the pool
    if redis_pool:
        await redis_pool.disconnect()

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"https?://([a-z0-9-]+)\.(lvh\.me|yourproduct\.com)(:\d+)?", # added this to allow coming from the origin like lvh.me:8000
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(auth_router,prefix="/api/v1")
app.include_router(company_router, prefix="/api/v1")
app.include_router(website_url_router, prefix="/api/v1")
app.include_router(progress_router, prefix="/api/v1")
app.include_router(progress_ws_router, prefix="/api/v1")
app.include_router(competitor_router,prefix="/api/v1",)
app.include_router(instagram_router, prefix="/api/v1")
app.include_router(instagram_competitor_router,prefix="/api/v1")
app.include_router(google_ads_routes,prefix="/api/v1")
app.include_router(dashboard_routes,prefix="/api/v1")

