"""
Bayesian Belief Network for Infrastructure Risk Assessment
Predicts failure probability P(f|s,a), cascade risk, and SLA breach probability.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

import numpy as np

from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, StateVector
)

logger = logging.getLogger("aadct.risk_agent.bayesian")


class BayesianRiskNetwork:
    """
    Bayesian Belief Network for failure prediction.

    Network structure:
        ServiceState → FailureProbability
        ActionType → ActionEffect → FailureProbability
        ServiceLoad → CascadeRisk
        Dependencies → CascadeRisk
        FailureProbability + CascadeRisk → OverallRisk

    Uses conditional probability tables learned from historical data.
    Falls back to expert-defined priors when historical data is insufficient.
    """

    def __init__(
        self,
        failure_threshold: float = 0.7,
        sla_breach_threshold: float = 0.8,
        max_cascade_depth: int = 5,
    ):
        self.failure_threshold = failure_threshold
        self.sla_breach_threshold = sla_breach_threshold
        self.max_cascade_depth = max_cascade_depth

        # Conditional probability tables (CPTs) — expert priors
        # P(failure | service_health_level)
        self._cpt_failure_given_health = {
            "critical": 0.85,
            "degraded": 0.45,
            "warning": 0.15,
            "healthy": 0.02,
        }

        # P(action_success | action, service_health)
        self._cpt_action_success = {
            ActionType.SCALE: {"critical": 0.3, "degraded": 0.7, "warning": 0.9, "healthy": 0.95},
            ActionType.RESTART: {"critical": 0.5, "degraded": 0.75, "warning": 0.85, "healthy": 0.95},
            ActionType.THROTTLE: {"critical": 0.6, "degraded": 0.8, "warning": 0.9, "healthy": 0.95},
            ActionType.ROLLBACK: {"critical": 0.4, "degraded": 0.65, "warning": 0.8, "healthy": 0.90},
            ActionType.ISOLATE: {"critical": 0.7, "degraded": 0.85, "warning": 0.9, "healthy": 0.95},
            ActionType.NOOP: {"critical": 0.05, "degraded": 0.4, "warning": 0.7, "healthy": 0.95},
        }

        # P(cascade | out_degree, health_level)
        self._cascade_base_rates = {
            "critical": 0.6,
            "degraded": 0.3,
            "warning": 0.1,
            "healthy": 0.01,
        }

        # Historical failure counts for Bayesian updating
        self._failure_history: Dict[str, Dict[str, int]] = {}
        self._success_history: Dict[str, Dict[str, int]] = {}

    async def evaluate(
        self,
        state_vector: StateVector,
        anomaly_state: Optional[AnomalyState] = None,
        proposed_action: Optional[ActionType] = None,
        target_service: Optional[str] = None,
        dep_graph: Optional[Dict] = None,
    ) -> AgentOutput:
        """
        Evaluate risk for the current state and optional proposed action.
        Produces P(failure | state, action) for each action type.
        """
        if not state_vector.services:
            return self._empty_output("No services to evaluate")

        # Find the most concerning service
        if target_service and target_service in state_vector.services:
            primary_service = target_service
        else:
            primary_service = self._find_highest_risk_service(state_vector)

        metrics = state_vector.services[primary_service]

        # 1. Assess service health level
        health_level = self._assess_health(metrics)

        # 2. Compute base failure probability
        p_failure = self._compute_failure_probability(
            primary_service, health_level, metrics
        )

        # 3. Evaluate cascade risk
        cascade_risk = self._compute_cascade_risk(
            primary_service, health_level, dep_graph
        )

        # 4. Evaluate all actions and find safest
        action_risks = {}
        for action in ActionType:
            if action == ActionType.NOOP:
                continue
            p_success = self._compute_action_risk(action, health_level)
            action_risks[action] = 1.0 - p_success

        # Find the action with lowest risk
        if proposed_action and proposed_action in action_risks:
            best_action = proposed_action
        else:
            best_action = min(action_risks, key=action_risks.get)

        action_risk = action_risks.get(best_action, 0.5)

        # 5. Compute SLA breach probability
        sla_breach_prob = self._compute_sla_breach_probability(metrics)

        # 6. Overall risk score
        overall_risk = (
            0.35 * p_failure +
            0.25 * cascade_risk +
            0.20 * action_risk +
            0.20 * sla_breach_prob
        )

        # 7. Anomaly-adjusted risk
        if anomaly_state:
            anomaly_boost = sum(
                abs(a.anomaly_score) for a in anomaly_state.anomalies if a.is_anomalous
            ) / max(len(anomaly_state.anomalies), 1)
            overall_risk = min(overall_risk + anomaly_boost * 0.15, 1.0)

        # Build reasoning
        reasoning = (
            f"Bayesian risk assessment for '{primary_service}' "
            f"(health={health_level}): "
            f"P(failure)={p_failure:.3f}, "
            f"P(cascade)={cascade_risk:.3f}, "
            f"P(action_risk|{best_action.value})={action_risk:.3f}, "
            f"P(SLA_breach)={sla_breach_prob:.3f}. "
            f"Overall risk={overall_risk:.3f}. "
            f"Recommended safest action: {best_action.value}."
        )

        return AgentOutput(
            agent_name="risk-agent",
            agent_type="risk",
            action=best_action,
            target_service=primary_service,
            confidence=float(1.0 - overall_risk),
            utility=float(1.0 - action_risk),
            risk=float(overall_risk),
            cost=0.0,
            compliance_score=1.0,
            reasoning_trace=reasoning,
            metadata={
                "health_level": health_level,
                "p_failure": p_failure,
                "cascade_risk": cascade_risk,
                "sla_breach_prob": sla_breach_prob,
                "action_risks": {k.value: v for k, v in action_risks.items()},
                "multi_horizon": {
                    "1m": p_failure * 0.8,
                    "5m": p_failure * 1.0,
                    "15m": p_failure * 0.6 + cascade_risk * 0.4,
                },
            },
        )

    def _assess_health(self, metrics) -> str:
        """Classify service health level."""
        score = (
            (metrics.cpu_usage / 100.0) * 0.25 +
            (metrics.memory_usage / 100.0) * 0.20 +
            (min(metrics.latency_p99, 2000) / 2000.0) * 0.25 +
            (metrics.error_rate / 100.0) * 0.30
        )

        if score > 0.75:
            return "critical"
        elif score > 0.50:
            return "degraded"
        elif score > 0.25:
            return "warning"
        return "healthy"

    def _compute_failure_probability(
        self, service: str, health_level: str, metrics
    ) -> float:
        """Compute P(failure | state) using Bayesian inference."""
        # Prior from CPT
        prior = self._cpt_failure_given_health[health_level]

        # Bayesian update with historical data
        history = self._failure_history.get(service, {})
        successes = self._success_history.get(service, {})

        alpha = history.get(health_level, 1)  # pseudo-count for failures
        beta = successes.get(health_level, 1)  # pseudo-count for successes

        # Beta-Binomial posterior mean
        posterior = (alpha + prior * 10) / (alpha + beta + 10)

        # Adjust for specific metrics
        if metrics.error_rate > 30:
            posterior = min(posterior + 0.2, 1.0)
        if metrics.restart_count > 3:
            posterior = min(posterior + 0.15, 1.0)

        return float(min(max(posterior, 0.0), 1.0))

    def _compute_cascade_risk(
        self,
        service: str,
        health_level: str,
        dep_graph: Optional[Dict],
    ) -> float:
        """Compute cascade failure probability."""
        base_rate = self._cascade_base_rates[health_level]

        if not dep_graph:
            return base_rate * 0.5  # Lower without topology info

        # Count downstream services
        downstream = dep_graph.get(service, [])
        num_downstream = len(downstream)

        # Cascade risk increases with number of dependents
        topology_factor = min(num_downstream / 10.0, 1.0)

        # Recursive cascade depth estimation
        depth = self._estimate_cascade_depth(service, dep_graph, set(), 0)
        depth_factor = min(depth / self.max_cascade_depth, 1.0)

        cascade_risk = base_rate * (1.0 + topology_factor + depth_factor) / 3.0
        return float(min(cascade_risk, 1.0))

    def _estimate_cascade_depth(
        self,
        service: str,
        dep_graph: Dict,
        visited: set,
        current_depth: int,
    ) -> int:
        """Estimate maximum cascade depth via DFS."""
        if current_depth >= self.max_cascade_depth:
            return current_depth
        if service in visited:
            return current_depth

        visited.add(service)
        max_depth = current_depth

        for downstream in dep_graph.get(service, []):
            depth = self._estimate_cascade_depth(
                downstream, dep_graph, visited, current_depth + 1
            )
            max_depth = max(max_depth, depth)

        return max_depth

    def _compute_action_risk(self, action: ActionType, health_level: str) -> float:
        """Compute P(success | action, health_level)."""
        return self._cpt_action_success.get(action, {}).get(health_level, 0.5)

    def _compute_sla_breach_probability(self, metrics) -> float:
        """Estimate SLA breach probability."""
        # Based on current metrics trajectory
        latency_factor = min(metrics.latency_p99 / 500.0, 1.0)
        error_factor = min(metrics.error_rate / 5.0, 1.0)
        availability_factor = min(metrics.error_rate / 0.1, 1.0) if metrics.error_rate > 0.1 else 0.0

        sla_risk = (
            0.40 * latency_factor +
            0.35 * error_factor +
            0.25 * availability_factor
        )
        return float(min(sla_risk, 1.0))

    def _find_highest_risk_service(self, state_vector: StateVector) -> str:
        """Find the service with highest risk indicators."""
        worst_service = None
        worst_score = -1.0

        for name, metrics in state_vector.services.items():
            score = (
                metrics.error_rate / 100.0 * 0.4 +
                metrics.cpu_usage / 100.0 * 0.2 +
                min(metrics.latency_p99, 2000) / 2000.0 * 0.3 +
                metrics.saturation / 100.0 * 0.1
            )
            if score > worst_score:
                worst_score = score
                worst_service = name

        return worst_service or list(state_vector.services.keys())[0]

    def _empty_output(self, reason: str) -> AgentOutput:
        return AgentOutput(
            agent_name="risk-agent",
            agent_type="risk",
            action=ActionType.NOOP,
            target_service="none",
            confidence=0.0,
            utility=0.0,
            risk=0.0,
            cost=0.0,
            compliance_score=1.0,
            reasoning_trace=reason,
        )

    def update_history(self, service: str, health_level: str, failed: bool) -> None:
        """Update Bayesian priors with new observation."""
        if failed:
            if service not in self._failure_history:
                self._failure_history[service] = {}
            self._failure_history[service][health_level] = (
                self._failure_history[service].get(health_level, 0) + 1
            )
        else:
            if service not in self._success_history:
                self._success_history[service] = {}
            self._success_history[service][health_level] = (
                self._success_history[service].get(health_level, 0) + 1
            )
