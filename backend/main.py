import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from database import engine
from routers import analyze
from routers.news import router as news_router
from services.news_ingestion import run_scheduled_ingestion


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Verify database connection pool on startup
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))

    # Start background news ingestion (RSS always available; NewsAPI when key is set)
    ingestion_task = asyncio.create_task(run_scheduled_ingestion(interval_minutes=30))

    yield

    ingestion_task.cancel()
    try:
        await ingestion_task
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


@app.get("/health")
async def health():
    return {"status": "ok"}
