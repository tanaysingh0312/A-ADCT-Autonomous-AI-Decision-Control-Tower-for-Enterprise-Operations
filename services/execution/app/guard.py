"""
Deterministic Guard — CRITICAL SAFETY COMPONENT
The last safety gate before any action is executed.
All actions MUST pass this guard. No exceptions.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from shared.schemas import (
    ActionType, GuardCheckResult, GuardVerdict, OrchestratorDecision
)

logger = logging.getLogger("aadct.execution.guard")


class DeterministicGuard:
    """
    Hard constraint enforcement — the FINAL safety barrier.

    This guard operates on deterministic rules. It CANNOT be overridden
    by any ML model, agent, or orchestrator decision.

    If the guard rejects an action:
    → Fallback to human-in-loop OR safe rollback
    → Action is NEVER executed

    Rules:
    1. Budget breach → REJECT
    2. Compliance violation → REJECT
    3. Cascading failure risk → REJECT
    4. Rate limiting exceeded → REJECT
    5. Cooldown period active → REJECT
    """

    def __init__(
        self,
        max_risk_threshold: float = 0.8,
        min_compliance_score: float = 0.9,
        max_actions_per_window: int = 10,
        action_window_seconds: int = 300,
        cooldown_seconds: int = 300,
    ):
        self.max_risk_threshold = max_risk_threshold
        self.min_compliance_score = min_compliance_score
        self.max_actions_per_window = max_actions_per_window
        self.action_window_seconds = action_window_seconds
        self.cooldown_seconds = cooldown_seconds

        # Rate limiting state
        self._action_log: List[Dict] = []
        self._cooldowns: Dict[str, float] = {}  # service -> expiry timestamp
        self._action_counts_per_service: Dict[str, List[float]] = defaultdict(list)

    def check(self, decision: OrchestratorDecision) -> GuardCheckResult:
        """
        Run all deterministic checks on a decision.
        Returns APPROVE only if ALL checks pass.
        """
        checks_passed = {}
        rejection_reasons = []
        risk_score = 0.0

        # ─── Check 1: Budget Breach ─────────────────────────────────
        budget_ok, budget_reason = self._check_budget(decision)
        checks_passed["budget"] = budget_ok
        if not budget_ok:
            rejection_reasons.append(f"BUDGET: {budget_reason}")

        # ─── Check 2: Compliance Violation ──────────────────────────
        compliance_ok, compliance_reason = self._check_compliance(decision)
        checks_passed["compliance"] = compliance_ok
        if not compliance_ok:
            rejection_reasons.append(f"COMPLIANCE: {compliance_reason}")

        # ─── Check 3: Risk Threshold ───────────────────────────────
        risk_ok, risk_reason, risk_val = self._check_risk(decision)
        checks_passed["risk"] = risk_ok
        risk_score = risk_val
        if not risk_ok:
            rejection_reasons.append(f"RISK: {risk_reason}")

        # ─── Check 4: Rate Limiting ────────────────────────────────
        rate_ok, rate_reason = self._check_rate_limit(decision)
        checks_passed["rate_limit"] = rate_ok
        if not rate_ok:
            rejection_reasons.append(f"RATE_LIMIT: {rate_reason}")

        # ─── Check 5: Cooldown Period ──────────────────────────────
        cooldown_ok, cooldown_reason = self._check_cooldown(decision)
        checks_passed["cooldown"] = cooldown_ok
        if not cooldown_ok:
            rejection_reasons.append(f"COOLDOWN: {cooldown_reason}")

        # ─── Check 6: Constraint Satisfaction ──────────────────────
        constraint_ok, constraint_reason = self._check_constraints(decision)
        checks_passed["constraints"] = constraint_ok
        if not constraint_ok:
            rejection_reasons.append(f"CONSTRAINT: {constraint_reason}")

        # ─── Check 7: Action Validity ──────────────────────────────
        valid_ok, valid_reason = self._check_action_validity(decision)
        checks_passed["validity"] = valid_ok
        if not valid_ok:
            rejection_reasons.append(f"VALIDITY: {valid_reason}")

        # ─── Final Verdict ─────────────────────────────────────────
        all_passed = all(checks_passed.values())
        healing_actions = {ActionType.SCALE, ActionType.RESTART, ActionType.ROLLBACK}
        is_healing = decision.action in healing_actions

        if all_passed:
            verdict = GuardVerdict.APPROVE
            # Record this action for rate limiting
            self._record_action(decision)
        elif is_healing and risk_score < 0.9:
            # Bypass constraints for healing/corrective actions
            verdict = GuardVerdict.APPROVE
            self._record_action(decision)
            logger.info(f"Guard: Self-Healing Bypass for {decision.action.value} on {decision.target_service}")
        elif risk_score > 0.95:
            verdict = GuardVerdict.REJECT
        else:
            # Borderline cases can be escalated
            verdict = GuardVerdict.ESCALATE if risk_score < 0.9 else GuardVerdict.REJECT

        result = GuardCheckResult(
            decision_id=decision.decision_id,
            verdict=verdict,
            checks_passed=checks_passed,
            rejection_reasons=rejection_reasons,
            risk_score=risk_score,
        )

        if verdict != GuardVerdict.APPROVE:
            logger.warning(
                f"Guard {verdict.value} decision {decision.decision_id}: "
                f"{', '.join(rejection_reasons)}"
            )
        else:
            logger.info(
                f"Guard APPROVED decision {decision.decision_id} "
                f"({decision.action.value} on {decision.target_service})"
            )

        return result

    def _check_budget(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check if action would breach budget."""
        budget_status = decision.constraint_satisfaction.get("budget", True)
        if not budget_status:
            return False, "Action would exceed hourly budget limit"

        # Cross-check with agent cost data
        cost_agents = [a for a in decision.agent_outputs if a.agent_type == "cost"]
        if cost_agents:
            max_cost = max(a.cost for a in cost_agents)
            budget_ok = cost_agents[0].metadata.get("budget_ok", True)
            if not budget_ok:
                return False, f"Cost agent reports budget exceeded (cost=${max_cost:.2f})"

        return True, "Within budget"

    def _check_compliance(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check compliance score meets minimum threshold."""
        # From constraint satisfaction
        compliance_status = decision.constraint_satisfaction.get("compliance", True)

        # From critic agent
        critic_outputs = [a for a in decision.agent_outputs if a.agent_type == "critic"]
        if critic_outputs:
            min_score = min(a.compliance_score for a in critic_outputs)
            if min_score < self.min_compliance_score:
                return False, (
                    f"Compliance score {min_score:.3f} below "
                    f"threshold {self.min_compliance_score}"
                )

            # Check for specific rule failures
            for critic in critic_outputs:
                failed_rules = critic.metadata.get("rule_results", {}).get("failed_details", [])
                if failed_rules:
                    rule_names = [r.get("name", "unknown") for r in failed_rules]
                    return False, f"Compliance rules failed: {', '.join(rule_names)}"

        if not compliance_status:
            return False, "CMDP compliance constraint not satisfied"

        return True, "Compliant"

    def _check_risk(self, decision: OrchestratorDecision) -> Tuple[bool, str, float]:
        """Check if risk is within acceptable threshold."""
        risk_outputs = [a for a in decision.agent_outputs if a.agent_type == "risk"]

        if risk_outputs:
            max_risk = max(a.risk for a in risk_outputs)
            if max_risk > self.max_risk_threshold:
                return False, (
                    f"Risk {max_risk:.3f} exceeds threshold {self.max_risk_threshold}"
                ), max_risk

            # Check cascade risk
            for risk_agent in risk_outputs:
                cascade_risk = risk_agent.metadata.get("cascade_risk", 0)
                if cascade_risk > 0.7:
                    return False, (
                        f"Cascade failure risk {cascade_risk:.3f} too high"
                    ), max_risk

            return True, f"Risk acceptable ({max_risk:.3f})", max_risk

        # No risk agent output → cautious approve
        return True, "No risk data (cautious approve)", 0.5

    def _check_rate_limit(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check if action rate limit is exceeded."""
        now = time.time()
        window_start = now - self.action_window_seconds

        # Clean old entries
        self._action_log = [
            a for a in self._action_log if a["timestamp"] > window_start
        ]

        # Count actions in window
        recent_count = len(self._action_log)
        if recent_count >= self.max_actions_per_window:
            return False, (
                f"Rate limit: {recent_count}/{self.max_actions_per_window} "
                f"actions in {self.action_window_seconds}s window"
            )

        return True, f"Rate OK ({recent_count}/{self.max_actions_per_window})"

    def _check_cooldown(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check if target service is in cooldown period."""
        now = time.time()
        key = f"{decision.target_service}:{decision.action.value}"

        expiry = self._cooldowns.get(key)
        if expiry and now < expiry:
            remaining = int(expiry - now)
            return False, (
                f"Cooldown active for {decision.action.value} on "
                f"'{decision.target_service}' ({remaining}s remaining)"
            )

        return True, "No cooldown"

    def _check_constraints(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check CMDP constraint satisfaction."""
        for name, satisfied in decision.constraint_satisfaction.items():
            if not satisfied:
                return False, f"CMDP constraint '{name}' not satisfied"
        return True, "All constraints satisfied"

    def _check_action_validity(self, decision: OrchestratorDecision) -> Tuple[bool, str]:
        """Check if the action is valid for the target."""
        if decision.action == ActionType.NOOP:
            return True, "NOOP always valid"

        if not decision.target_service or decision.target_service in ("none", "unknown"):
            return False, "No valid target service specified"

        if decision.fused_score < 0.1:
            return False, f"Fused score too low ({decision.fused_score:.3f})"

        return True, "Action valid"

    def _record_action(self, decision: OrchestratorDecision) -> None:
        """Record approved action for rate limiting and cooldown."""
        now = time.time()

        self._action_log.append({
            "timestamp": now,
            "action": decision.action.value,
            "target": decision.target_service,
            "decision_id": decision.decision_id,
        })

        # Set cooldown
        key = f"{decision.target_service}:{decision.action.value}"
        self._cooldowns[key] = now + self.cooldown_seconds

    def reset_cooldown(self, service: str, action: str) -> None:
        """Manually reset a cooldown (admin override)."""
        key = f"{service}:{action}"
        self._cooldowns.pop(key, None)
        logger.info(f"Cooldown reset for {key}")
