"""
Meta-Orchestrator Service — Core Intelligence
Combines CMDP formulation, Lagrangian PPO, and multi-agent fusion
to produce optimal constrained infrastructure decisions.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Dict, List, Optional

import asyncio
import httpx
import json
import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import OrchestratorConfig
from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, HealthResponse,
    OrchestratorDecision, StateVector
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

from .cmdp import CMDPConfig, CMDPEnvironment
from .ppo_agent import LagrangianPPOAgent
from .decision_fusion import DecisionFusion

config = OrchestratorConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None
cmdp: CMDPEnvironment = None
ppo_agent: LagrangianPPOAgent = None
fusion: DecisionFusion = None

ACTION_MAP = {
    0: ActionType.SCALE,
    1: ActionType.RESTART,
    2: ActionType.THROTTLE,
    3: ActionType.ROLLBACK,
    4: ActionType.ISOLATE,
}
REVERSE_ACTION_MAP = {v: k for k, v in ACTION_MAP.items()}


class DecisionRequest(BaseModel):
    state_vector: StateVector
    anomaly_state: Optional[AnomalyState] = None
    agent_outputs: List[AgentOutput] = []


class AgentClient:
    """Client for calling sub-agents in parallel."""

    def __init__(self, timeout: float = 60.0):
        self.timeout = timeout
        self.endpoints = {
            "ops": "http://localhost:8003/v1/ops/analyze",
            "risk": "http://localhost:8004/v1/risk/evaluate",
            "cost": "http://localhost:8005/v1/cost/evaluate",
            "critic": "http://localhost:8006/v1/critic/evaluate_state",
        }

    async def call_agent(
        self, 
        name: str, 
        url: str, 
        state: StateVector, 
        anomaly_state: Optional[AnomalyState] = None
    ) -> Optional[AgentOutput]:
        try:
            # Determine focal target service
            focal_service = "all"
            if anomaly_state and anomaly_state.anomalies:
                anom_svcs = [a.service_name for a in anomaly_state.anomalies if a.is_anomalous]
                if anom_svcs:
                    focal_service = anom_svcs[0]
            if focal_service == "all" and state.services:
                focal_service = max(
                    state.services.items(),
                    key=lambda item: item[1].error_rate * 2.0 + item[1].cpu_usage + (item[1].latency_p99 / 50.0)
                )[0]

            payload = {
                "state_vector": json.loads(state.model_dump_json()),
                "anomaly_state": json.loads(anomaly_state.model_dump_json()) if anomaly_state else None,
                "proposed_action": None,
                "target_service": focal_service
            }
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    return AgentOutput(**resp.json())
                logger.warning(f"Agent {name} returned {resp.status_code}: {resp.text}")
        except Exception as e:
            logger.error(f"Failed to call agent {name} at {url}: {e}")
        return None

    async def call_all(self, state: StateVector, anomaly_state: Optional[AnomalyState] = None) -> List[AgentOutput]:
        tasks = [self.call_agent(name, url, state, anomaly_state) for name, url in self.endpoints.items()]
        results = await asyncio.gather(*tasks)
        return [r for r in results if r is not None]


agent_client = AgentClient(timeout=config.agent_call_timeout)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, cmdp, ppo_agent, fusion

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

    # Initialize CMDP
    cmdp_config = CMDPConfig(
        budget_limit=config.budget_constraint,
        latency_threshold=config.latency_constraint,
        compliance_minimum=config.compliance_constraint,
        gamma=config.discount_factor,
    )
    cmdp = CMDPEnvironment(cmdp_config)

    # Initialize PPO agent
    ppo_agent = LagrangianPPOAgent(
        state_dim=config.state_dim,
        action_dim=config.action_dim,
        lr=config.ppo_lr,
        clip_ratio=config.ppo_clip_ratio,
        gamma=config.gamma,
        gae_lambda=config.gae_lambda,
        lagrangian_lr=config.lagrangian_lr,
        lambda_init=config.lambda_init,
        checkpoint_dir=config.checkpoint_dir,
    )

    # Load latest checkpoint if available
    checkpoint_path = os.path.join(config.checkpoint_dir, "latest.pt")
    if os.path.exists(checkpoint_path):
        ppo_agent.load_checkpoint(checkpoint_path)

    # Initialize fusion
    fusion = DecisionFusion()

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    # Save checkpoint on shutdown
    ppo_agent.save_checkpoint(checkpoint_path)

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Meta-Orchestrator",
    description="CMDP + Lagrangian PPO for optimal constrained infrastructure decisions",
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


@app.post("/v1/orchestrate/decide", response_model=OrchestratorDecision)
async def make_decision(request: DecisionRequest):
    """
    Make an optimal constrained decision based on system state and agent outputs.
    Combines multi-agent fusion with CMDP-constrained PPO policy.
    """
    try:
        state = request.state_vector
        agent_outputs = request.agent_outputs

        # 0. If agent_outputs is empty, call all agents in parallel (Active Orchestration)
        if not agent_outputs:
            logger.info("Active Orchestration: Calling all sub-agents with full context...")
            agent_outputs = await agent_client.call_all(state, request.anomaly_state)
            logger.info(f"Gathered {len(agent_outputs)} agent outputs.")

        # 1. Get feasible actions from CMDP
        feasible_actions = cmdp.get_feasible_actions(state, agent_outputs)

        # 2. Multi-agent fusion: D(a) = Σ w_j(s) · φ_j(a)
        fused_action, target_service, fused_score, fusion_details = fusion.fuse(
            agent_outputs, state, feasible_actions
        )

        # 3. PPO policy decision (optional RL override)
        state_vector = cmdp.state_to_vector(state)
        feasible_mask = np.array([
            a in feasible_actions for a in ACTION_MAP.values()
        ], dtype=bool)

        ppo_action_idx, log_prob, ppo_info = ppo_agent.select_action(
            state_vector, feasible_mask
        )
        ppo_action = ACTION_MAP.get(ppo_action_idx, ActionType.NOOP)

        # 4. Combine fusion and PPO decisions
        # Use fusion as primary, PPO as tiebreaker/adjustment
        if fused_score > 0.6:
            final_action = fused_action
            decision_source = "fusion"
        elif ppo_action in feasible_actions:
            final_action = ppo_action
            decision_source = "ppo"
        else:
            final_action = fused_action
            decision_source = "fusion_fallback"

        # 5. Compute reward and constraints for learning
        reward = cmdp.compute_reward(state, final_action, agent_outputs)
        constraints = cmdp.compute_constraints(state, final_action, agent_outputs)
        constraint_costs = cmdp.compute_constraint_costs(state, final_action, agent_outputs)
        constraint_satisfaction = {
            name: satisfied for name, (_, _, satisfied) in constraints.items()
        }

        # 6. Store transition for learning
        ppo_agent.store_transition(
            state=state_vector,
            action=REVERSE_ACTION_MAP.get(final_action, 0),
            reward=reward,
            constraint_costs=constraint_costs,
            log_prob=log_prob,
        )

        # 7. Periodic policy update
        if len(ppo_agent._buffer) >= config.ppo_batch_size * 2:
            update_metrics = ppo_agent.update(
                epochs=config.ppo_epochs,
                batch_size=config.ppo_batch_size,
            )
            logger.info(f"Policy updated: {update_metrics}")

        # Extract agent summary scores for frontend convenience
        # Ops Agent usually provides utility or impact
        ops_score = next((a.utility for a in agent_outputs if a.agent_type == "operations"), 0.0)
        # Risk Agent provides risk / severity
        risk_score = next((a.risk for a in agent_outputs if a.agent_type == "risk"), 0.0)
        # Cost Agent provides cost or savings
        cost_score = next((a.utility for a in agent_outputs if a.agent_type == "cost"), 0.0)
        # Critic Agent provides compliance
        compliance_score = next((a.compliance_score for a in agent_outputs if a.agent_type == "critic"), 0.0)

        # 8. Build decision
        decision = OrchestratorDecision(
            action=final_action,
            target_service=target_service,
            agent_outputs=agent_outputs,
            fused_score=float(fused_score),
            ops_score=float(ops_score),
            risk_score=float(risk_score),
            cost_score=float(cost_score),
            compliance_score=float(compliance_score),
            reward_estimate=float(reward),
            constraint_satisfaction=constraint_satisfaction,
            policy_version=f"v1.{ppo_agent._update_step}",
            reasoning=(
                f"Decision via {decision_source}: {final_action.value} on '{target_service}'. "
                f"Fused score={fused_score:.4f}, reward estimate={reward:.4f}. "
                f"Constraints: {constraint_satisfaction}. "
                f"PPO info: {ppo_info.get('action_probs', 'N/A')}"
            ),
        )

        # Publish decision
        await broker.publish(Topics.DECISION_APPROVED, decision.model_dump())

        return decision

    except Exception as e:
        logger.error(f"Decision failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/orchestrate/policy")
async def get_policy_info():
    """Get current policy information."""
    return {
        "policy_version": f"v1.{ppo_agent._update_step}",
        "buffer_size": len(ppo_agent._buffer),
        "device": str(ppo_agent.device) if ppo_agent.device else "cpu",
        "constraints": {
            "budget_limit": cmdp.config.budget_limit,
            "latency_threshold": cmdp.config.latency_threshold,
            "compliance_minimum": cmdp.config.compliance_minimum,
        },
    }


@app.post("/v1/orchestrate/train")
async def trigger_training():
    """Manually trigger a PPO training update."""
    try:
        metrics = ppo_agent.update(
            epochs=config.ppo_epochs,
            batch_size=config.ppo_batch_size,
        )
        return {"status": "trained", "metrics": metrics}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
