"""FastAPI application entry point for the ADAS L3+ simulator backend.

Wires configuration, the scenario catalogue and the simulation session together,
mounts the REST + WebSocket routes and manages the async simulation loop over
the application lifespan.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import build_router
from .api.session import SimulationSession
from .core.config import load_config
from .scenarios.loader import ScenarioCatalogue

logging.basicConfig(
    level=os.environ.get("ADAS_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("adas.main")

# Resolve the scenarios directory (repo-level ``scenarios/`` by default).
_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCENARIO_DIR = os.environ.get(
    "ADAS_SCENARIO_DIR",
    os.path.normpath(os.path.join(_HERE, "..", "..", "scenarios")),
)

config = load_config()
catalogue = ScenarioCatalogue(DEFAULT_SCENARIO_DIR)
catalogue.load_all()
logger.info("Loaded %d scenarios from %s", len(catalogue.scenarios), DEFAULT_SCENARIO_DIR)
session = SimulationSession(config, catalogue)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the simulation loop on startup and stop it on shutdown."""

    await session.start_loop()
    logger.info("Simulation loop started")
    yield
    await session.stop_loop()
    logger.info("Simulation loop stopped")


app = FastAPI(
    title="ADAS L3+ Simulator",
    description=(
        "Software simulation & prototyping platform for demonstrating and "
        "testing ADAS Level 3+ driving functions. NOT for controlling a real "
        "vehicle."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ADAS_CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(build_router(session))


@app.get("/")
async def root() -> dict:
    return {
        "name": "ADAS L3+ Simulator API",
        "docs": "/docs",
        "websocket": "/ws",
        "disclaimer": "Simulation only — not a certified safety product.",
    }
