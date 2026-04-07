"""
Operations Agent - Root Cause Analysis and Action Inference
Combines GAT model output with anomaly signals to recommend infrastructure actions.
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

from shared.config import OpsAgentConfig
from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, HealthResponse, StateVector
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .gat_model import create_gat_model, HeuristicGAT, TORCH_AVAILABLE
from .graph_builder import GraphBuilder

config = OpsAgentConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None
gat_model = None
graph_builder: GraphBuilder = None

ACTION_MAP = {
    0: ActionType.SCALE,
    1: ActionType.RESTART,
    2: ActionType.THROTTLE,
    3: ActionType.ROLLBACK,
    4: ActionType.ISOLATE,
}


class AnalysisRequest(BaseModel):
    state_vector: StateVector
    anomaly_state: Optional[AnomalyState] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, gat_model, graph_builder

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

    gat_model = create_gat_model(config)
    graph_builder = GraphBuilder()

    logger.info(
        f"{config.service_name} ready (PyTorch={'yes' if TORCH_AVAILABLE else 'no/heuristic'})"
    )
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Operations Agent",
    description="Graph Attention Network for root cause analysis",
    version=config.service_version,
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


async def run_analysis(
    state_vector: StateVector,
    anomaly_state: Optional[AnomalyState] = None,
) -> AgentOutput:
    """Run GAT-based root cause analysis and produce agent output."""

    # 1. Update graph from cached dependencies
    dep_graph = await cache.get("graph:dependencies")
    if dep_graph:
        graph_builder.update_from_dependencies(dep_graph)

    # Also add services from state vector that might not have trace data
    for svc in state_vector.services:
        graph_builder._ensure_indexed(svc)

    # 2. Build features
    service_metrics = {
        svc: m.model_dump() for svc, m in state_vector.services.items()
    }
    features, service_names = graph_builder.get_node_features(service_metrics)
    edge_index = graph_builder.get_edge_index()
    edges_list = graph_builder.get_edges_list()

    # 3. Run inference
    if isinstance(gat_model, HeuristicGAT):
        # Heuristic fallback
        node_features_dict = {
            svc: [
                service_metrics.get(svc, {}).get("cpu_usage", 0),
                service_metrics.get(svc, {}).get("memory_usage", 0),
                service_metrics.get(svc, {}).get("latency_p50", 0),
                service_metrics.get(svc, {}).get("latency_p95", 0),
                service_metrics.get(svc, {}).get("latency_p99", 0),
                service_metrics.get(svc, {}).get("error_rate", 0),
                service_metrics.get(svc, {}).get("request_rate", 0),
                service_metrics.get(svc, {}).get("saturation", 0),
            ]
            for svc in service_names
        }
        results = gat_model.analyze(node_features_dict, edges_list)
    else:
        # PyTorch GAT
        import torch
        with torch.no_grad():
            output = gat_model(features, edge_index)
        results = {}
        for i, svc in enumerate(service_names):
            action_scores = output["action_scores"][i].numpy()
            results[svc] = {
                "root_cause_prob": float(output["root_cause_prob"][i]),
                "action_scores": {
                    ACTION_MAP[j].value: float(action_scores[j])
                    for j in range(len(action_scores))
                },
                "performance_gain": float(output["performance_gain"][i]),
            }

    # 4. Find the service most likely to be root cause
    if not results:
        return AgentOutput(
            agent_name="ops-agent",
            agent_type="operations",
            action=ActionType.NOOP,
            target_service="none",
            confidence=0.0,
            utility=0.0,
            risk=0.0,
            cost=0.0,
            compliance_score=1.0,
            reasoning_trace="No services to analyze",
        )

    # Sort by root cause probability
    ranked = sorted(
        results.items(),
        key=lambda x: x[1]["root_cause_prob"],
        reverse=True,
    )

    top_service, top_result = ranked[0]
    root_cause_prob = top_result["root_cause_prob"]

    # Determine best action for top service
    action_scores = top_result["action_scores"]
    if isinstance(action_scores, dict):
        best_action_name = max(action_scores, key=action_scores.get)
        best_action = ActionType(best_action_name) if isinstance(best_action_name, str) else ACTION_MAP[best_action_name]
        action_confidence = action_scores[best_action_name]
    else:
        best_idx = max(range(len(action_scores)), key=lambda i: action_scores[i])
        best_action = ACTION_MAP[best_idx]
        action_confidence = action_scores[best_idx]

    # Build reasoning trace
    anomaly_info = ""
    if anomaly_state:
        anomalous = [a for a in anomaly_state.anomalies if a.is_anomalous]
        anomaly_info = f"Anomalies detected: {len(anomalous)} services. "

    reasoning = (
        f"GAT root cause analysis identified '{top_service}' as the primary root cause "
        f"(probability={root_cause_prob:.3f}). {anomaly_info}"
        f"Recommended action: {best_action.value} "
        f"(confidence={action_confidence:.3f}). "
        f"Expected performance gain: {top_result['performance_gain']:.3f}. "
        f"Graph: {graph_builder.get_node_count()} nodes, {graph_builder.get_edge_count()} edges."
    )

    return AgentOutput(
        agent_name="ops-agent",
        agent_type="operations",
        action=best_action,
        target_service=top_service,
        confidence=float(min(root_cause_prob * action_confidence + 0.1, 1.0)),
        utility=float(top_result["performance_gain"]),
        risk=float(1.0 - top_result["performance_gain"]) * 0.5,
        cost=0.0,  # Cost agent handles this
        compliance_score=1.0,  # Critic agent handles this
        reasoning_trace=reasoning,
        metadata={
            "root_cause_ranking": [
                {"service": svc, "probability": r["root_cause_prob"]}
                for svc, r in ranked[:5]
            ],
            "graph_nodes": graph_builder.get_node_count(),
            "graph_edges": graph_builder.get_edge_count(),
            "model_type": "heuristic" if isinstance(gat_model, HeuristicGAT) else "gat",
        },
    )


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        service=config.service_name,
        status="healthy",
        version=config.service_version,
        uptime_seconds=time.time() - start_time,
        dependencies={"torch": "available" if TORCH_AVAILABLE else "unavailable"},
    )


@app.post("/v1/ops/analyze", response_model=AgentOutput)
async def analyze(request: AnalysisRequest):
    """Run operations analysis on the given state."""
    try:
        result = await run_analysis(request.state_vector, request.anomaly_state)
        await broker.publish(Topics.AGENT_OPS, result.model_dump())
        return result
    except Exception as e:
        logger.error(f"Analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
