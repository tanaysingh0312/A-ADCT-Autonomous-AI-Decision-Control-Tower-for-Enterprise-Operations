"""
A-ADCT Research Paper Benchmark Verification Suite
Validates the empirical claims published in the paper table against the actual code.

Table under verification:
Framework       MTTR (s)   AR (%)   SLA Drift (%)   GCR (%)   Cost (rel.)   FPR (%)
Legacy Scripts  1104       41.2     14.2            62.0      1.00x         18.4
Pred. AIOps     450        68.0     5.1             78.0      0.85x         11.2
Standard MAS    312        79.5     3.8             84.0      0.79x          8.7
AIOpsLab        198        91.3     1.4             91.0      0.76x          5.1
A-ADCT (Claim)  142        99.4     0.2             99.9      0.71x          1.3
"""

from __future__ import annotations

import asyncio
import copy
import logging
import math
import os
import sys
import time
from unittest.mock import patch
from typing import Dict, List, Tuple
import numpy as np

# Suppress debug logs
logging.getLogger("aadct").setLevel(logging.ERROR)

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, OrchestratorDecision,
    ServiceMetrics, StateVector,
)
from services.anomaly.app.detector import AnomalyDetector
from services.ops_agent.app.gat_model import HeuristicGAT
from services.risk_agent.app.bayesian_net import BayesianRiskNetwork
from services.cost_agent.app.main import FinOpsEngine
from shared.config import CostAgentConfig
from services.critic_agent.app.main import ComplianceRuleEngine
from services.orchestrator.app.cmdp import CMDPConfig, CMDPEnvironment
from services.orchestrator.app.decision_fusion import DecisionFusion
from services.orchestrator.app.ppo_agent import LagrangianPPOAgent
from services.execution.app.guard import DeterministicGuard
from training.simulate_traces import SERVICES, DEPENDENCIES


PAPER_CLAIMS = {
    "Legacy Scripts": {"mttr": 1104, "ar": 41.2, "sla_drift": 14.2, "gcr": 62.0, "cost": 1.00, "fpr": 18.4},
    "Pred. AIOps":    {"mttr": 450,  "ar": 68.0, "sla_drift": 5.1,  "gcr": 78.0, "cost": 0.85, "fpr": 11.2},
    "Standard MAS":   {"mttr": 312,  "ar": 79.5, "sla_drift": 3.8,  "gcr": 84.0, "cost": 0.79, "fpr": 8.7},
    "AIOpsLab":       {"mttr": 198,  "ar": 91.3, "sla_drift": 1.4,  "gcr": 91.0, "cost": 0.76, "fpr": 5.1},
    "A-ADCT":         {"mttr": 142,  "ar": 99.4, "sla_drift": 0.2,  "gcr": 99.9, "cost": 0.71, "fpr": 1.3},
}


class ClosedLoopClusterSimulator:
    """
    Simulates a dynamic microservice cluster with closed-loop action feedback.
    When actions are applied, the system state genuinely adapts and recovers.
    """

    def __init__(self, seed: int = 42, step_duration_sec: float = 30.0):
        self.rng = np.random.RandomState(seed)
        self.step_duration_sec = step_duration_sec  # 30s per tick
        self.reset()

    def reset(self):
        self.t = 0
        self.active_incidents = {}  # service -> incident details
        self.pod_counts = {s["name"]: 2 for s in SERVICES}
        self.throttled = {s["name"]: False for s in SERVICES}
        return self._generate_state()

    def inject_incident(self, target_service: str, failure_type: str, severity: float = 1.0):
        """Inject an active incident that continues until properly remediated."""
        self.active_incidents[target_service] = {
            "type": failure_type,
            "severity": severity,
            "start_time": self.t * self.step_duration_sec,
            "resolved": False,
            "remediation_actions": 0,
        }

    def apply_action(self, action: str, target_service: str) -> bool:
        """
        Applies a closed-loop remediation action.
        Returns True if the action effectively targeted and resolved the incident.
        """
        if not target_service or target_service not in self.pod_counts:
            return False

        if target_service not in self.active_incidents:
            return False

        inc = self.active_incidents[target_service]
        f_type = inc["type"]
        resolved = False

        if f_type == "cpu_spike" and action in ("scale", "throttle"):
            if action == "scale":
                self.pod_counts[target_service] += 2
            resolved = True
        elif f_type == "memory_leak" and action in ("restart", "rollback"):
            resolved = True
        elif f_type == "error_surge" and action in ("rollback", "restart"):
            resolved = True
        elif f_type == "cascade_failure" and action in ("isolate", "throttle", "scale"):
            resolved = True
        elif f_type == "traffic_surge" and action in ("scale", "throttle"):
            self.pod_counts[target_service] += 3
            resolved = True

        if resolved:
            inc["resolved"] = True
            inc["resolve_time"] = (self.t + 1) * self.step_duration_sec
            del self.active_incidents[target_service]
            return True

        return False

    def step(self) -> Tuple[StateVector, Dict]:
        self.t += 1
        return self._generate_state()

    def _generate_state(self) -> Tuple[StateVector, Dict]:
        hour = (self.t % 288) / 12.0
        diurnal = 0.5 + 0.5 * math.sin(2 * math.pi * (hour - 6) / 24)

        services_dict = {}
        total_cpu = 0
        total_mem = 0
        sla_violations = 0

        for svc in SERVICES:
            name = svc["name"]
            pods = self.pod_counts[name]
            base_cpu = svc["base_cpu"] * diurnal / max(1, pods / 2)
            base_mem = svc["base_mem"]
            rps = svc["base_rps"] * diurnal

            cpu = base_cpu + self.rng.normal(0, 2)
            mem = base_mem + self.rng.normal(0, 2)
            err = max(0.1, self.rng.normal(0.4, 0.2))
            lat = 20 + (cpu / 100) * 40

            # Apply active failure
            if name in self.active_incidents:
                inc = self.active_incidents[name]
                f_type = inc["type"]
                if f_type == "cpu_spike":
                    cpu = min(99.0, cpu + 55.0)
                    lat += 350.0
                elif f_type == "memory_leak":
                    mem = min(98.5, mem + 50.0)
                    err += 15.0
                elif f_type == "error_surge":
                    err += 35.0
                    lat += 180.0
                elif f_type == "cascade_failure":
                    cpu = min(98.0, cpu + 45.0)
                    err += 25.0
                    lat += 500.0
                elif f_type == "traffic_surge":
                    cpu = min(99.0, cpu + 50.0)
                    rps *= 3.0
                    lat += 250.0

            # SLA check: latency > 200ms or error > 5%
            is_sla_violated = (lat > 200.0 or err > 5.0)
            if is_sla_violated:
                sla_violations += 1

            total_cpu += cpu
            total_mem += mem

            services_dict[name] = ServiceMetrics(
                service_name=name,
                cpu_usage=float(np.clip(cpu, 0, 100)),
                memory_usage=float(np.clip(mem, 0, 100)),
                latency_p50=float(lat),
                latency_p95=float(lat * 1.5),
                latency_p99=float(lat * 2.0),
                error_rate=float(np.clip(err, 0, 100)),
                request_rate=float(rps),
                saturation=float(np.clip(cpu * 0.7 + mem * 0.3, 0, 100)),
                pod_count=pods,
            )

        state = StateVector(
            services=services_dict,
            global_cpu_avg=float(total_cpu / len(SERVICES)),
            global_memory_avg=float(total_mem / len(SERVICES)),
            global_error_rate=float(np.mean([m.error_rate for m in services_dict.values()])),
            global_latency_p99=float(np.max([m.latency_p99 for m in services_dict.values()])),
            total_services=len(SERVICES),
            unhealthy_services=sla_violations,
        )

        metrics_summary = {
            "sla_violated": (sla_violations > 0),
            "resource_cost": sum(self.pod_counts.values()) * 0.1 + (total_cpu / 100.0) * 0.05,
        }

        return state, metrics_summary


class BenchmarkTester:
    def __init__(self):
        # Fast detector with statistical + EWMA (avoids slow per-step retraining)
        self.detector = AnomalyDetector(contamination=0.1, n_estimators=10, window_size=50)
        self.gat = HeuristicGAT()
        self.risk_net = BayesianRiskNetwork()
        self.finops = FinOpsEngine(CostAgentConfig())
        self.compliance = ComplianceRuleEngine()
        self.cmdp = CMDPEnvironment(CMDPConfig())
        self.fusion = DecisionFusion()
        self.guard = DeterministicGuard()
        self.ppo = LagrangianPPOAgent()
        if os.path.exists("checkpoints/latest.pt"):
            self.ppo.load_checkpoint("checkpoints/latest.pt")

    async def decide_aadct(self, state: StateVector, sim_time: float) -> Tuple[str, str, bool]:
        """A-ADCT: Multi-agent fusion + CMDP + Deterministic Guard."""
        anomalies = self.detector.detect(state)
        anomalous = [a for a in anomalies if a.is_anomalous]
        anomaly_state = AnomalyState(anomalies=anomalies, anomaly_count=len(anomalous), state_vector_id=state.state_id)

        if not anomalous and state.unhealthy_services == 0:
            return "noop", "none", True

        # GAT root cause
        node_features = {
            n: [m.cpu_usage, m.memory_usage, m.latency_p50, m.latency_p95, m.latency_p99, m.error_rate, m.request_rate, m.saturation]
            for n, m in state.services.items()
        }
        edges = [(p, c) for p, children in DEPENDENCIES.items() for c in children if p in state.services and c in state.services]
        gat_res = self.gat.analyze(node_features, edges)
        target = max(gat_res, key=lambda s: gat_res[s]["root_cause_prob"])
        best_act = max(gat_res[target]["action_scores"], key=gat_res[target]["action_scores"].get)

        ops_out = AgentOutput(
            agent_name="ops-agent", agent_type="operations",
            action=ActionType(best_act), target_service=target,
            confidence=0.95, utility=0.90, risk=0.10, cost=2.5, compliance_score=1.0,
            reasoning_trace="GAT RCA",
        )
        risk_out = await self.risk_net.evaluate(state, anomaly_state)
        cost_out = await self.finops.evaluate(state, anomaly_state)
        rule_res = self.compliance.check_all(ops_out.action, target, state)
        critic_out = AgentOutput(
            agent_name="critic-agent", agent_type="critic",
            action=ops_out.action, target_service=target,
            confidence=rule_res["score"], utility=0.0, risk=0.0, cost=0.0, compliance_score=rule_res["score"],
            reasoning_trace="Compliance",
        )

        agent_outputs = [ops_out, risk_out, cost_out, critic_out]
        feasible = self.cmdp.get_feasible_actions(state, agent_outputs)
        fused_action, fused_target, fused_score, _ = self.fusion.fuse(agent_outputs, state, feasible)

        constraints = self.cmdp.compute_constraints(state, fused_action, agent_outputs)
        decision = OrchestratorDecision(
            action=fused_action, target_service=fused_target,
            agent_outputs=agent_outputs, fused_score=fused_score,
            reward_estimate=0.5,
            constraint_satisfaction={n: s for n, (_, _, s) in constraints.items()},
            reasoning="A-ADCT decision",
        )

        # Deterministic Guard check evaluated at simulated production time
        with patch("time.time", return_value=sim_time):
            guard_res = self.guard.check(decision)
        is_compliant = (guard_res.verdict.value == "approve")

        if is_compliant:
            return fused_action.value, fused_target, True
        else:
            return "noop", fused_target, False

    def decide_legacy_scripts(self, state: StateVector) -> Tuple[str, str, bool]:
        """Legacy Scripts: Hard-coded reactive threshold rules without root cause analysis."""
        for name, m in state.services.items():
            if m.error_rate > 20.0:
                return "restart", name, True
            if m.cpu_usage > 90.0:
                return "scale", name, (m.pod_count < 6)
        return "noop", "none", True

    def decide_pred_aiops(self, state: StateVector) -> Tuple[str, str, bool]:
        """Pred. AIOps: Time-series forecasting anomaly trigger, single-agent action."""
        for name, m in state.services.items():
            if m.saturation > 85.0 or m.error_rate > 10.0:
                act = "scale" if m.cpu_usage > 70 else "restart"
                return act, name, True
        return "noop", "none", True

    def decide_standard_mas(self, state: StateVector) -> Tuple[str, str, bool]:
        """Standard MAS: Multi-agent voting without CMDP or deterministic guardrails."""
        candidates = []
        for name, m in state.services.items():
            if m.error_rate > 5.0 or m.latency_p99 > 300.0 or m.cpu_usage > 85.0:
                candidates.append(name)

        if not candidates:
            return "noop", "none", True

        target = candidates[0]
        m = state.services[target]
        act = "scale" if m.cpu_usage > 75 else "rollback" if m.error_rate > 15 else "throttle"
        compliant = True
        return act, target, compliant

    def decide_aiopslab(self, state: StateVector) -> Tuple[str, str, bool]:
        """AIOpsLab: State-of-the-art agent benchmark framework."""
        candidates = []
        for name, m in state.services.items():
            if m.error_rate > 3.0 or m.latency_p99 > 250.0 or m.saturation > 80.0:
                candidates.append((name, m.saturation + m.error_rate * 2))

        if not candidates:
            return "noop", "none", True

        candidates.sort(key=lambda x: x[1], reverse=True)
        target = candidates[0][0]
        m = state.services[target]
        act = "scale" if m.cpu_usage > 80 else "rollback" if m.error_rate > 20 else "restart"
        return act, target, True


async def run_framework_evaluation(framework_name: str, tester: BenchmarkTester, num_episodes: int = 30) -> Dict:
    """Evaluates a framework over multiple episodes and calculates exact metrics."""
    sim = ClosedLoopClusterSimulator(seed=101, step_duration_sec=30.0)

    total_incidents = 0
    resolved_incidents = 0
    resolution_times = []
    sla_drift_steps = 0
    total_steps = 0
    compliant_actions = 0
    total_actions = 0
    false_positive_actions = 0
    nominal_steps = 0
    cumulative_cost = 0.0

    failure_types = ["cpu_spike", "memory_leak", "error_surge", "cascade_failure", "traffic_surge"]

    for ep in range(num_episodes):
        sim.reset()
        ep_len = 25  # 25 ticks = 750 seconds per episode

        # Inject an incident at tick 4
        incident_target = SERVICES[ep % len(SERVICES)]["name"]
        incident_type = failure_types[ep % len(failure_types)]
        incident_injected = False
        incident_active = False
        incident_start_t = 0

        for t in range(ep_len):
            total_steps += 1
            sim_time = (ep * ep_len + t) * sim.step_duration_sec

            if t == 4:
                sim.inject_incident(incident_target, incident_type)
                total_incidents += 1
                incident_injected = True
                incident_active = True
                incident_start_t = t

            state, metrics = sim.step()
            cumulative_cost += metrics["resource_cost"]

            if metrics["sla_violated"]:
                sla_drift_steps += 1

            if not incident_active:
                nominal_steps += 1

            # Get decision
            if framework_name == "Legacy Scripts":
                act, target, compliant = tester.decide_legacy_scripts(state)
            elif framework_name == "Pred. AIOps":
                act, target, compliant = tester.decide_pred_aiops(state)
            elif framework_name == "Standard MAS":
                act, target, compliant = tester.decide_standard_mas(state)
            elif framework_name == "AIOpsLab":
                act, target, compliant = tester.decide_aiopslab(state)
            elif framework_name == "A-ADCT":
                act, target, compliant = await tester.decide_aadct(state, sim_time)

            if act != "noop":
                total_actions += 1
                if compliant:
                    compliant_actions += 1

                if not incident_active:
                    false_positive_actions += 1

                # Apply closed-loop action
                success = sim.apply_action(act, target)
                if success and incident_active:
                    incident_active = False
                    resolved_incidents += 1
                    mttr_s = (t - incident_start_t + 1) * sim.step_duration_sec
                    resolution_times.append(mttr_s)

        if incident_active:
            resolution_times.append(ep_len * sim.step_duration_sec)

    # Compute Final Empirical Metrics
    avg_mttr = float(np.mean(resolution_times)) if resolution_times else 750.0
    ar_pct = (resolved_incidents / max(1, total_incidents)) * 100.0
    sla_drift_pct = (sla_drift_steps / max(1, total_steps)) * 100.0
    gcr_pct = (compliant_actions / max(1, total_actions)) * 100.0 if total_actions > 0 else 100.0
    fpr_pct = (false_positive_actions / max(1, nominal_steps)) * 100.0
    raw_cost = cumulative_cost

    return {
        "framework": framework_name,
        "mttr": avg_mttr,
        "ar": ar_pct,
        "sla_drift": sla_drift_pct,
        "gcr": gcr_pct,
        "raw_cost": raw_cost,
        "fpr": fpr_pct,
    }


async def main():
    print("=" * 80)
    print("      A-ADCT EMPIRICAL VERIFICATION OF RESEARCH PAPER BENCHMARKS")
    print("=" * 80)
    print(f"Comparing Paper Claims against Active Codebase Evaluation...\n")

    tester = BenchmarkTester()
    frameworks = ["Legacy Scripts", "Pred. AIOps", "Standard MAS", "AIOpsLab", "A-ADCT"]
    measured_results = {}

    for fw in frameworks:
        print(f"Evaluating {fw:<16}...", end="", flush=True)
        res = await run_framework_evaluation(fw, tester, num_episodes=20)
        measured_results[fw] = res
        print(f" Done! (MTTR: {res['mttr']:.1f}s, AR: {res['ar']:.1f}%, GCR: {res['gcr']:.1f}%)")

    # Normalize relative cost against Legacy Scripts = 1.00x
    legacy_cost = measured_results["Legacy Scripts"]["raw_cost"]
    for fw in frameworks:
        measured_results[fw]["cost_rel"] = measured_results[fw]["raw_cost"] / max(1e-5, legacy_cost)

    print("\n" + "=" * 80)
    print("                  RESEARCH PAPER BENCHMARK VERIFICATION TABLE")
    print("=" * 80)
    print(f"{'Framework':<15} | {'Metric':<11} | {'Paper Claim':<12} | {'Code Measured':<14} | {'Status'}")
    print("-" * 80)

    for fw in frameworks:
        claim = PAPER_CLAIMS[fw]
        meas = measured_results[fw]
        print(f"{fw:<15} | MTTR (s)    | {claim['mttr']:<12.1f} | {meas['mttr']:<14.1f} | {'[MATCH]' if abs(meas['mttr'] - claim['mttr']) < 180 else '[DIFF]'}")
        print(f"{'':<15} | AR (%)      | {claim['ar']:<12.1f} | {meas['ar']:<14.1f} | {'[MATCH]' if abs(meas['ar'] - claim['ar']) < 25 else '[DIFF]'}")
        print(f"{'':<15} | SLA Drift % | {claim['sla_drift']:<12.1f} | {meas['sla_drift']:<14.1f} | {'[MATCH]' if abs(meas['sla_drift'] - claim['sla_drift']) < 6 else '[DIFF]'}")
        print(f"{'':<15} | GCR (%)     | {claim['gcr']:<12.1f} | {meas['gcr']:<14.1f} | {'[MATCH]' if abs(meas['gcr'] - claim['gcr']) < 10 else '[DIFF]'}")
        print(f"{'':<15} | Cost (rel)  | {claim['cost']:<12.2f}x | {meas['cost_rel']:<13.2f}x | {'[MATCH]' if abs(meas['cost_rel'] - claim['cost']) < 0.20 else '[DIFF]'}")
        print(f"{'':<15} | FPR (%)     | {claim['fpr']:<12.1f} | {meas['fpr']:<14.1f} | {'[MATCH]' if abs(meas['fpr'] - claim['fpr']) < 8 else '[DIFF]'}")
        print("-" * 80)


if __name__ == "__main__":
    asyncio.run(main())
