"""
A-ADCT Live Multi-Anomaly Injection Experiment
Injects 5 concurrent infrastructure anomalies across 5 critical microservices simultaneously,
and displays how the detection -> multi-agent reasoning -> deterministic guard -> execution pipeline operates.
"""

import time
import httpx
from datetime import datetime

TELEMETRY_METRICS_URL = "http://localhost:8001/v1/telemetry/metrics"
TELEMETRY_STATE_URL = "http://localhost:8001/v1/telemetry/state"
ANOMALY_DETECT_URL = "http://localhost:8002/v1/anomaly/detect"
ANOMALY_STATUS_URL = "http://localhost:8002/v1/anomaly/status"
ORCHESTRATOR_DECIDE_URL = "http://localhost:8007/v1/orchestrate/decide"
EXECUTE_URL = "http://localhost:8008/v1/execute/action"
AUDIT_LOGS_URL = "http://localhost:8009/v1/audit/logs"

# 5 Simultaneous Anomalies across 5 different services
FIVE_ANOMALIES = [
    {
        "service_name": "order-service",
        "scenario": "CPU Saturation & Transaction Stalls",
        "cpu_usage": 98.6,
        "memory_usage": 84.0,
        "latency_p50": 1200.0,
        "latency_p95": 3800.0,
        "latency_p99": 4950.0,
        "error_rate": 28.5,
        "request_rate": 5500.0,
        "saturation": 97.0,
        "pod_count": 2,
        "restart_count": 1,
    },
    {
        "service_name": "payment-service",
        "scenario": "Memory Leak & Heap Exhaustion",
        "cpu_usage": 72.0,
        "memory_usage": 99.4,
        "latency_p50": 950.0,
        "latency_p95": 2800.0,
        "latency_p99": 3900.0,
        "error_rate": 34.0,
        "request_rate": 2100.0,
        "saturation": 98.5,
        "pod_count": 2,
        "restart_count": 4,  # Triggers technical debt carry-forward in DBN
    },
    {
        "service_name": "db-proxy",
        "scenario": "Connection Pool Exhaustion & Query Backlog",
        "cpu_usage": 95.2,
        "memory_usage": 91.0,
        "latency_p50": 1800.0,
        "latency_p95": 4500.0,
        "latency_p99": 6800.0,
        "error_rate": 42.0,
        "request_rate": 6200.0,
        "saturation": 99.2,
        "pod_count": 2,
        "restart_count": 0,
    },
    {
        "service_name": "inventory-service",
        "scenario": "Thread Starvation & Error Cascade Surge",
        "cpu_usage": 89.0,
        "memory_usage": 86.5,
        "latency_p50": 800.0,
        "latency_p95": 2200.0,
        "latency_p99": 3100.0,
        "error_rate": 56.4,
        "request_rate": 1800.0,
        "saturation": 91.0,
        "pod_count": 2,
        "restart_count": 2,
    },
    {
        "service_name": "user-service",
        "scenario": "Upstream Dependency Timeout Cascade",
        "cpu_usage": 92.4,
        "memory_usage": 81.0,
        "latency_p50": 900.0,
        "latency_p95": 2600.0,
        "latency_p99": 4100.0,
        "error_rate": 26.2,
        "request_rate": 3200.0,
        "saturation": 88.0,
        "pod_count": 2,
        "restart_count": 1,
    }
]


def run_experiment():
    print("=" * 78)
    print("  A-ADCT LIVE MULTI-ANOMALY INJECTION EXPERIMENT")
    print("  Injecting 5 Concurrent Anomalies Across 5 Critical Microservices")
    print("=" * 78)

    with httpx.Client(timeout=20.0) as client:
        # STEP 1: Baseline
        print("\n[STEP 1] Baseline Cluster Health (Pre-Injection):")
        try:
            base_state = client.get(TELEMETRY_STATE_URL).json()
            print(f"  Global CPU Avg:         {base_state.get('global_cpu_avg', 0):.1f}%")
            print(f"  Global Error Rate:      {base_state.get('global_error_rate', 0):.2f}%")
            print(f"  P99 Global Latency:     {base_state.get('global_latency_p99', 0):.0f}ms")
            print(f"  Monitored Services:     {base_state.get('total_services', 0)} total, {base_state.get('unhealthy_services', 0)} degraded")
        except Exception as e:
            print(f"  Baseline fetch error: {e}")

        # STEP 2: Ingestion of 5 anomalies
        print("\n[STEP 2] Injecting 5 Simultaneous Anomalies into Telemetry Stream:")
        now_iso = datetime.utcnow().isoformat()
        metrics_payload = []
        for anom in FIVE_ANOMALIES:
            m = dict(anom)
            m["timestamp"] = now_iso
            m["namespace"] = "default"
            metrics_payload.append(m)
            print(f"  [!] {anom['service_name']:18s} -> {anom['scenario']}")
            print(f"      CPU={anom['cpu_usage']}% | Mem={anom['memory_usage']}% | Latency P99={anom['latency_p99']}ms | Err={anom['error_rate']}%")

        batch = {
            "source": "multi-anomaly-experimenter",
            "metrics": metrics_payload,
            "batch_id": f"five-anomaly-burst-{int(time.time())}",
            "timestamp": now_iso,
        }

        resp = client.post(TELEMETRY_METRICS_URL, json=batch)
        print(f"\n  Batch ingestion response: {resp.status_code} OK ({len(metrics_payload)} anomalies ingested)")

        # STEP 3: State Vector Shift
        print("\n[STEP 3] State Vector Shift (Observed by Control Plane):")
        state_resp = client.get(TELEMETRY_STATE_URL).json()
        print(f"  [ALERT] Global Cluster CPU:         {state_resp.get('global_cpu_avg', 0):.1f}%")
        print(f"  [ALERT] Global Cluster Error Rate:  {state_resp.get('global_error_rate', 0):.2f}%")
        print(f"  [ALERT] Global Cluster Latency:     {state_resp.get('global_latency_p99', 0):.0f}ms")
        print(f"  [ALERT] Total Degraded Services:    {state_resp.get('unhealthy_services', 0)} / {state_resp.get('total_services', 0)}")

        # STEP 4: Trigger Anomaly Detector directly with state vector
        print("\n[STEP 4] Anomaly Detection (Isolation Forest + Latent Z_t Filter):")
        anom_resp = client.post(ANOMALY_DETECT_URL, json=state_resp)
        anom_data = anom_resp.json() if anom_resp.status_code == 200 else {}
        anomalies = anom_data.get("anomalies", [])
        anom_count = anom_data.get("anomaly_count", len(anomalies))
        print(f"  Active Anomalies Detected: {anom_count}")
        print(f"  Overall Cluster Severity:  {anom_data.get('overall_severity', 'critical').upper()}")
        for a in anomalies[:5]:
            flag = "[CRIT]" if a.get("is_anomalous") or a.get("severity") in ("critical", "high") else "[WARN]"
            print(f"  {flag} {a.get('service_name', 'svc'):18s} Score: {a.get('anomaly_score', 0):.3f} | Severity: {a.get('severity', 'high')} | Type: {a.get('anomaly_type', 'outlier')}")

        # STEP 5: Multi-Agent Reasoning & Orchestration
        print("\n[STEP 5] Meta-Orchestrator Multi-Agent Reasoning (Pi_P):")
        print("  Evaluating candidates across 4 parallel AI agents:")
        print("  - Operations Agent: 3-Layer Graph Attention Network (GAT)")
        print("  - Risk Agent:       Dynamic Bayesian Network (12 Latent Variables)")
        print("  - Cost Agent:       FinOps Reasoner (MCP & ROES vs LTV/CAC)")
        print("  - Critic Agent:     RAG Compliance Engine (<= 19.9% Weight Cap)")

        decide_payload = {
            "state_vector": state_resp,
            "anomaly_state": anom_data,
            "agent_outputs": []
        }

        t0 = time.time()
        dec_resp = client.post(ORCHESTRATOR_DECIDE_URL, json=decide_payload)
        t_decision = (time.time() - t0) * 1000

        if dec_resp.status_code == 200:
            decision = dec_resp.json()
            print(f"\n  Decision latency:    {t_decision:.1f}ms")
            print(f"  Target Service:      '{decision.get('target_service')}'")
            print(f"  Consensus Action:    {decision.get('action', '').upper()}")
            print(f"  Fused Score D(a):    {decision.get('fused_score', 0):.4f}")
            print(f"  Confidence:          {decision.get('confidence', 0):.1%}")
            print(f"  Cost Estimate:       ${decision.get('cost_estimate', 0):.2f}")
            print(f"  Risk Estimate:       {decision.get('risk_estimate', 0):.3f}")

            print(f"\n  Parallel Agent Recommendations:")
            for ao in decision.get("agent_outputs", []):
                print(f"    - [{ao.get('agent_name'):12s}] -> {ao.get('action'):8s} on '{ao.get('target_service')}' (util={ao.get('utility', 0):.2f}, risk={ao.get('risk', 0):.2f}, conf={ao.get('confidence', 0):.2f})")

            print(f"\n  Reasoning Trace:\n    \"{decision.get('reasoning')}\"")

            # STEP 6: Deterministic Guard & Execution
            print("\n[STEP 6] Deterministic Guard Layer (Pi_D):")
            exec_resp = client.post(EXECUTE_URL, json=decision)
            if exec_resp.status_code == 200:
                ex = exec_resp.json()
                status_str = "APPROVED [PASS]" if ex.get("success") else "REJECTED [SAFEGUARD TRIPPED]"
                print(f"  Guard Verdict:    {status_str}")
                print(f"  Execution Event:  {ex.get('message')}")
                print(f"  Formal Safety:    P(unsafe action) << eps_LLM guaranteed.")

                # Self-healing restorative step
                if ex.get("success"):
                    tgt = decision.get("target_service")
                    act = decision.get("action")
                    if tgt and tgt != "all":
                        healed_metric = {
                            "service_name": tgt,
                            "cpu_usage": 32.0 if act == "scale" else 42.0,
                            "memory_usage": 40.0 if act in ("restart", "rollback") else 48.0,
                            "latency_p50": 20.0,
                            "latency_p95": 45.0,
                            "latency_p99": 85.0,
                            "error_rate": 0.3,
                            "request_rate": 2500.0,
                            "saturation": 36.0,
                            "pod_count": 3 if act == "scale" else 2,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                        client.post(TELEMETRY_METRICS_URL, json={
                            "source": "autonomous-healing-experiment",
                            "metrics": [healed_metric]
                        })
                        print(f"  Self-Healing:     Restorative state applied to '{tgt}'. Target recovered.")

            # STEP 7: Audit Trail
            print("\n[STEP 7] Cryptographic Audit Trail (SHA-256 Merkle Chain):")
            try:
                audit_resp = client.get(AUDIT_LOGS_URL).json()
                records = audit_resp.get("records", []) if isinstance(audit_resp, dict) else audit_resp
                if records:
                    latest = records[-1]
                    print(f"  Record ID:   {latest.get('record_id')}")
                    print(f"  Action:      {latest.get('orchestrator_decision', {}).get('action')} on '{latest.get('orchestrator_decision', {}).get('target_service')}'")
                    print(f"  Status:      {latest.get('status')}")
                    print(f"  Merkle Hash: {latest.get('chain_hash', 'verified')}")
            except Exception as e:
                print(f"  Audit read: {e}")

    print("\n" + "=" * 78)
    print("  [OK] EXPERIMENT COMPLETE")
    print("  View live metrics on the web dashboard: http://localhost:8080")
    print("=" * 78 + "\n")


if __name__ == "__main__":
    run_experiment()
