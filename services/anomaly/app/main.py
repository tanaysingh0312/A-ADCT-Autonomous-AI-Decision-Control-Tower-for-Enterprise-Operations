"""
Anomaly Detection Service — FastAPI Application
Implements Isolation Forest and streaming anomaly detection with
dependency-aware anomaly signals.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import AnomalyServiceConfig
from shared.schemas import (
    AnomalyState, HealthResponse, StateVector
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .detector import AnomalyDetector
from .dependency_aware import DependencyAwareAnalyzer

config = AnomalyServiceConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None
detector: AnomalyDetector = None
dep_analyzer: DependencyAwareAnalyzer = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, detector, dep_analyzer

    logger.info(f"Starting {config.service_name}")

    broker = create_broker(
        broker_type=config.broker_type.value,
        kafka_servers=config.kafka_bootstrap_servers,
        redis_url=config.redis_url,
    )
    try:
        await broker.connect()
    except Exception as e:
        logger.warning(f"Broker unavailable: {e}")
        from shared.kafka_client import InMemoryBroker
        broker = InMemoryBroker()
        await broker.connect()

    cache = RedisCache(config.redis_url)
    await cache.connect()

    detector = AnomalyDetector(
        contamination=config.contamination,
        n_estimators=config.n_estimators,
        window_size=config.window_size,
        anomaly_threshold=config.anomaly_threshold,
    )
    dep_analyzer = DependencyAwareAnalyzer(
        cache=cache,
        temporal_window=config.temporal_window_seconds,
    )

    # Subscribe to telemetry features
    async def on_telemetry(topic, data):
        try:
            state = StateVector(**data)
            anomaly_state = await detect_from_state(state)
            await broker.publish(Topics.ANOMALY_DETECTED, anomaly_state.model_dump())
        except Exception as e:
            logger.error(f"Auto-detection failed: {e}")

    await broker.subscribe([Topics.TELEMETRY_FEATURES], on_telemetry, group="anomaly")

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Anomaly Detection Service",
    description="Isolation Forest + streaming anomaly detection with dependency awareness",
    version=config.service_version,
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


async def detect_from_state(state: StateVector) -> AnomalyState:
    """Run full anomaly detection pipeline on a state vector."""
    # 1. Detect per-service anomalies
    anomalies = detector.detect(state)

    # 2. Compute dependency-aware signals
    dep_signals = await dep_analyzer.analyze(anomalies, state)

    # 3. Build anomaly state
    anomaly_state = AnomalyState(
        anomalies=anomalies,
        dependency_signals=dep_signals,
        anomaly_count=sum(1 for a in anomalies if a.is_anomalous),
        state_vector_id=state.state_id,
    )

    # Determine overall severity
    if anomaly_state.anomaly_count > 3:
        from shared.schemas import SeverityLevel
        anomaly_state.overall_severity = SeverityLevel.CRITICAL
    elif anomaly_state.anomaly_count > 1:
        from shared.schemas import SeverityLevel
        anomaly_state.overall_severity = SeverityLevel.HIGH
    elif anomaly_state.anomaly_count > 0:
        from shared.schemas import SeverityLevel
        anomaly_state.overall_severity = SeverityLevel.MEDIUM

    # Cache for downstream services
    await cache.set("anomaly:current", anomaly_state.model_dump(), ttl=120)

    return anomaly_state


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        service=config.service_name,
        status="healthy",
        version=config.service_version,
        uptime_seconds=time.time() - start_time,
    )


@app.post("/v1/anomaly/detect", response_model=AnomalyState)
async def detect_anomalies(state: StateVector):
    """Run anomaly detection on provided state vector."""
    try:
        return await detect_from_state(state)
    except Exception as e:
        logger.error(f"Detection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/anomaly/status", response_model=AnomalyState)
async def get_anomaly_status():
    """Get current anomaly state."""
    cached = await cache.get("anomaly:current")
    if cached:
        return AnomalyState(**cached)
    return AnomalyState()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
