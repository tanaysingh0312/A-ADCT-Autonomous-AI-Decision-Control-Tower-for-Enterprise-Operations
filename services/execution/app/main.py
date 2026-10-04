"""
Execution Service — FastAPI Application
Houses the Deterministic Guard and Kubernetes Executor.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
import json
import uuid
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import ExecutionServiceConfig
from shared.schemas import (
    ActionType, ExecutionRequest, ExecutionResult,
    GuardCheckResult, GuardVerdict, HealthResponse,
    OrchestratorDecision, DecisionRecord, DecisionStatus
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .guard import DeterministicGuard
from .k8s_executor import KubernetesExecutor

config = ExecutionServiceConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None
guard: DeterministicGuard = None
executor: KubernetesExecutor = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, guard, executor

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

    guard = DeterministicGuard(
        max_risk_threshold=config.max_risk_threshold,
        min_compliance_score=config.min_compliance_score,
        max_actions_per_window=config.max_actions_per_window,
        action_window_seconds=config.action_window_seconds,
        cooldown_seconds=config.cooldown_seconds,
    )

    executor = KubernetesExecutor(
        in_cluster=config.k8s_in_cluster,
        namespace=config.k8s_namespace,
        dry_run=config.dry_run_mode,
    )

    # Auto-process approved decisions
    async def on_decision(topic, data):
        try:
            decision = OrchestratorDecision(**data)
            await process_decision(decision)
        except Exception as e:
            logger.error(f"Auto-processing failed: {e}")

    await broker.subscribe([Topics.DECISION_APPROVED], on_decision, group="execution")

    logger.info(f"{config.service_name} ready (dry_run={config.dry_run_mode})")
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Execution Service",
    description="Deterministic Guard + Kubernetes Action Execution",
    version=config.service_version,
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


AUDIT_SERVICE_URL = os.environ.get("AUDIT_SERVICE_URL", "http://localhost:8009/v1/audit/log")


async def forward_to_audit(record: DecisionRecord):
    """Directly log execution events to the Audit Service."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(AUDIT_SERVICE_URL, json=json.loads(record.model_dump_json()))
    except Exception as e:
        logger.debug(f"Direct audit forward failed: {e}")


async def process_decision(
    decision: OrchestratorDecision, 
    is_human: bool = False, 
    is_override: bool = False
) -> ExecutionResult:
    """Full pipeline: Guard check → Execute → Audit Ledger."""
    cycle_start = time.time()

    # Manual Override Case
    if is_override:
        logger.warning(f"MANUAL OVERRIDE: Executing {decision.action.value} on {decision.target_service} bypassing guard.")
        result = await executor.execute(
            action=decision.action,
            target_service=decision.target_service,
            parameters={},
            decision_id=decision.decision_id,
        )
        duration_ms = (time.time() - cycle_start) * 1000
        record = DecisionRecord(
            record_id=str(uuid.uuid4()),
            orchestrator_decision=decision,
            execution_result=result,
            status=DecisionStatus.OVERRIDDEN,
            total_pipeline_duration_ms=duration_ms,
            error="Manual operator override: Guard bypassed by operator",
        )
        await forward_to_audit(record)
        return result

    # 1. Guard Check
    guard_result = guard.check(decision)

    if guard_result.verdict == GuardVerdict.REJECT:
        # REJECTED
        await broker.publish(Topics.DECISION_REJECTED, {
            "decision_id": decision.decision_id,
            "verdict": "rejected",
            "reasons": guard_result.rejection_reasons,
        })
        duration_ms = (time.time() - cycle_start) * 1000
        record = DecisionRecord(
            record_id=str(uuid.uuid4()),
            orchestrator_decision=decision,
            guard_result=guard_result,
            status=DecisionStatus.REJECTED,
            total_pipeline_duration_ms=duration_ms,
            error=f"Guard REJECTED: {', '.join(guard_result.rejection_reasons)}",
        )
        await forward_to_audit(record)
        return ExecutionResult(
            decision_id=decision.decision_id,
            action=decision.action,
            target_service=decision.target_service,
            success=False,
            message=f"Guard REJECTED: {', '.join(guard_result.rejection_reasons)}",
        )

    if guard_result.verdict == GuardVerdict.ESCALATE:
        # ESCALATED to human
        await broker.publish(Topics.DECISION_REJECTED, {
            "decision_id": decision.decision_id,
            "verdict": "escalated",
            "reasons": guard_result.rejection_reasons,
        })
        logger.warning(f"Decision {decision.decision_id} ESCALATED to human review")
        duration_ms = (time.time() - cycle_start) * 1000
        record = DecisionRecord(
            record_id=str(uuid.uuid4()),
            orchestrator_decision=decision,
            guard_result=guard_result,
            status=DecisionStatus.ESCALATED,
            total_pipeline_duration_ms=duration_ms,
            error=f"Guard ESCALATED to human review: {', '.join(guard_result.rejection_reasons)}",
        )
        await forward_to_audit(record)
        return ExecutionResult(
            decision_id=decision.decision_id,
            action=decision.action,
            target_service=decision.target_service,
            success=False,
            message=f"Guard ESCALATED to human review: {', '.join(guard_result.rejection_reasons)}",
        )

    # 2. APPROVED → Execute
    result = await executor.execute(
        action=decision.action,
        target_service=decision.target_service,
        parameters={},
        decision_id=decision.decision_id,
    )

    duration_ms = (time.time() - cycle_start) * 1000

    # 3. Publish & Record to Audit Ledger
    record_status = DecisionStatus.HUMAN_APPROVED if is_human else (
        DecisionStatus.EXECUTED if result.success else DecisionStatus.FAILED
    )
    record = DecisionRecord(
        record_id=str(uuid.uuid4()),
        orchestrator_decision=decision,
        guard_result=guard_result,
        execution_result=result,
        status=record_status,
        total_pipeline_duration_ms=duration_ms,
        error=None if result.success else result.message,
    )
    await forward_to_audit(record)

    await broker.publish(Topics.EXECUTION_RESULT, result.model_dump())
    await broker.publish(Topics.AUDIT_LOG, {
        "decision_id": decision.decision_id,
        "action": decision.action.value,
        "target": decision.target_service,
        "guard_verdict": guard_result.verdict.value,
        "execution_success": result.success,
        "message": result.message,
    })

    return result


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        service=config.service_name,
        status="healthy",
        version=config.service_version,
        uptime_seconds=time.time() - start_time,
        dependencies={"k8s": "connected" if executor._connected else "dry_run"},
    )


@app.post("/v1/execute/action", response_model=ExecutionResult)
async def execute_action(decision: OrchestratorDecision):
    """Execute a decision through the full guard → execute pipeline."""
    try:
        return await process_decision(decision)
    except Exception as e:
        logger.error(f"Execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class HumanActionRequest(BaseModel):
    decision: OrchestratorDecision
    action_type: str  # "approve" | "reject" | "override"
    reason: Optional[str] = None


@app.post("/v1/execute/human-action", response_model=ExecutionResult)
async def handle_human_action(req: HumanActionRequest):
    """Handle explicit human interventions (human approval, human rejection, or manual override)."""
    try:
        if req.action_type == "reject":
            record = DecisionRecord(
                record_id=str(uuid.uuid4()),
                orchestrator_decision=req.decision,
                status=DecisionStatus.HUMAN_REJECTED,
                error=req.reason or "Operator explicitly rejected the proposed action",
            )
            await forward_to_audit(record)
            return ExecutionResult(
                decision_id=req.decision.decision_id,
                action=req.decision.action,
                target_service=req.decision.target_service,
                success=False,
                message=f"Human operator REJECTED {req.decision.action.value} on {req.decision.target_service}",
            )
        elif req.action_type == "override":
            return await process_decision(req.decision, is_human=True, is_override=True)
        else:  # "approve"
            return await process_decision(req.decision, is_human=True, is_override=False)
    except Exception as e:
        logger.error(f"Human action failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/execute/guard-check", response_model=GuardCheckResult)
async def standalone_guard_check(decision: OrchestratorDecision):
    """Run guard check without execution (preview mode)."""
    return guard.check(decision)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
