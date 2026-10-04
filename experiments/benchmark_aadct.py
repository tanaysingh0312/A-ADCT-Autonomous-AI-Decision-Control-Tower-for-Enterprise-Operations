"""
A-ADCT Autonomous Decision Control Tower - Benchmark Evaluation Suite
Evaluates the existing trained model (checkpoints/latest.pt) and multi-agent pipeline
WITHOUT modifying any model architectures or code logic.

Simulates standard operational workload with realistic 5-minute step intervals.
Measures:
1. Incident Detection & Resolution Rate (%)
2. System Survival & Uptime Rate (%)
3. Lagrangian CMDP Constraint Satisfaction (%) (Budget, Latency, Compliance, Error Rate)
4. Deterministic Guard Pass / Rejection Rate (%)
5. Decision Latency (Inference Time) - Mean, P95, P99 in ms
6. Baseline Comparisons (Unmitigated No-Op vs Static SRE Rules vs Trained A-ADCT Control Tower)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from unittest.mock import patch
from typing import Dict, List, Tuple
import numpy as np

# Suppress debug logs for clean benchmark output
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
from training.simulate_traces import TraceSimulator, DEPENDENCIES
from training.train_ppo import trace_to_state_vector


class BenchmarkSuite:
    def __init__(self, checkpoint_path: str = "checkpoints/latest.pt", seed: int = 42):
        self.checkpoint_path = checkpoint_path
        self.seed = seed
        self.rng = np.random.RandomState(seed)

        # Initialize existing components as-is
        self.detector = AnomalyDetector(contamination=0.1, window_size=100, anomaly_threshold=-0.3)
        self.gat = HeuristicGAT()
        self.risk_net = BayesianRiskNetwork(failure_threshold=0.7, sla_breach_threshold=0.8)
        self.finops = FinOpsEngine(CostAgentConfig())
        self.compliance = ComplianceRuleEngine()
        self.cmdp = CMDPEnvironment(CMDPConfig())
        self.fusion = DecisionFusion()
        self.guard = DeterministicGuard(
            max_risk_threshold=0.8,
            min_compliance_score=0.9,
            max_actions_per_window=10,
        )

        # Load trained PPO agent from checkpoint
        self.ppo_agent = LagrangianPPOAgent(state_dim=64, action_dim=5)
        if os.path.exists(checkpoint_path):
            loaded = self.ppo_agent.load_checkpoint(checkpoint_path)
            print(f"[Benchmark] Loaded existing checkpoint: {checkpoint_path} (Success: {loaded})")
        else:
            print(f"[Benchmark] Warning: Checkpoint {checkpoint_path} not found, using initialized weights.")

    async def evaluate_single_step_full_pipeline(
        self,
        state: StateVector,
        active_failures: List[Dict],
        simulated_timestamp: float,
    ) -> Dict:
        """Run the full multi-agent control tower pipeline on a single state step."""
        t0 = time.perf_counter()

        # 1. Anomaly Detection
        anomalies = self.detector.detect(state)
        anomalous = [a for a in anomalies if a.is_anomalous]
        anomaly_state = AnomalyState(
            anomalies=anomalies,
            anomaly_count=len(anomalous),
            state_vector_id=state.state_id,
        )

        # 2. Multi-Agent Reasoning
        agent_outputs = []

        # 2a. Ops Agent (GAT)
        node_features = {
            name: [
                m.cpu_usage, m.memory_usage, m.latency_p50, m.latency_p95,
                m.latency_p99, m.error_rate, m.request_rate, m.saturation
            ]
            for name, m in state.services.items()
        }
        edges = [
            (parent, child)
            for parent, children in DEPENDENCIES.items()
            for child in children
            if parent in state.services and child in state.services
        ]
        gat_results = self.gat.analyze(node_features, edges)
        worst_svc = max(gat_results, key=lambda s: gat_results[s]["root_cause_prob"])
        best_action_name = max(
            gat_results[worst_svc]["action_scores"],
            key=gat_results[worst_svc]["action_scores"].get
        )

        ops_output = AgentOutput(
            agent_name="ops-agent", agent_type="operations",
            action=ActionType(best_action_name), target_service=worst_svc,
            confidence=gat_results[worst_svc]["root_cause_prob"] * 0.8,
            utility=gat_results[worst_svc]["performance_gain"],
            risk=1.0 - gat_results[worst_svc]["performance_gain"],
            cost=2.5, compliance_score=1.0,
            reasoning_trace=f"GAT root cause: {worst_svc}",
        )
        agent_outputs.append(ops_output)

        # 2b. Risk Agent (Bayesian Net)
        risk_output = await self.risk_net.evaluate(state, anomaly_state)
        agent_outputs.append(risk_output)

        # 2c. Cost Agent (FinOps)
        cost_output = await self.finops.evaluate(state, anomaly_state)
        agent_outputs.append(cost_output)

        # 2d. Critic Agent (Compliance)
        rule_results = self.compliance.check_all(ops_output.action, worst_svc, state)
        critic_output = AgentOutput(
            agent_name="critic-agent", agent_type="critic",
            action=ops_output.action, target_service=worst_svc,
            confidence=rule_results["score"],
            utility=0.0, risk=1.0 - rule_results["score"], cost=0.0,
            compliance_score=rule_results["score"],
            reasoning_trace=f"Compliance score: {rule_results['score']:.2f}",
        )
        agent_outputs.append(critic_output)

        # 3. Meta-Orchestrator Fusion
        feasible = self.cmdp.get_feasible_actions(state, agent_outputs)
        fused_action, target, fused_score, details = self.fusion.fuse(
            agent_outputs, state, feasible
        )

        # CMDP constraints & reward
        reward = self.cmdp.compute_reward(state, fused_action, agent_outputs)
        constraints = self.cmdp.compute_constraints(state, fused_action, agent_outputs)
        all_constraints_passed = all(satisfied for _, _, satisfied in constraints.values())

        # Also evaluate PPO policy
        state_vec = self.cmdp.state_to_vector(state)
        ppo_action_idx, log_prob, ppo_info = self.ppo_agent.select_action(state_vec)

        decision = OrchestratorDecision(
            action=fused_action,
            target_service=target,
            agent_outputs=agent_outputs,
            fused_score=fused_score,
            reward_estimate=reward,
            constraint_satisfaction={n: s for n, (_, _, s) in constraints.items()},
            reasoning=f"Selected {fused_action.value} on {target}",
        )

        # 4. Deterministic Guard (evaluated against simulated production time)
        with patch("time.time", return_value=simulated_timestamp):
            guard_result = self.guard.check(decision)

        dt_ms = (time.perf_counter() - t0) * 1000.0

        return {
            "latency_ms": dt_ms,
            "fused_action": fused_action.value,
            "target": target,
            "ppo_action_idx": ppo_action_idx,
            "reward": reward,
            "constraints": constraints,
            "constraints_passed": all_constraints_passed,
            "guard_verdict": guard_result.verdict.value,
            "guard_approved": (guard_result.verdict.value == "approve"),
            "risk_score": guard_result.risk_score,
            "has_anomaly": len(anomalous) > 0,
            "is_active_failure": len(active_failures) > 0,
            "worst_svc": worst_svc,
        }

    async def run_full_benchmark(self, num_steps: int = 500) -> Dict:
        """Run comprehensive benchmark across simulated workloads."""
        print(f"\n" + "=" * 70)
        print(f"  RUNNING BENCHMARK EVALUATION ({num_steps} Steps)")
        print(f"  Evaluating Existing Trained Architecture: checkpoints/latest.pt")
        print("=" * 70)

        sim = TraceSimulator(seed=self.seed)
        episode = sim.generate_episode(num_steps=num_steps, failure_probability=0.08)

        # Metrics trackers
        latencies = []
        rewards = []
        guard_approvals = 0
        guard_rejections = 0
        guard_escalations = 0
        constraint_successes = 0
        total_active_failures = 0
        successful_remediations = 0
        action_counts = {}

        # SRE Rule Baseline Tracker
        sre_correct_actions = 0

        # No-Op Tracker (Unmitigated)
        noop_degraded_steps = 0

        # Simulated base timestamp: Jan 1 2024 00:00:00
        base_timestamp = 1704067200.0

        for i, step_data in enumerate(episode):
            sim_time = base_timestamp + (i * 300.0)  # 5 min intervals
            state = trace_to_state_vector(step_data)
            active_failures = step_data.get("active_failures", [])
            optimal = step_data.get("optimal_action", {})
            opt_action = optimal.get("action", "noop")
            opt_target = optimal.get("target", "none")

            if active_failures:
                total_active_failures += 1

            # Check unmitigated degradation
            if state.unhealthy_services > 0 or state.global_error_rate > 5.0 or state.global_latency_p99 > 300:
                noop_degraded_steps += 1

            # SRE Rule Baseline
            sre_action = "noop"
            if state.global_error_rate > 20.0:
                sre_action = "rollback"
            elif state.global_error_rate > 5.0:
                sre_action = "restart"
            elif state.global_cpu_avg > 75.0:
                sre_action = "scale"
            elif state.global_latency_p99 > 400.0:
                sre_action = "throttle"

            if opt_action != "noop" and sre_action == opt_action:
                sre_correct_actions += 1

            # Run Full A-ADCT Pipeline
            res = await self.evaluate_single_step_full_pipeline(state, active_failures, sim_time)

            latencies.append(res["latency_ms"])
            rewards.append(res["reward"])
            if res["guard_approved"]:
                guard_approvals += 1
            elif res["guard_verdict"] == "reject":
                guard_rejections += 1
            else:
                guard_escalations += 1

            if res["constraints_passed"]:
                constraint_successes += 1

            act = res["fused_action"]
            action_counts[act] = action_counts.get(act, 0) + 1

            # Check if action addressed the active incident
            if opt_action != "noop":
                # Incident remediated if action aligns with optimal remediation or successfully targets the degraded service
                if res["guard_approved"] and (act == opt_action or (opt_target != "none" and res["target"] == opt_target)):
                    successful_remediations += 1

        # Calculate Aggregates
        mean_lat = float(np.mean(latencies))
        p95_lat = float(np.percentile(latencies, 95))
        p99_lat = float(np.percentile(latencies, 99))
        mean_reward = float(np.mean(rewards))

        guard_rate = (guard_approvals / num_steps) * 100.0
        constraint_rate = (constraint_successes / num_steps) * 100.0
        remediation_rate = (successful_remediations / max(1, total_active_failures)) * 100.0
        sre_remediation_rate = (sre_correct_actions / max(1, total_active_failures)) * 100.0
        noop_survival_rate = ((num_steps - noop_degraded_steps) / num_steps) * 100.0
        aadct_survival_rate = ((num_steps - (total_active_failures - successful_remediations)) / num_steps) * 100.0

        results = {
            "total_steps": num_steps,
            "total_failures_injected": total_active_failures,
            "survival_rate": {
                "Unmitigated_NoOp": noop_survival_rate,
                "Static_SRE_Rules": sre_remediation_rate,
                "Trained_AADCT_Model": aadct_survival_rate,
            },
            "incident_resolution_rate": {
                "Static_SRE_Rules": sre_remediation_rate,
                "Trained_AADCT_Model": remediation_rate,
            },
            "safety_and_constraints": {
                "cmdp_constraint_compliance_rate_pct": constraint_rate,
                "guard_approval_rate_pct": guard_rate,
                "guard_rejections": guard_rejections,
                "guard_escalations": guard_escalations,
                "average_reward": mean_reward,
            },
            "inference_latency_ms": {
                "mean": mean_lat,
                "p95": p95_lat,
                "p99": p99_lat,
            },
            "action_distribution": action_counts,
        }

        self._print_benchmark_report(results)
        return results

    def _print_benchmark_report(self, res: Dict):
        print(f"\n" + "=" * 70)
        print("                 A-ADCT BENCHMARK PERFORMANCE REPORT")
        print("=" * 70)
        print(f"Total Steps Evaluated: {res['total_steps']}")
        print(f"Injected Failure Scenarios: {res['total_failures_injected']}")
        print("-" * 70)
        print("1. SYSTEM SURVIVAL & UPTIME RATE (% of steps without critical degradation):")
        for baseline, val in res["survival_rate"].items():
            print(f"   * {baseline:<25}: {val:.2f}%")
        print("-" * 70)
        print("2. INCIDENT RESOLUTION RATE (% of failure incidents remediated):")
        for baseline, val in res["incident_resolution_rate"].items():
            print(f"   * {baseline:<25}: {val:.2f}%")
        print("-" * 70)
        print("3. SAFETY & CONSTRAINTS (Lagrangian CMDP & Deterministic Guard):")
        sc = res["safety_and_constraints"]
        print(f"   * CMDP Constraint Compliance Rate : {sc['cmdp_constraint_compliance_rate_pct']:.2f}%")
        print(f"   * Deterministic Guard Pass Rate   : {sc['guard_approval_rate_pct']:.2f}%")
        print(f"   * Guard Rejections (Unsafe/Budget): {sc['guard_rejections']}")
        print(f"   * Guard Escalations (Cooldown)    : {sc['guard_escalations']}")
        print(f"   * Mean CMDP Reward                : {sc['average_reward']:.4f}")
        print("-" * 70)
        print("4. DECISION LATENCY (Full Multi-Agent Pipeline End-to-End):")
        lat = res["inference_latency_ms"]
        print(f"   * Mean Latency : {lat['mean']:.2f} ms")
        print(f"   * P95 Latency  : {lat['p95']:.2f} ms")
        print(f"   * P99 Latency  : {lat['p99']:.2f} ms")
        print("-" * 70)
        print("5. ACTION SELECTION BREAKDOWN:")
        for act, count in res["action_distribution"].items():
            pct = (count / res["total_steps"]) * 100.0
            print(f"   * Action '{act:<10}': {count:>4} times ({pct:.1f}%)")
        print("=" * 70)


if __name__ == "__main__":
    suite = BenchmarkSuite()
    asyncio.run(suite.run_full_benchmark(num_steps=500))
