"""
Constrained Markov Decision Process (CMDP) Formulation
Defines the state, action, reward, and constraint functions
for the autonomous infrastructure control problem.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from shared.schemas import ActionType, AgentOutput, StateVector

logger = logging.getLogger("aadct.orchestrator.cmdp")


@dataclass
class CMDPConfig:
    """Configuration for the CMDP formulation."""
    # Reward weights
    uptime_weight: float = 0.40
    cost_weight: float = 0.25
    latency_weight: float = 0.20
    compliance_weight: float = 0.15

    # Constraints
    budget_limit: float = 100.0       # $/hour
    latency_threshold: float = 200.0  # p99 ms
    compliance_minimum: float = 0.95  # score
    max_error_rate: float = 5.0       # %

    # Discount
    gamma: float = 0.99


class CMDPEnvironment:
    """
    Constrained MDP environment for infrastructure control.

    State: S_t = normalized feature vector from telemetry
    Actions: A = {scale, restart, throttle, rollback, isolate}
    Reward: R(s,a) = α·uptime_gain + β·cost_savings + γ·latency_reduction + δ·compliance
    Constraints:
        C1: budget_used ≤ budget_limit
        C2: p99_latency ≤ latency_threshold
        C3: compliance_score ≥ compliance_minimum
    """

    ACTIONS = [
        ActionType.SCALE,
        ActionType.RESTART,
        ActionType.THROTTLE,
        ActionType.ROLLBACK,
        ActionType.ISOLATE,
    ]

    def __init__(self, config: Optional[CMDPConfig] = None):
        self.config = config or CMDPConfig()
        self.action_dim = len(self.ACTIONS)
        self._step_count = 0

    def compute_reward(
        self,
        state: StateVector,
        action: ActionType,
        agent_outputs: List[AgentOutput],
    ) -> float:
        """
        Compute reward R(s, a) based on expected improvement.
        Uses agent outputs for informed reward estimation.
        """
        # Aggregate agent utilities
        avg_utility = np.mean([a.utility for a in agent_outputs]) if agent_outputs else 0.5
        avg_risk = np.mean([a.risk for a in agent_outputs]) if agent_outputs else 0.5
        avg_confidence = np.mean([a.confidence for a in agent_outputs]) if agent_outputs else 0.5

        # Uptime component: how much we expect to improve availability
        uptime_gain = avg_utility * (1.0 - state.global_error_rate / 100.0)

        # Cost efficiency: action cost vs benefit
        action_cost_ratio = self._get_action_cost_factor(action, agent_outputs)
        cost_efficiency = 1.0 - action_cost_ratio

        # Latency improvement: expected latency reduction
        latency_factor = 1.0 - min(state.global_latency_p99 / 1000.0, 1.0)

        # Compliance: from critic agent
        compliance_scores = [
            a.compliance_score for a in agent_outputs if a.agent_type == "critic"
        ]
        compliance = np.mean(compliance_scores) if compliance_scores else 1.0

        # Risk penalty
        risk_penalty = avg_risk * 0.3

        # Weighted reward
        reward = (
            self.config.uptime_weight * uptime_gain +
            self.config.cost_weight * cost_efficiency +
            self.config.latency_weight * latency_factor +
            self.config.compliance_weight * compliance -
            risk_penalty
        )

        # Confidence bonus: higher confidence = more reliable reward estimate
        reward *= (0.7 + 0.3 * avg_confidence)

        return float(np.clip(reward, -1.0, 1.0))

    def compute_constraints(
        self,
        state: StateVector,
        action: ActionType,
        agent_outputs: List[AgentOutput],
    ) -> Dict[str, Tuple[float, float, bool]]:
        """
        Compute constraint values and check satisfaction.

        Returns dict of {constraint_name: (current_value, limit, satisfied)}
        """
        # C1: Budget constraint
        action_costs = [a.cost for a in agent_outputs if a.cost > 0]
        estimated_cost = sum(action_costs) if action_costs else 0.0
        budget_satisfied = estimated_cost <= self.config.budget_limit

        # Self-healing actions bypass latency/error constraints (Self-Healing Loop)
        healing_actions = {ActionType.SCALE, ActionType.RESTART, ActionType.ROLLBACK}
        is_healing = action in healing_actions

        # C2: Latency constraint
        latency_satisfied = (state.global_latency_p99 <= self.config.latency_threshold) or is_healing

        # C3: Compliance constraint
        compliance_scores = [
            a.compliance_score for a in agent_outputs
        ]
        min_compliance = min(compliance_scores) if compliance_scores else 1.0
        compliance_satisfied = min_compliance >= self.config.compliance_minimum

        # C4: Error rate constraint
        error_satisfied = (state.global_error_rate <= self.config.max_error_rate) or is_healing

        return {
            "budget": (estimated_cost, self.config.budget_limit, budget_satisfied),
            "latency": (state.global_latency_p99, self.config.latency_threshold, latency_satisfied),
            "compliance": (min_compliance, self.config.compliance_minimum, compliance_satisfied),
            "error_rate": (state.global_error_rate, self.config.max_error_rate, error_satisfied),
        }

    def compute_constraint_costs(
        self,
        state: StateVector,
        action: ActionType,
        agent_outputs: List[AgentOutput],
    ) -> Dict[str, float]:
        """
        Compute constraint cost signals for Lagrangian PPO.
        Positive value = constraint violated by that amount.
        """
        constraints = self.compute_constraints(state, action, agent_outputs)

        costs = {}
        for name, (current, limit, satisfied) in constraints.items():
            if name in ("compliance",):
                # For minimum constraints: cost = max(0, limit - current)
                costs[name] = max(0.0, limit - current)
            else:
                # For maximum constraints: cost = max(0, current - limit)
                costs[name] = max(0.0, current - limit)

        return costs

    def get_feasible_actions(
        self,
        state: StateVector,
        agent_outputs: List[AgentOutput],
    ) -> List[ActionType]:
        """
        Determine feasible action set F based on current constraints.
        Excludes actions that would definitely violate hard constraints.
        """
        feasible = []

        for action in self.ACTIONS:
            is_feasible = True

            # Check if any agent rated this action as extremely risky
            action_risks = [
                a.risk for a in agent_outputs if a.action == action
            ]
            if action_risks and max(action_risks) > 0.95:
                is_feasible = False

            # Check compliance
            action_compliance = [
                a.compliance_score for a in agent_outputs
                if a.action == action and a.agent_type == "critic"
            ]
            if action_compliance and min(action_compliance) < 0.5:
                is_feasible = False

            if is_feasible:
                feasible.append(action)

        # Always include NOOP as fallback
        if not feasible:
            feasible = [ActionType.NOOP]

        return feasible

    def state_to_vector(self, state: StateVector) -> np.ndarray:
        """Convert state vector to fixed-size numpy array for policy network."""
        if state.feature_vector:
            vec = np.array(state.feature_vector, dtype=np.float32)
        else:
            vec = np.array([
                state.global_cpu_avg / 100.0,
                state.global_memory_avg / 100.0,
                state.global_error_rate / 100.0,
                min(state.global_latency_p99 / 1000.0, 1.0),
                state.total_services / 100.0,
                state.unhealthy_services / max(state.total_services, 1),
            ], dtype=np.float32)

        # Pad or truncate to fixed size
        target_size = 64
        if len(vec) < target_size:
            vec = np.pad(vec, (0, target_size - len(vec)))
        elif len(vec) > target_size:
            vec = vec[:target_size]

        return vec

    def _get_action_cost_factor(
        self, action: ActionType, agent_outputs: List[AgentOutput]
    ) -> float:
        """Get normalized cost factor for an action."""
        costs = [a.cost for a in agent_outputs if a.action == action and a.cost > 0]
        if not costs:
            # Default cost factors
            defaults = {
                ActionType.SCALE: 0.6,
                ActionType.RESTART: 0.1,
                ActionType.THROTTLE: 0.05,
                ActionType.ROLLBACK: 0.3,
                ActionType.ISOLATE: 0.15,
            }
            return defaults.get(action, 0.2)
        return min(sum(costs) / self.config.budget_limit, 1.0)
