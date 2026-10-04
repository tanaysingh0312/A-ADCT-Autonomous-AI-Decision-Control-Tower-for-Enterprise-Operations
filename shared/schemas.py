"""
A-ADCT Core Schemas
Pydantic models for all inter-service communication.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ─── Action Types ───────────────────────────────────────────────────────────

class ActionType(str, Enum):
    SCALE = "scale"
    RESTART = "restart"
    THROTTLE = "throttle"
    ROLLBACK = "rollback"
    ISOLATE = "isolate"
    NOOP = "noop"


class SeverityLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class GuardVerdict(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    ESCALATE = "escalate"


class DecisionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    HUMAN_APPROVED = "human_approved"
    HUMAN_REJECTED = "human_rejected"
    OVERRIDDEN = "overridden"
    ESCALATED = "escalated"


# ─── Telemetry Models ──────────────────────────────────────────────────────

class ServiceMetrics(BaseModel):
    """Metrics for a single service at a point in time."""
    service_name: str
    namespace: str = "default"
    cpu_usage: float = Field(..., ge=0, le=100, description="CPU usage %")
    memory_usage: float = Field(..., ge=0, le=100, description="Memory usage %")
    latency_p50: float = Field(..., ge=0, description="p50 latency ms")
    latency_p95: float = Field(..., ge=0, description="p95 latency ms")
    latency_p99: float = Field(..., ge=0, description="p99 latency ms")
    error_rate: float = Field(..., ge=0, le=100, description="Error rate %")
    request_rate: float = Field(..., ge=0, description="Requests/sec")
    saturation: float = Field(0.0, ge=0, le=100, description="Resource saturation %")
    pod_count: int = Field(1, ge=0)
    restart_count: int = Field(0, ge=0)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class MetricsBatch(BaseModel):
    """Batch of metrics from multiple services."""
    metrics: List[ServiceMetrics]
    source: str = "otel-collector"
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class LogEntry(BaseModel):
    """Single log entry."""
    service_name: str
    level: str
    message: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    attributes: Dict[str, Any] = Field(default_factory=dict)


class LogBatch(BaseModel):
    """Batch of log entries."""
    logs: List[LogEntry]
    source: str = "otel-collector"


class TraceSpan(BaseModel):
    """Single trace span representing a service call."""
    trace_id: str
    span_id: str
    parent_span_id: Optional[str] = None
    service_name: str
    operation_name: str
    start_time: datetime
    end_time: datetime
    duration_ms: float
    status_code: int = 200
    attributes: Dict[str, Any] = Field(default_factory=dict)


class TraceBatch(BaseModel):
    """Batch of trace spans."""
    spans: List[TraceSpan]
    source: str = "otel-collector"


class BusinessMetricsBatch(BaseModel):
    """Batch of business intelligence metrics."""
    mrr: float = Field(..., ge=0)
    roes: float = Field(..., ge=0)
    ltv: float = Field(..., ge=0)
    cac: float = Field(..., ge=0)
    timestamp: datetime = Field(default_factory=datetime.utcnow)

# ─── State Vector ───────────────────────────────────────────────────────────

class StateVector(BaseModel):
    """
    System state vector S_t used as input to the decision pipeline.
    Aggregated from telemetry across all monitored services.
    """
    state_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    services: Dict[str, ServiceMetrics] = Field(default_factory=dict)
    global_cpu_avg: float = 0.0
    global_memory_avg: float = 0.0
    global_error_rate: float = 0.0
    global_latency_p99: float = 0.0
    business_mrr: float = 0.0
    business_roes: float = 0.0
    business_ltv: float = 0.0
    business_cac: float = 0.0
    total_services: int = 0
    unhealthy_services: int = 0
    feature_vector: List[float] = Field(default_factory=list)


# ─── Anomaly Models ────────────────────────────────────────────────────────

class AnomalySignal(BaseModel):
    """Anomaly detection result for a single service."""
    service_name: str
    anomaly_score: float = Field(..., ge=-1.0, le=1.0)
    is_anomalous: bool = False
    severity: SeverityLevel = SeverityLevel.INFO
    anomaly_type: str = "unknown"
    contributing_features: List[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class DependencyAnomalySignal(BaseModel):
    """Dependency-aware anomaly signal."""
    source_service: str
    affected_services: List[str]
    propagation_score: float = Field(..., ge=0, le=1.0)
    causal_direction: str = "downstream"


class AnomalyState(BaseModel):
    """
    Latent anomaly state Z_t produced by the anomaly detection service.
    """
    state_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    anomalies: List[AnomalySignal] = Field(default_factory=list)
    dependency_signals: List[DependencyAnomalySignal] = Field(default_factory=list)
    overall_severity: SeverityLevel = SeverityLevel.INFO
    anomaly_count: int = 0
    state_vector_id: str = ""


# ─── Agent Output ───────────────────────────────────────────────────────────

class AgentOutput(BaseModel):
    """
    Standardized output from any reasoning agent.
    All agents MUST produce this schema.
    """
    agent_name: str
    agent_type: str
    action: ActionType
    target_service: str
    confidence: float = Field(..., ge=0, le=1.0)
    utility: float = Field(..., ge=0, le=1.0)
    risk: float = Field(..., ge=0, le=1.0)
    cost: float = Field(..., ge=0)
    compliance_score: float = Field(..., ge=0, le=1.0)
    reasoning_trace: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ─── Orchestrator Models ───────────────────────────────────────────────────

class OrchestratorDecision(BaseModel):
    """Decision output from the meta-orchestrator."""
    decision_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    action: ActionType
    target_service: str
    agent_outputs: List[AgentOutput] = Field(default_factory=list)
    fused_score: float = Field(..., ge=0, le=1.0)
    ops_score: Optional[float] = None
    risk_score: Optional[float] = None
    cost_score: Optional[float] = None
    compliance_score: Optional[float] = None
    reward_estimate: float = 0.0
    constraint_satisfaction: Dict[str, bool] = Field(default_factory=dict)
    policy_version: str = "v1.0"
    reasoning: str = ""
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ─── Guard Models ───────────────────────────────────────────────────────────

class GuardCheckResult(BaseModel):
    """Result of the deterministic guard check."""
    decision_id: str
    verdict: GuardVerdict
    checks_passed: Dict[str, bool] = Field(default_factory=dict)
    rejection_reasons: List[str] = Field(default_factory=list)
    risk_score: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ─── Execution Models ──────────────────────────────────────────────────────

class ExecutionRequest(BaseModel):
    """Request to execute an approved action."""
    decision_id: str
    action: ActionType
    target_service: str
    target_namespace: str = "default"
    parameters: Dict[str, Any] = Field(default_factory=dict)
    guard_result: GuardCheckResult
    dry_run: bool = False


class ExecutionResult(BaseModel):
    """Result of action execution."""
    execution_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    decision_id: str
    action: ActionType
    target_service: str
    success: bool
    message: str
    pre_state: Dict[str, Any] = Field(default_factory=dict)
    post_state: Dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ─── Audit Models ───────────────────────────────────────────────────────────

class DecisionRecord(BaseModel):
    """
    Complete audit trail for a single decision cycle.
    Immutable record for compliance and debugging.
    """
    record_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    # Pipeline stages
    state_vector: Optional[StateVector] = None
    anomaly_state: Optional[AnomalyState] = None
    agent_outputs: List[AgentOutput] = Field(default_factory=list)
    orchestrator_decision: Optional[OrchestratorDecision] = None
    guard_result: Optional[GuardCheckResult] = None
    execution_result: Optional[ExecutionResult] = None

    # Status
    status: DecisionStatus = DecisionStatus.PENDING
    total_pipeline_duration_ms: float = 0.0
    error: Optional[str] = None

    # Integrity
    checksum: Optional[str] = None


# ─── Health & Config ────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    """Standard health check response."""
    service: str
    status: str = "healthy"
    version: str = "1.0.0"
    uptime_seconds: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    dependencies: Dict[str, str] = Field(default_factory=dict)
