"""
Cost Agent — FinOps Engine
Computes Marginal Cost of Performance (MCP) and Return on Expected Spend (ROES).
Tracks budget constraints and evaluates action cost-effectiveness.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from shared.config import CostAgentConfig
from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, HealthResponse, StateVector
)
from shared.kafka_client import create_broker, Topics
from shared.redis_client import RedisCache
from shared.logging_config import setup_logging

config = CostAgentConfig()
logger = setup_logging(config.service_name, config.log_level)
start_time = time.time()

broker = None
cache = None


class CostRequest(BaseModel):
    state_vector: StateVector
    anomaly_state: Optional[AnomalyState] = None
    proposed_action: Optional[ActionType] = None
    target_service: Optional[str] = None


# ─── FinOps Engine ──────────────────────────────────────────────────────────

class FinOpsEngine:
    """
    FinOps cost analysis engine.
    Computes MCP, ROES, and budget impact for infrastructure actions.
    """

    def __init__(self, config: CostAgentConfig):
        self.hourly_budget = config.hourly_budget_limit
        self.daily_budget = config.daily_budget_limit
        self.cost_per_cpu = config.cost_per_cpu_hour
        self.cost_per_gb = config.cost_per_gb_hour
        self.spot_discount = config.spot_discount
        self._spent_current_hour: float = 0.0
        self._spent_today: float = 0.0

        # Action cost profiles (per execution)
        self._action_costs = {
            ActionType.SCALE: {"base": 2.50, "per_unit": 1.20},
            ActionType.RESTART: {"base": 0.10, "per_unit": 0.0},
            ActionType.THROTTLE: {"base": 0.05, "per_unit": 0.0},
            ActionType.ROLLBACK: {"base": 0.50, "per_unit": 0.30},
            ActionType.ISOLATE: {"base": 0.20, "per_unit": 0.0},
            ActionType.NOOP: {"base": 0.0, "per_unit": 0.0},
        }

    async def evaluate(
        self,
        state_vector: StateVector,
        anomaly_state: Optional[AnomalyState] = None,
        proposed_action: Optional[ActionType] = None,
        target_service: Optional[str] = None,
    ) -> AgentOutput:
        """Evaluate cost-effectiveness of actions."""
        if not state_vector.services:
            return self._empty_output("No services to evaluate")

        # Determine target
        if not target_service:
            target_service = self._find_most_expensive_unhealthy(state_vector)

        metrics = state_vector.services.get(target_service)
        if not metrics:
            target_service = list(state_vector.services.keys())[0]
            metrics = state_vector.services[target_service]

        # Evaluate all actions
        action_evaluations = {}
        for action in ActionType:
            if action == ActionType.NOOP:
                continue
            eval_result = self._evaluate_action(action, metrics, state_vector)
            action_evaluations[action] = eval_result

        # Find most cost-effective action
        if proposed_action and proposed_action in action_evaluations:
            best_action = proposed_action
        else:
            best_action = max(
                action_evaluations,
                key=lambda a: action_evaluations[a]["roes"],
            )

        best_eval = action_evaluations[best_action]

        # Budget check
        remaining_hourly = self.hourly_budget - self._spent_current_hour
        remaining_daily = self.daily_budget - self._spent_today
        budget_ok = (
            best_eval["cost"] <= remaining_hourly
            and best_eval["cost"] <= remaining_daily
        )

        reasoning = (
            f"FinOps analysis for '{target_service}': "
            f"Action={best_action.value}, "
            f"Cost=${best_eval['cost']:.2f}, "
            f"MCP={best_eval['mcp']:.4f}, "
            f"ROES={best_eval['roes']:.4f}. "
            f"Budget remaining: ${remaining_hourly:.2f}/hr, ${remaining_daily:.2f}/day. "
            f"Budget {'OK' if budget_ok else 'EXCEEDED'}."
        )

        return AgentOutput(
            agent_name="cost-agent",
            agent_type="cost",
            action=best_action,
            target_service=target_service,
            confidence=float(min(best_eval["roes"], 1.0)),
            utility=float(min(best_eval["roes"], 1.0)),
            risk=0.0,
            cost=float(best_eval["cost"]),
            compliance_score=1.0 if budget_ok else 0.5,
            reasoning_trace=reasoning,
            metadata={
                "mcp": best_eval["mcp"],
                "roes": best_eval["roes"],
                "action_cost": best_eval["cost"],
                "budget_remaining_hourly": remaining_hourly,
                "budget_remaining_daily": remaining_daily,
                "budget_ok": budget_ok,
                "all_actions": {
                    a.value: {
                        "cost": e["cost"],
                        "mcp": e["mcp"],
                        "roes": e["roes"],
                    }
                    for a, e in action_evaluations.items()
                },
                "current_resource_cost": self._compute_current_cost(state_vector),
            },
        )

    def _evaluate_action(
        self, action: ActionType, metrics, state_vector: StateVector
    ) -> Dict:
        """Evaluate cost-effectiveness of a specific action."""
        # Action cost
        cost_profile = self._action_costs[action]
        cost = cost_profile["base"]

        # Scale cost depends on current pod count
        if action == ActionType.SCALE:
            cost += cost_profile["per_unit"] * max(metrics.pod_count, 1)

        # Expected performance gain (heuristic)
        perf_gain = self._estimate_performance_gain(action, metrics)

        # Marginal Cost of Performance: ΔCost / ΔPerformance
        mcp = cost / max(perf_gain, 0.01)

        # Return on Expected Spend: Expected perf gain / cost
        roes = perf_gain / max(cost, 0.01)

        # Opportunity cost: what we lose by NOT acting
        opportunity_cost = self._compute_downtime_cost(metrics)

        return {
            "cost": cost,
            "mcp": mcp,
            "roes": min(roes, 10.0),  # Cap for normalization
            "perf_gain": perf_gain,
            "opportunity_cost": opportunity_cost,
        }

    def _estimate_performance_gain(
        self, action: ActionType, metrics
    ) -> float:
        """Estimate expected performance improvement from action."""
        gains = {
            ActionType.SCALE: (
                0.3 * min(metrics.cpu_usage / 100, 1.0) +
                0.2 * min(metrics.saturation / 100, 1.0) +
                0.1
            ),
            ActionType.RESTART: (
                0.4 * min(metrics.error_rate / 50, 1.0) +
                0.2 * (1.0 if metrics.restart_count > 3 else 0.3)
            ),
            ActionType.THROTTLE: (
                0.3 * min(metrics.latency_p99 / 1000, 1.0) +
                0.2 * min(metrics.request_rate / 5000, 1.0)
            ),
            ActionType.ROLLBACK: (
                0.5 * min(metrics.error_rate / 30, 1.0)
            ),
            ActionType.ISOLATE: (
                0.4 * min(metrics.error_rate / 50, 1.0) +
                0.3 * min(metrics.latency_p99 / 2000, 1.0)
            ),
        }
        return min(gains.get(action, 0.1), 1.0)

    def _compute_downtime_cost(self, metrics) -> float:
        """Estimate the cost of NOT acting (downtime/degradation cost)."""
        # Revenue impact of degraded service
        error_impact = metrics.error_rate / 100.0 * 50.0  # $/hr
        latency_impact = min(metrics.latency_p99 / 1000.0, 1.0) * 20.0
        return error_impact + latency_impact

    def _compute_current_cost(self, state_vector: StateVector) -> float:
        """Estimate current infrastructure cost."""
        total = 0.0
        for metrics in state_vector.services.values():
            cpu_cost = (metrics.cpu_usage / 100.0) * metrics.pod_count * self.cost_per_cpu
            mem_cost = (metrics.memory_usage / 100.0) * metrics.pod_count * self.cost_per_gb
            total += cpu_cost + mem_cost
        return total

    def _find_most_expensive_unhealthy(self, state_vector: StateVector) -> str:
        """Find the unhealthy service with highest cost impact."""
        worst = None
        worst_score = -1

        for name, m in state_vector.services.items():
            if m.error_rate > 5 or m.cpu_usage > 80 or m.latency_p99 > 500:
                cost_impact = (
                    m.pod_count * (m.cpu_usage / 100.0) * self.cost_per_cpu +
                    m.error_rate / 100.0 * 50.0
                )
                if cost_impact > worst_score:
                    worst_score = cost_impact
                    worst = name

        return worst or list(state_vector.services.keys())[0]

    def record_spending(self, amount: float) -> None:
        """Record actual spending for budget tracking."""
        self._spent_current_hour += amount
        self._spent_today += amount

    def _empty_output(self, reason: str) -> AgentOutput:
        return AgentOutput(
            agent_name="cost-agent",
            agent_type="cost",
            action=ActionType.NOOP,
            target_service="none",
            confidence=0.0,
            utility=0.0,
            risk=0.0,
            cost=0.0,
            compliance_score=1.0,
            reasoning_trace=reason,
        )


# ─── FastAPI App ────────────────────────────────────────────────────────────

finops: FinOpsEngine = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global broker, cache, finops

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
    finops = FinOpsEngine(config)

    logger.info(f"{config.service_name} ready on port {config.port}")
    yield

    await broker.disconnect()
    await cache.disconnect()


app = FastAPI(
    title="A-ADCT Cost Agent",
    description="FinOps engine for cost-effectiveness analysis",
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


@app.post("/v1/cost/evaluate", response_model=AgentOutput)
async def evaluate_cost(request: CostRequest):
    try:
        result = await finops.evaluate(
            request.state_vector, request.anomaly_state,
            request.proposed_action, request.target_service,
        )
        await broker.publish(Topics.AGENT_COST, result.model_dump())
        return result
    except Exception as e:
        logger.error(f"Cost evaluation failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
