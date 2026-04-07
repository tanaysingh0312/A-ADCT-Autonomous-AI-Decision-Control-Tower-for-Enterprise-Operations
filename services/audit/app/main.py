"""
Audit Service — Complete Decision Audit Trail
Records every decision cycle with cryptographic integrity hashing.
Queryable for compliance reporting and post-incident analysis.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import AuditServiceConfig
from shared.schemas import DecisionRecord, DecisionStatus, HealthResponse
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

config = AuditServiceConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None


class AuditStore:
    """
    In-memory audit store with integrity hashing.
    In production, this would be backed by an immutable database.
    """

    def __init__(self, max_records: int = 100000):
        self._records: List[DecisionRecord] = []
        self._index_by_id: Dict[str, int] = {}
        self._index_by_service: Dict[str, List[int]] = defaultdict(list)
        self._index_by_status: Dict[str, List[int]] = defaultdict(list)
        self._max_records = max_records
        self._chain_hash: str = "genesis"

    def store(self, record: DecisionRecord) -> str:
        """Store an audit record with integrity hash."""
        # Compute chain hash (append-only integrity)
        record_data = record.model_dump_json()
        chain_input = f"{self._chain_hash}:{record_data}"
        record.checksum = hashlib.sha256(chain_input.encode()).hexdigest()
        self._chain_hash = record.checksum

        # Store
        idx = len(self._records)
        self._records.append(record)
        self._index_by_id[record.record_id] = idx

        # Index by service
        if record.orchestrator_decision:
            svc = record.orchestrator_decision.target_service
            self._index_by_service[svc].append(idx)

        # Index by status
        self._index_by_status[record.status.value].append(idx)

        # Eviction
        if len(self._records) > self._max_records:
            self._records = self._records[-self._max_records:]

        return record.record_id

    def query(
        self,
        service: Optional[str] = None,
        status: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[DecisionRecord]:
        """Query audit records with filters."""
        results = []

        # Determine candidate indices
        if service and service in self._index_by_service:
            candidates = [self._records[i] for i in self._index_by_service[service]]
        elif status and status in self._index_by_status:
            candidates = [self._records[i] for i in self._index_by_status[status]]
        else:
            candidates = list(self._records)

        # Apply time filters
        for record in reversed(candidates):  # Most recent first
            if start_time and record.timestamp < start_time:
                continue
            if end_time and record.timestamp > end_time:
                continue
            results.append(record)
            if len(results) >= limit:
                break

        return results

    def get_by_id(self, record_id: str) -> Optional[DecisionRecord]:
        """Get a specific audit record by ID."""
        idx = self._index_by_id.get(record_id)
        if idx is not None and idx < len(self._records):
            return self._records[idx]
        return None

    def get_stats(self) -> Dict:
        """Get audit statistics."""
        status_counts = {
            status: len(indices)
            for status, indices in self._index_by_status.items()
        }

        return {
            "total_records": len(self._records),
            "status_breakdown": status_counts,
            "services_tracked": len(self._index_by_service),
            "chain_hash": self._chain_hash,
        }

    def verify_integrity(self) -> bool:
        """Verify the integrity chain of all audit records."""
        chain = "genesis"
        for record in self._records:
            record_data = record.model_dump_json()
            chain_input = f"{chain}:{record_data}"
            expected = hashlib.sha256(chain_input.encode()).hexdigest()
            if record.checksum != expected:
                logger.error(f"Integrity check FAILED at record {record.record_id}")
                return False
            chain = record.checksum
        return True


# ─── FastAPI App ────────────────────────────────────────────────────────────

audit_store: AuditStore = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, audit_store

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

    audit_store = AuditStore()

    # Subscribe to audit events
    async def on_audit_event(topic, data):
        try:
            record = DecisionRecord(**data) if "record_id" in data else DecisionRecord(
                status=DecisionStatus.EXECUTED if data.get("execution_success") else DecisionStatus.FAILED,
                error=data.get("message"),
            )
            audit_store.store(record)
        except Exception as e:
            logger.error(f"Failed to store audit record: {e}")

    await broker.subscribe([Topics.AUDIT_LOG], on_audit_event, group="audit")

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Audit Service",
    description="Complete decision audit trail with integrity verification",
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


@app.post("/v1/audit/log")
async def log_record(record: DecisionRecord):
    """Record an audit entry."""
    try:
        record_id = audit_store.store(record)
        return {"status": "stored", "record_id": record_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/audit/query")
async def query_records(
    service: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    hours: int = Query(24, ge=1, le=720),
    limit: int = Query(100, ge=1, le=1000),
):
    """Query audit records with filters."""
    start = datetime.utcnow() - timedelta(hours=hours)
    records = audit_store.query(
        service=service,
        status=status,
        start_time=start,
        limit=limit,
    )
    return {"records": [r.model_dump() for r in records], "count": len(records)}


@app.get("/v1/audit/stats")
async def get_stats():
    """Get audit statistics."""
    return audit_store.get_stats()


@app.get("/v1/audit/verify")
async def verify_integrity():
    """Verify audit chain integrity."""
    is_valid = audit_store.verify_integrity()
    return {
        "integrity": "valid" if is_valid else "CORRUPTED",
        "total_records": len(audit_store._records),
    }


@app.get("/v1/audit/record/{record_id}")
async def get_record(record_id: str):
    """Get a specific audit record."""
    record = audit_store.get_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return record


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
