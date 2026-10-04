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
from datetime import datetime, timedelta, timezone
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


AUDIT_PERSIST_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "logs", "audit_ledger.json"))


def _normalize_dt(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


class AuditStore:
    """
    Append-only audit store with SHA-256 integrity hashing and disk persistence.
    """

    def __init__(self, max_records: int = 100000):
        self._records: List[DecisionRecord] = []
        self._index_by_id: Dict[str, int] = {}
        self._index_by_decision_id: Dict[str, int] = {}
        self._index_by_service: Dict[str, List[int]] = defaultdict(list)
        self._index_by_status: Dict[str, List[int]] = defaultdict(list)
        self._max_records = max_records
        self._chain_hash: str = "genesis"
        self._load_persisted()

    def _load_persisted(self):
        """Load past audit records from disk."""
        try:
            if os.path.exists(AUDIT_PERSIST_FILE):
                with open(AUDIT_PERSIST_FILE, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            data = json.loads(line)
                            record = DecisionRecord(**data)
                            idx = len(self._records)
                            self._records.append(record)
                            self._index_by_id[record.record_id] = idx
                            if record.orchestrator_decision:
                                svc = record.orchestrator_decision.target_service
                                self._index_by_service[svc].append(idx)
                                if record.orchestrator_decision.decision_id:
                                    self._index_by_decision_id[record.orchestrator_decision.decision_id] = idx
                            status_val = record.status.value if hasattr(record.status, "value") else str(record.status)
                            self._index_by_status[status_val].append(idx)
                            if record.checksum:
                                self._chain_hash = record.checksum
                logger.info(f"Loaded {len(self._records)} persisted audit records from disk.")
        except Exception as e:
            logger.warning(f"Failed loading persisted audit records: {e}")

    def store(self, record: DecisionRecord) -> str:
        """Store an audit record with integrity hash and persist to disk."""
        # Deduplication & enrichment if this decision cycle already has an entry
        if record.orchestrator_decision and record.orchestrator_decision.decision_id:
            dec_id = record.orchestrator_decision.decision_id
            if dec_id in self._index_by_decision_id:
                existing_idx = self._index_by_decision_id[dec_id]
                existing = self._records[existing_idx]
                # If existing is already recorded, enrich missing fields
                if record.execution_result and not existing.execution_result:
                    existing.execution_result = record.execution_result
                if record.guard_result and not existing.guard_result:
                    existing.guard_result = record.guard_result
                if record.state_vector and not existing.state_vector:
                    existing.state_vector = record.state_vector
                if record.anomaly_state and not existing.anomaly_state:
                    existing.anomaly_state = record.anomaly_state
                if record.agent_outputs and not existing.agent_outputs:
                    existing.agent_outputs = record.agent_outputs
                if record.status and existing.status in (DecisionStatus.PENDING, "pending"):
                    existing.status = record.status
                return existing.record_id

        # Compute chain hash (append-only integrity)
        record_data = record.model_dump_json(exclude={"checksum"})
        chain_input = f"{self._chain_hash}:{record_data}"
        record.checksum = hashlib.sha256(chain_input.encode()).hexdigest()
        self._chain_hash = record.checksum

        # Store
        idx = len(self._records)
        self._records.append(record)
        self._index_by_id[record.record_id] = idx
        if record.orchestrator_decision and record.orchestrator_decision.decision_id:
            self._index_by_decision_id[record.orchestrator_decision.decision_id] = idx

        # Index by service
        if record.orchestrator_decision:
            svc = record.orchestrator_decision.target_service
            self._index_by_service[svc].append(idx)

        # Index by status
        status_val = record.status.value if hasattr(record.status, "value") else str(record.status)
        self._index_by_status[status_val].append(idx)

        # Persist append-only
        try:
            os.makedirs(os.path.dirname(AUDIT_PERSIST_FILE), exist_ok=True)
            with open(AUDIT_PERSIST_FILE, "a", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
        except Exception as e:
            logger.error(f"Failed to persist audit record: {e}")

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
        candidates = self._records

        if service:
            candidates = [r for r in candidates if r.orchestrator_decision and r.orchestrator_decision.target_service == service]
        if status:
            status_lower = status.lower()
            candidates = [r for r in candidates if (r.status.value if hasattr(r.status, "value") else str(r.status)).lower() == status_lower]

        norm_start = _normalize_dt(start_time)
        norm_end = _normalize_dt(end_time)

        results = []
        # Apply time filters
        for record in reversed(candidates):  # Most recent first
            rec_dt = _normalize_dt(record.timestamp)
            if norm_start and rec_dt and rec_dt < norm_start:
                continue
            if norm_end and rec_dt and rec_dt > norm_end:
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
            record_data = record.model_dump_json(exclude={"checksum"})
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
    hours: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
):
    """Query audit records with filters."""
    start = datetime.utcnow() - timedelta(hours=hours) if hours else None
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
