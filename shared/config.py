"""
A-ADCT Centralized Configuration
Environment-based configuration using Pydantic Settings.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class BrokerType(str, Enum):
    KAFKA = "kafka"
    REDIS = "redis"
    MEMORY = "memory"


class LLMProvider(str, Enum):
    OLLAMA = "ollama"
    OPENAI = "openai"
    NONE = "none"


class BaseServiceConfig(BaseSettings):
    """Base configuration for all A-ADCT services."""

    # Service identity
    service_name: str = "aadct-service"
    service_version: str = "1.0.0"
    environment: str = Field("development", alias="AADCT_ENV")
    debug: bool = Field(False, alias="AADCT_DEBUG")

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Message broker
    broker_type: BrokerType = Field(BrokerType.REDIS, alias="AADCT_BROKER_TYPE")

    # Kafka
    kafka_bootstrap_servers: str = Field(
        "localhost:9092", alias="KAFKA_BOOTSTRAP_SERVERS"
    )
    kafka_consumer_group: str = "aadct-group"

    # Redis
    redis_url: str = Field("redis://localhost:6379", alias="REDIS_URL")
    redis_stream_max_len: int = 10000

    # Logging
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    log_format: str = "json"

    # Metrics
    metrics_enabled: bool = True
    prometheus_port: int = 9090

    model_config = {"env_prefix": "AADCT_", "env_file": ".env", "extra": "ignore"}


class TelemetryServiceConfig(BaseServiceConfig):
    service_name: str = "telemetry-service"
    port: int = 8001

    # Feature engineering
    window_sizes: list = [60, 300, 900]  # 1m, 5m, 15m in seconds
    state_vector_ttl: int = 300  # 5 minutes
    max_services: int = 1000


class AnomalyServiceConfig(BaseServiceConfig):
    service_name: str = "anomaly-service"
    port: int = 8002

    # Isolation Forest
    contamination: float = 0.1
    n_estimators: int = 200
    random_state: int = 42

    # Streaming
    window_size: int = 100
    anomaly_threshold: float = -0.5

    # Dependency
    temporal_window_seconds: int = 60


class OpsAgentConfig(BaseServiceConfig):
    service_name: str = "ops-agent-service"
    port: int = 8003

    # GAT
    gat_hidden_dim: int = 64
    gat_num_heads: int = 4
    gat_num_layers: int = 3
    gat_dropout: float = 0.1
    node_feature_dim: int = 8
    model_path: str = "models/gat_model.pt"


class RiskAgentConfig(BaseServiceConfig):
    service_name: str = "risk-agent-service"
    port: int = 8004

    # Bayesian Network
    max_cascade_depth: int = 5
    failure_threshold: float = 0.7
    sla_breach_threshold: float = 0.8


class CostAgentConfig(BaseServiceConfig):
    service_name: str = "cost-agent-service"
    port: int = 8005

    # FinOps
    hourly_budget_limit: float = 100.0
    daily_budget_limit: float = 2000.0
    cost_per_cpu_hour: float = 0.05
    cost_per_gb_hour: float = 0.01
    spot_discount: float = 0.7


class CriticAgentConfig(BaseServiceConfig):
    service_name: str = "critic-agent-service"
    port: int = 8006

    # RAG
    chroma_persist_dir: str = "./data/chromadb"
    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 512
    chunk_overlap: int = 50
    top_k: int = 5

    # LLM
    llm_provider: LLMProvider = Field(LLMProvider.OLLAMA, alias="LLM_PROVIDER")
    llm_model: str = Field("qwen3", alias="LLM_MODEL")
    llm_endpoint: str = Field("http://localhost:11434", alias="LLM_ENDPOINT")
    openai_api_key: Optional[str] = Field(None, alias="OPENAI_API_KEY")
    llm_temperature: float = 0.1
    llm_max_tokens: int = 1024
    llm_timeout: int = 120


class OrchestratorConfig(BaseServiceConfig):
    service_name: str = "orchestrator-service"
    port: int = 8007

    # CMDP
    discount_factor: float = 0.99
    budget_constraint: float = 100.0  # hourly
    latency_constraint: float = 200.0  # p99 ms
    compliance_constraint: float = 0.95  # minimum score
    agent_call_timeout: float = 60.0

    # PPO
    ppo_lr: float = 3e-4
    ppo_clip_ratio: float = 0.2
    ppo_epochs: int = 10
    ppo_batch_size: int = 64
    gamma: float = 0.99
    gae_lambda: float = 0.95

    # Lagrangian
    lagrangian_lr: float = 1e-3
    lambda_init: float = 0.1

    # State/Action
    state_dim: int = 64
    action_dim: int = 5  # scale, restart, throttle, rollback, isolate

    # Policy
    checkpoint_dir: str = "checkpoints"
    policy_update_interval: int = 100


class ExecutionServiceConfig(BaseServiceConfig):
    service_name: str = "execution-service"
    port: int = 8008

    # Guard
    max_risk_threshold: float = 0.8
    min_compliance_score: float = 0.9
    max_actions_per_window: int = 10
    action_window_seconds: int = 300
    cooldown_seconds: int = 300

    # Kubernetes
    k8s_in_cluster: bool = Field(False, alias="K8S_IN_CLUSTER")
    k8s_namespace: str = "default"
    dry_run_mode: bool = Field(True, alias="DRY_RUN_MODE")

    # Rollback
    max_rollback_depth: int = 3
    health_check_timeout: int = 60


class AuditServiceConfig(BaseServiceConfig):
    service_name: str = "audit-service"
    port: int = 8009

    # Storage
    audit_db_url: str = "sqlite:///audit.db"
    retention_days: int = 90
    max_records_per_query: int = 1000
