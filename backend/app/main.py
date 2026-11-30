import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.search import router as search_router
from app.demo.source import LIVE_WARNING, demo_mode

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not demo_mode():
        logger.warning(LIVE_WARNING)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="TenderHack Price Search",
    description="Price search on public pages: honest client, robots.txt respected, refusals accepted.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search_router, prefix="/api")
app.include_router(health_router, prefix="/api")


@app.get("/")
async def root():
    return {"status": "ok", "service": "TenderHack Price Search API"}

