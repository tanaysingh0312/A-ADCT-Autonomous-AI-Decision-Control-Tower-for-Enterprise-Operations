"""
Multi-Agent Decision Fusion
Aggregates outputs from all reasoning agents using state-dependent weighting.
Implements: D(a) = Σ w_j(s) · φ_j(a) and a* = argmax_{a ∈ F} D(a)
"""

from __future__ import annotations

import logging
from typing import Dict, List, Tuple

import numpy as np

from shared.schemas import ActionType, AgentOutput, StateVector

logger = logging.getLogger("aadct.orchestrator.fusion")


class DecisionFusion:
    """
    Fuses multi-agent outputs into a single decision.

    Decision function: D(a) = Σ w_j(s) · φ_j(a)
    Selection: a* = argmax_{a ∈ F} D(a)

    Where:
    - w_j(s) are state-dependent weights for agent j
    - φ_j(a) is agent j's score for action a
    """

    def __init__(self):
        # Base weights for each agent type (Critic strictly capped < 20% per paper specification)
        self._base_weights = {
            "operations": 0.35,
            "risk": 0.30,
            "cost": 0.20,
            "critic": 0.15,
        }

    def fuse(
        self,
        agent_outputs: List[AgentOutput],
        state: StateVector,
        feasible_actions: List[ActionType],
    ) -> Tuple[ActionType, str, float, Dict]:
        """
        Fuse agent outputs to select optimal action.

        Returns:
            (best_action, target_service, fused_score, details)
        """
        if not agent_outputs:
            return ActionType.NOOP, "none", 0.0, {"reason": "no agent outputs"}

        # 1. Compute state-dependent weights
        weights = self._compute_weights(agent_outputs, state)

        # 2. Score each feasible action
        action_scores: Dict[ActionType, Dict] = {}

        for action in feasible_actions:
            score_components = {}

            for output in agent_outputs:
                agent_type = output.agent_type
                w = weights.get(agent_type, 0.1)

                # φ_j(a): agent's score for this action
                if output.action == action:
                    phi = (
                        output.confidence * 0.3 +
                        output.utility * 0.3 +
                        (1.0 - output.risk) * 0.2 +
                        output.compliance_score * 0.2
                    )
                else:
                    # Penalize if agent recommended a different action
                    phi = 0.1 * output.confidence

                weighted_phi = w * phi
                score_components[agent_type] = {
                    "weight": w,
                    "phi": phi,
                    "weighted_phi": weighted_phi,
                }

            # D(a) = Σ w_j · φ_j(a)
            total_score = sum(c["weighted_phi"] for c in score_components.values())
            action_scores[action] = {
                "total_score": total_score,
                "components": score_components,
            }

        # 3. Select a* = argmax_{a ∈ F} D(a)
        best_action = max(action_scores, key=lambda a: action_scores[a]["total_score"])
        best_score = action_scores[best_action]["total_score"]

        # 4. Determine target service (majority vote from agents)
        target_service = self._determine_target_service(agent_outputs, best_action)

        details = {
            "weights": weights,
            "action_scores": {
                a.value: s["total_score"] for a, s in action_scores.items()
            },
            "selected_action": best_action.value,
            "fused_score": best_score,
        }

        logger.info(
            f"Decision fusion: {best_action.value} on '{target_service}' "
            f"(score={best_score:.4f})"
        )

        return best_action, target_service, best_score, details

    def _compute_weights(
        self,
        agent_outputs: List[AgentOutput],
        state: StateVector,
    ) -> Dict[str, float]:
        """
        Compute state-dependent weights w_j(s) for each agent.
        Adjusts based on what the current state demands.
        """
        weights = dict(self._base_weights)

        # Adjust based on system state
        if state.global_error_rate > 10:
            # High errors → operations and risk agents more important
            weights["operations"] *= 1.3
            weights["risk"] *= 1.2
            weights["cost"] *= 0.7

        if state.global_latency_p99 > 500:
            # High latency → operations most important
            weights["operations"] *= 1.2

        if state.unhealthy_services > state.total_services * 0.3:
            # Many unhealthy services → escalate risk weight
            weights["risk"] *= 1.4
            weights["cost"] *= 0.8

        # Adjust based on agent confidence
        for output in agent_outputs:
            agent_type = output.agent_type
            if agent_type in weights:
                # Higher confidence → higher weight
                weights[agent_type] *= (0.5 + 0.5 * output.confidence)

        # Normalize to sum to 1
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}

        # Formal safety guarantee (Eq. 12-13): Critic Agent (LLM/RAG) weight STRICTLY capped < 20%
        if weights.get("critic", 0.0) > 0.199:
            excess = weights["critic"] - 0.199
            weights["critic"] = 0.199
            # Redistribute excess proportionally among deterministic agents
            other_total = sum(v for k, v in weights.items() if k != "critic")
            if other_total > 0:
                for k in weights:
                    if k != "critic":
                        weights[k] += excess * (weights[k] / other_total)

        return weights

    def _determine_target_service(
        self,
        agent_outputs: List[AgentOutput],
        selected_action: ActionType,
    ) -> str:
        """Determine target service via weighted voting."""
        service_votes: Dict[str, float] = {}

        for output in agent_outputs:
            if output.target_service in ("none", "all"):
                continue
            weight = output.confidence * output.utility
            service_votes[output.target_service] = (
                service_votes.get(output.target_service, 0.0) + weight
            )

        if service_votes:
            return max(service_votes, key=service_votes.get)
        return "unknown"
