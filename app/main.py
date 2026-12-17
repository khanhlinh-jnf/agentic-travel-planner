"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router as trips_router
from app.config import settings
from app.services import database
from app.services.llm import close_llm_clients
from app.services.model_pipeline import close_cache_services
from app.services.observability import langfuse_client
from app.services.public_demo import PublicDemoMiddleware
from app.services.trip_models import available_models, default_model, provider_for

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(app):
    from app.graph import travel_graph

    previous = travel_graph.checkpointer
    async with database.database_runtime() as saver:
        if saver is not None:
            travel_graph.checkpointer = saver
        try:
            yield
        finally:
            travel_graph.checkpointer = previous
    await asyncio.to_thread(close_cache_services)
    await asyncio.to_thread(close_llm_clients)
    client = langfuse_client()
    if client:
        try:
            await asyncio.to_thread(client.flush)
        except Exception as exc:
            logging.getLogger("travel.telemetry").warning(
                "langfuse_flush_failed error_type=%s", type(exc).__name__
            )

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Swarm travel planner with LangGraph, HITL "
        "and Google Flights/Hotels/Maps via SerpApi MCP."
    ),
    lifespan=lifespan,
)
app.add_middleware(
    PublicDemoMiddleware,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(trips_router)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/capabilities", tags=["system"])
async def capabilities() -> dict[str, str | list[str]]:
    """Non-secret mode information for honest frontend source labels."""
    models = available_models(settings)
    model = default_model(settings)
    key_present = model in models
    return {
        "llm_mode": "mock" if settings.use_mock_llm else "live" if key_present else "unconfigured",
        "llm_provider": provider_for(model),
        "llm_model": model,
        "available_models": models,
        "openai_gateway": getattr(settings, "openai_gateway", "OpenAI"),
        "travel_data_mode": "mock" if settings.use_mock_travel_data else "live_with_fallback",
        "hotel_provider": "serpapi_google_hotels",
        "trip_persistence": "postgres" if database.enabled() else "memory",
    }
