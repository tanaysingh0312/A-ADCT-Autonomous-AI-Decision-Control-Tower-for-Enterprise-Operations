"""
Telemetry Service — FastAPI Application
Ingests OpenTelemetry-compatible logs, metrics, and traces.
Constructs state vectors S_t for downstream consumption.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import TelemetryServiceConfig
from shared.schemas import (
    HealthResponse, LogBatch, MetricsBatch, StateVector, TraceBatch, BusinessMetricsBatch
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .feature_engineering import FeatureEngineer
from .ingestion import TelemetryIngestion

config = TelemetryServiceConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

# Global instances
broker = None
cache = None
ingestion: TelemetryIngestion = None
feature_engineer: FeatureEngineer = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    global broker, cache, ingestion, feature_engineer

    logger.info(f"Starting {config.service_name} v{config.service_version}")

    # Init broker
    broker = create_broker(
        broker_type=config.broker_type.value,
        kafka_servers=config.kafka_bootstrap_servers,
        redis_url=config.redis_url,
    )
    try:
        await broker.connect()
    except Exception as e:
        logger.warning(f"Broker connection failed, using in-memory: {e}")
        from shared.kafka_client import InMemoryBroker
        broker = InMemoryBroker()
        await broker.connect()

    # Init cache
    cache = RedisCache(config.redis_url)
    await cache.connect()

    # Init components
    ingestion = TelemetryIngestion(cache=cache)
    feature_engineer = FeatureEngineer(
        cache=cache,
        window_sizes=config.window_sizes,
    )

    # Background task for automatic state publishing (Full Autonomy Bridge)
    async def publish_state_loop():
        logger.info("Starting automatic state publishing loop...")
        while True:
            try:
                state = await feature_engineer.build_state_vector()
                await broker.publish(Topics.TELEMETRY_FEATURES, state.model_dump())
            except Exception as e:
                logger.error(f"Failed to publish state in background: {e}")
            await asyncio.sleep(5)

    asyncio.create_task(publish_state_loop())

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    # Shutdown
    await broker.disconnect()
    await cache.disconnect()
    logger.info(f"{config.service_name} shutdown complete")


app = FastAPI(
    title="A-ADCT Telemetry Service",
    description="Ingests infrastructure telemetry and constructs state vectors",
    version=config.service_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Routes ─────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        service=config.service_name,
        status="healthy",
        version=config.service_version,
        uptime_seconds=time.time() - start_time,
    )


@app.post("/v1/telemetry/metrics")
async def ingest_metrics(batch: MetricsBatch):
    """Ingest a batch of service metrics."""
    try:
        count = await ingestion.ingest_metrics(batch)
        # Publish to broker
        await broker.publish(Topics.TELEMETRY_RAW, {
            "type": "metrics",
            "count": count,
            "source": batch.source,
        })
        return {"status": "accepted", "metrics_ingested": count}
    except Exception as e:
        logger.error(f"Metrics ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/telemetry/logs")
async def ingest_logs(batch: LogBatch):
    """Ingest a batch of log entries."""
    try:
        count = await ingestion.ingest_logs(batch)
        return {"status": "accepted", "logs_ingested": count}
    except Exception as e:
        logger.error(f"Log ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/telemetry/traces")
async def ingest_traces(batch: TraceBatch):
    """Ingest a batch of trace spans."""
    try:
        count = await ingestion.ingest_traces(batch)
        return {"status": "accepted", "spans_ingested": count}
    except Exception as e:
        logger.error(f"Trace ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/telemetry/business")
async def ingest_business(batch: BusinessMetricsBatch):
    """Ingest live business performance metrics."""
    try:
        await cache.set("business:latest", batch.model_dump())
        return {"status": "accepted"}
    except Exception as e:
        logger.error(f"Business ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/telemetry/state", response_model=StateVector)
async def get_state_vector():
    """Get the current aggregated state vector S_t."""
    try:
        state = await feature_engineer.build_state_vector()
        # Publish features
        await broker.publish(Topics.TELEMETRY_FEATURES, state.model_dump())
        return state
    except Exception as e:
        logger.error(f"State vector construction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/telemetry/services")
async def list_services():
    """List all monitored services."""
    services = await ingestion.get_monitored_services()
    return {"services": services, "count": len(services)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
