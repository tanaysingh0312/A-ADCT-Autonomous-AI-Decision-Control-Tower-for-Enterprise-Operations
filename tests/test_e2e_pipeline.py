"""
A-ADCT End-to-End Pipeline Demo
Demonstrates the full telemetry -> decision -> execution flow
without requiring any external infrastructure.
"""

from __future__ import annotations

import asyncio
import json
import sys
import os
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.schemas import (
    ActionType, AgentOutput, AnomalyState, ExecutionRequest,
    GuardCheckResult, MetricsBatch, OrchestratorDecision,
    ServiceMetrics, StateVector,
)
from services.anomaly.app.detector import AnomalyDetector
from services.ops_agent.app.gat_model import HeuristicGAT
from services.risk_agent.app.bayesian_net import BayesianRiskNetwork
from services.orchestrator.app.cmdp import CMDPConfig, CMDPEnvironment
from services.orchestrator.app.decision_fusion import DecisionFusion
from services.orchestrator.app.ppo_agent import LagrangianPPOAgent
from services.execution.app.guard import DeterministicGuard


def create_anomalous_state() -> StateVector:
    """Create a state vector with an anomalous service."""
    services = {
        "api-gateway": ServiceMetrics(
            service_name="api-gateway",
            cpu_usage=45.0, memory_usage=55.0,
            latency_p50=25.0, latency_p95=80.0, latency_p99=150.0,
            error_rate=1.2, request_rate=5000.0,
            saturation=40.0, pod_count=3,
        ),
        "order-service": ServiceMetrics(
            service_name="order-service",
            cpu_usage=92.0, memory_usage=78.0,
            latency_p50=200.0, latency_p95=800.0, latency_p99=1500.0,
            error_rate=25.0, request_rate=1500.0,
            saturation=85.0, pod_count=2,
        ),
        "payment-service": ServiceMetrics(
            service_name="payment-service",
            cpu_usage=60.0, memory_usage=50.0,
            latency_p50=50.0, latency_p95=150.0, latency_p99=350.0,
            error_rate=8.0, request_rate=800.0,
            saturation=55.0, pod_count=2,
        ),
        "db-proxy": ServiceMetrics(
            service_name="db-proxy",
            cpu_usage=35.0, memory_usage=40.0,
            latency_p50=10.0, latency_p95=30.0, latency_p99=50.0,
            error_rate=0.5, request_rate=4000.0,
            saturation=30.0, pod_count=2,
        ),
    }

    import numpy as np
    cpu_vals = [m.cpu_usage for m in services.values()]
    mem_vals = [m.memory_usage for m in services.values()]
    err_vals = [m.error_rate for m in services.values()]
    lat_vals = [m.latency_p99 for m in services.values()]

    return StateVector(
        services=services,
        global_cpu_avg=float(np.mean(cpu_vals)),
        global_memory_avg=float(np.mean(mem_vals)),
        global_error_rate=float(np.mean(err_vals)),
        global_latency_p99=float(np.percentile(lat_vals, 99)),
        total_services=4,
        unhealthy_services=2,
    )


def print_section(title: str):
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


def print_agent(output: AgentOutput):
    print(f"  [{output.agent_name}] -> {output.action.value} on '{output.target_service}'")
    print(f"    confidence={output.confidence:.3f}  utility={output.utility:.3f}  "
          f"risk={output.risk:.3f}  cost=${output.cost:.2f}  "
          f"compliance={output.compliance_score:.3f}")
    # Truncate reasoning for display
    reasoning = output.reasoning_trace[:120] + "..." if len(output.reasoning_trace) > 120 else output.reasoning_trace
    print(f"    reasoning: {reasoning}")


async def run_pipeline():
    """Run the complete A-ADCT pipeline end-to-end."""
    total_start = time.time()

    # --- Stage 1: Telemetry ---
    print_section("STAGE 1: TELEMETRY INGESTION")
    state = create_anomalous_state()
    print(f"  System State:")
    print(f"    Services: {state.total_services} total, {state.unhealthy_services} unhealthy")
    print(f"    Global CPU: {state.global_cpu_avg:.1f}%  Memory: {state.global_memory_avg:.1f}%")
    print(f"    Global Error Rate: {state.global_error_rate:.1f}%  Latency p99: {state.global_latency_p99:.0f}ms")
    for name, m in state.services.items():
        health = "[CRIT]" if m.error_rate > 10 or m.cpu_usage > 90 else "[WARN]" if m.error_rate > 5 or m.cpu_usage > 70 else "[ OK ]"
        print(f"    {health} {name}: CPU={m.cpu_usage:.0f}% Mem={m.memory_usage:.0f}% "
              f"Err={m.error_rate:.1f}% Lat_p99={m.latency_p99:.0f}ms")

    # --- Stage 2: Anomaly Detection ---
    print_section("STAGE 2: ANOMALY DETECTION")
    detector = AnomalyDetector(contamination=0.1, window_size=100, anomaly_threshold=-0.3)
    anomalies = detector.detect(state)
    anomalous = [a for a in anomalies if a.is_anomalous]
    print(f"  Detected {len(anomalous)} anomalies out of {len(anomalies)} services:")
    for a in anomalies:
        icon = "[!!]" if a.is_anomalous else "[ok]"
        print(f"    {icon} {a.service_name}: score={a.anomaly_score:.3f} "
              f"severity={a.severity.value} type={a.anomaly_type}")
        if a.contributing_features:
            print(f"       contributors: {', '.join(a.contributing_features)}")

    anomaly_state = AnomalyState(
        anomalies=anomalies,
        anomaly_count=len(anomalous),
        state_vector_id=state.state_id,
    )

    # --- Stage 3: Multi-Agent Reasoning ---
    print_section("STAGE 3: MULTI-AGENT REASONING")

    agent_outputs = []

    # 3a. Operations Agent (Heuristic GAT)
    print("\n  [Operations Agent - GAT Analysis]")
    gat = HeuristicGAT()
    node_features = {
        name: [m.cpu_usage, m.memory_usage, m.latency_p50, m.latency_p95,
               m.latency_p99, m.error_rate, m.request_rate, m.saturation]
        for name, m in state.services.items()
    }
    edges = [("api-gateway", "order-service"), ("order-service", "payment-service"),
             ("order-service", "db-proxy"), ("payment-service", "db-proxy")]
    gat_results = gat.analyze(node_features, edges)

    worst_svc = max(gat_results, key=lambda s: gat_results[s]["root_cause_prob"])
    best_action_name = max(gat_results[worst_svc]["action_scores"],
                           key=gat_results[worst_svc]["action_scores"].get)

    ops_output = AgentOutput(
        agent_name="ops-agent", agent_type="operations",
        action=ActionType(best_action_name), target_service=worst_svc,
        confidence=gat_results[worst_svc]["root_cause_prob"] * 0.8,
        utility=gat_results[worst_svc]["performance_gain"],
        risk=1.0 - gat_results[worst_svc]["performance_gain"],
        cost=2.5, compliance_score=1.0,
        reasoning_trace=f"GAT identified '{worst_svc}' as root cause "
                        f"(prob={gat_results[worst_svc]['root_cause_prob']:.3f})",
    )
    agent_outputs.append(ops_output)
    print_agent(ops_output)

    # 3b. Risk Agent (Bayesian Network)
    print("\n  [Risk Agent - Bayesian Analysis]")
    risk_net = BayesianRiskNetwork(failure_threshold=0.7, sla_breach_threshold=0.8)
    risk_output = await risk_net.evaluate(state, anomaly_state)
    agent_outputs.append(risk_output)
    print_agent(risk_output)

    # 3c. Cost Agent (FinOps)
    print("\n  [Cost Agent - FinOps Analysis]")
    from services.cost_agent.app.main import FinOpsEngine
    from shared.config import CostAgentConfig
    finops = FinOpsEngine(CostAgentConfig())
    cost_output = await finops.evaluate(state, anomaly_state)
    agent_outputs.append(cost_output)
    print_agent(cost_output)

    # 3d. Critic Agent (Rule-based compliance)
    print("\n  [Critic Agent - Compliance Validation]")
    from services.critic_agent.app.main import ComplianceRuleEngine
    compliance = ComplianceRuleEngine()
    best_overall_action = ops_output.action
    rule_results = compliance.check_all(best_overall_action, worst_svc, state)
    critic_output = AgentOutput(
        agent_name="critic-agent", agent_type="critic",
        action=best_overall_action, target_service=worst_svc,
        confidence=rule_results["score"],
        utility=0.0, risk=1.0 - rule_results["score"], cost=0.0,
        compliance_score=rule_results["score"],
        reasoning_trace=f"Compliance: {rule_results['passed_count']}/{rule_results['total']} rules passed",
        metadata={"rule_results": rule_results},
    )
    agent_outputs.append(critic_output)
    print_agent(critic_output)

    # --- Stage 4: Meta-Orchestrator (CMDP + PPO) ---
    print_section("STAGE 4: META-ORCHESTRATOR (CMDP + PPO)")

    cmdp = CMDPEnvironment(CMDPConfig())
    fusion = DecisionFusion()
    ppo = LagrangianPPOAgent(state_dim=64, action_dim=5)

    # Get feasible actions
    feasible = cmdp.get_feasible_actions(state, agent_outputs)
    print(f"  Feasible actions: {[a.value for a in feasible]}")

    # Multi-agent fusion
    fused_action, target, fused_score, details = fusion.fuse(
        agent_outputs, state, feasible
    )
    print(f"  Fusion result: {fused_action.value} on '{target}' (score={fused_score:.4f})")
    print(f"  Action scores: {json.dumps({k: f'{v:.4f}' for k, v in details['action_scores'].items()})}")

    # Compute reward and constraints
    reward = cmdp.compute_reward(state, fused_action, agent_outputs)
    constraints = cmdp.compute_constraints(state, fused_action, agent_outputs)
    print(f"  Reward estimate: {reward:.4f}")
    print(f"  Constraints:")
    for name, (value, limit, satisfied) in constraints.items():
        icon = "[PASS]" if satisfied else "[FAIL]"
        print(f"    {icon} {name}: {value:.3f} {'<=' if name != 'compliance' else '>='} {limit:.3f}")

    decision = OrchestratorDecision(
        action=fused_action, target_service=target,
        agent_outputs=agent_outputs,
        fused_score=fused_score, reward_estimate=reward,
        constraint_satisfaction={n: s for n, (_, _, s) in constraints.items()},
        reasoning=f"Fusion selected {fused_action.value} on '{target}' (score={fused_score:.4f})",
    )

    # --- Stage 5: Deterministic Guard ---
    print_section("STAGE 5: DETERMINISTIC GUARD")
    guard = DeterministicGuard(
        max_risk_threshold=0.8,
        min_compliance_score=0.9,
        max_actions_per_window=10,
    )
    guard_result = guard.check(decision)
    print(f"  Verdict: {'[APPROVED]' if guard_result.verdict.value == 'approve' else '[' + guard_result.verdict.value.upper() + ']'}")
    print(f"  Risk score: {guard_result.risk_score:.3f}")
    print(f"  Checks:")
    for check, passed in guard_result.checks_passed.items():
        print(f"    {'[PASS]' if passed else '[FAIL]'} {check}")
    if guard_result.rejection_reasons:
        print(f"  Rejections: {guard_result.rejection_reasons}")

    # --- Stage 6: Execution (Dry Run) ---
    print_section("STAGE 6: EXECUTION (DRY RUN)")
    from services.execution.app.k8s_executor import KubernetesExecutor
    executor = KubernetesExecutor(dry_run=True)
    exec_result = await executor.execute(
        action=decision.action,
        target_service=decision.target_service,
        decision_id=decision.decision_id,
    )
    print(f"  Action: {exec_result.action.value}")
    print(f"  Target: {exec_result.target_service}")
    print(f"  Success: {exec_result.success}")
    print(f"  Message: {exec_result.message}")

    # --- Summary ---
    total_time = (time.time() - total_start) * 1000
    print_section("PIPELINE SUMMARY")
    print(f"  Total pipeline time: {total_time:.1f}ms")
    print(f"  Decision: {decision.action.value} on '{decision.target_service}'")
    print(f"  Guard verdict: {guard_result.verdict.value}")
    print(f"  Execution: {'SUCCESS' if exec_result.success else 'FAILED'}")
    print(f"  Fused score: {decision.fused_score:.4f}")
    print(f"  Reward estimate: {decision.reward_estimate:.4f}")
    print(f"\n  Agent consensus:")
    for ao in agent_outputs:
        print(f"    {ao.agent_name}: {ao.action.value} (conf={ao.confidence:.3f})")

    print(f"\n{'='*70}")
    print(f"  [OK] A-ADCT Pipeline Demo Complete")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(run_pipeline())
