import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from config import settings
from database import AsyncSessionLocal, engine
from routers import analyze
from routers.alerts import router as alerts_router
from routers.coach import router as coach_router
from routers.impact import router as impact_router
from routers.news import router as news_router
from routers.portfolio import router as portfolio_router
from routers.social import router as social_router
from services.news_ingestion import run_scheduled_ingestion
from services.social import process_social_signals

logger = logging.getLogger(__name__)


async def _run_social_ingestion(interval_minutes: int = 15) -> None:
    """Background task: run social signal processing on a fixed interval."""
    logger.info(f"Social ingestion started (interval={interval_minutes}min)")
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await process_social_signals(db)
        except asyncio.CancelledError:
            logger.info("Social ingestion task cancelled — shutting down")
            raise
        except Exception as exc:
            logger.error(f"Social ingestion cycle error: {exc}")
        await asyncio.sleep(interval_minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Verify database connection pool on startup
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))

    # Start background news ingestion (RSS always available; NewsAPI when key is set)
    ingestion_task = asyncio.create_task(run_scheduled_ingestion(interval_minutes=30))

    # Start social ingestion only when a bearer token is configured
    social_task = None
    if settings.TWITTER_BEARER_TOKEN:
        social_task = asyncio.create_task(_run_social_ingestion(interval_minutes=15))
        logger.info("Twitter/X social ingestion background task started")
    else:
        logger.info("TWITTER_BEARER_TOKEN not set — social ingestion disabled")

    yield

    ingestion_task.cancel()
    try:
        await ingestion_task
    except asyncio.CancelledError:
        pass

    if social_task is not None:
        social_task.cancel()
        try:
            await social_task
        except asyncio.CancelledError:
            pass

    await engine.dispose()


app = FastAPI(title="Intelitrade API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze.router)
app.include_router(news_router)
app.include_router(social_router)
app.include_router(portfolio_router)
app.include_router(impact_router)
app.include_router(alerts_router, prefix="/alerts", tags=["alerts"])
app.include_router(coach_router, prefix="/coach", tags=["coach"])


@app.get("/health")
async def health():
    return {"status": "ok"}
