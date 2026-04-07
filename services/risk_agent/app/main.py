"""
Risk Agent — Bayesian Belief Network for Failure Prediction
Predicts P(failure | state, action) using Bayesian inference.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import RiskAgentConfig
from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, HealthResponse, StateVector
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .bayesian_net import BayesianRiskNetwork

config = RiskAgentConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None
risk_network: BayesianRiskNetwork = None


class RiskRequest(BaseModel):
    state_vector: StateVector
    anomaly_state: Optional[AnomalyState] = None
    proposed_action: Optional[ActionType] = None
    target_service: Optional[str] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, risk_network

    logger.info(f"Starting {config.service_name}")

    broker = create_broker(
        broker_type=config.broker_type.value,
        kafka_servers=config.kafka_bootstrap_servers,
        redis_url=config.redis_url,
    )
    try:
        await broker.connect()
    except Exception:
        from shared.kafka_client import InMemoryBroker
        broker = InMemoryBroker()
        await broker.connect()

    cache = RedisCache(config.redis_url)
    await cache.connect()

    risk_network = BayesianRiskNetwork(
        failure_threshold=config.failure_threshold,
        sla_breach_threshold=config.sla_breach_threshold,
        max_cascade_depth=config.max_cascade_depth,
    )

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Risk Agent",
    description="Bayesian Belief Network for failure prediction",
    version=config.service_version,
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        service=config.service_name,
        status="healthy",
        version=config.service_version,
        uptime_seconds=time.time() - start_time,
    )


@app.post("/v1/risk/evaluate", response_model=AgentOutput)
async def evaluate_risk(request: RiskRequest):
    """Evaluate risk for the current state and optional proposed action."""
    try:
        result = await risk_network.evaluate(
            state_vector=request.state_vector,
            anomaly_state=request.anomaly_state,
            proposed_action=request.proposed_action,
            target_service=request.target_service,
            dep_graph=await cache.get("graph:dependencies"),
        )
        await broker.publish(Topics.AGENT_RISK, result.model_dump())
        return result
    except Exception as e:
        logger.error(f"Risk evaluation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
