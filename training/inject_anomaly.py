"""
A-ADCT Interactive Anomaly Injector
Injects controlled infrastructure anomalies into the Telemetry Service (Port 8001)
to trigger the Anomaly Detector (Isolation Forest/EWMA) and the Meta-Orchestrator self-healing pipeline.
"""

import sys
import time
from datetime import datetime
import httpx

TELEMETRY_URL = "http://localhost:8001/v1/telemetry/metrics"
ANOMALY_STATUS_URL = "http://localhost:8002/v1/anomaly/status"

SCENARIOS = {
    "1": {
        "name": "CPU Saturation & Latency Spike",
        "service": "order-service",
        "metrics": {
            "service_name": "order-service",
            "namespace": "default",
            "cpu_usage": 98.2,
            "memory_usage": 84.5,
            "latency_p50": 850.0,
            "latency_p95": 2800.0,
            "latency_p99": 4500.0,  # CRITICAL
            "error_rate": 22.4,     # HIGH
            "request_rate": 4500.0,
            "saturation": 96.0,
            "pod_count": 2,
            "restart_count": 1,
        }
    },
    "2": {
        "name": "Memory Leak & Pod Crashloop",
        "service": "user-service",
        "metrics": {
            "service_name": "user-service",
            "namespace": "default",
            "cpu_usage": 45.0,
            "memory_usage": 99.4,   # CRITICAL
            "latency_p50": 600.0,
            "latency_p95": 1900.0,
            "latency_p99": 3200.0,
            "error_rate": 35.8,     # CRITICAL
            "request_rate": 2000.0,
            "saturation": 98.0,
            "pod_count": 1,
            "restart_count": 5,     # RESTART RISK
        }
    },
    "3": {
        "name": "Cascading Downstream Failure",
        "service": "payment-service",
        "metrics": {
            "service_name": "payment-service",
            "namespace": "default",
            "cpu_usage": 91.0,
            "memory_usage": 88.0,
            "latency_p50": 1100.0,
            "latency_p95": 3200.0,
            "latency_p99": 5800.0,  # CRITICAL
            "error_rate": 48.5,     # CRITICAL
            "request_rate": 1800.0,
            "saturation": 94.0,
            "pod_count": 2,
            "restart_count": 2,
        }
    },
    "4": {
        "name": "Database Proxy Bottleneck",
        "service": "db-proxy",
        "metrics": {
            "service_name": "db-proxy",
            "namespace": "default",
            "cpu_usage": 95.0,
            "memory_usage": 92.0,
            "latency_p50": 1500.0,
            "latency_p95": 4000.0,
            "latency_p99": 6500.0,
            "error_rate": 30.0,
            "request_rate": 6000.0,
            "saturation": 99.0,
            "pod_count": 2,
            "restart_count": 0,
        }
    },
}


def inject_anomaly(scenario_key="1", duration_seconds=45, interval=2):
    scenario = SCENARIOS.get(scenario_key, SCENARIOS["1"])
    svc_name = scenario["service"]
    sc_name = scenario["name"]

    print("=" * 65)
    print(f"  [!] INJECTING ANOMALY: {sc_name} on '{svc_name}'")
    print(f"  Duration: {duration_seconds} seconds (burst every {interval}s)")
    print(f"  Target: {TELEMETRY_URL}")
    print("=" * 65)

    start_time = time.time()
    tick = 1

    with httpx.Client(timeout=5.0) as client:
        while time.time() - start_time < duration_seconds:
            now_iso = datetime.utcnow().isoformat()
            
            anomalous_metric = dict(scenario["metrics"])
            anomalous_metric["timestamp"] = now_iso

            # Nominal baseline for api-gateway
            baseline_gateway = {
                "service_name": "api-gateway",
                "namespace": "default",
                "cpu_usage": 25.0,
                "memory_usage": 35.0,
                "latency_p50": 15.0,
                "latency_p95": 30.0,
                "latency_p99": 55.0,
                "error_rate": 0.2,
                "request_rate": 3000.0,
                "saturation": 28.0,
                "pod_count": 3,
                "restart_count": 0,
                "timestamp": now_iso,
            }

            batch = {
                "source": "anomaly-injector",
                "metrics": [anomalous_metric, baseline_gateway],
                "batch_id": f"inject-batch-{tick}",
                "timestamp": now_iso,
            }

            try:
                resp = client.post(TELEMETRY_URL, json=batch)
                remaining = int(duration_seconds - (time.time() - start_time))
                print(f"  [Tick {tick:02d}] Pushed anomaly to '{svc_name}' (status: {resp.status_code}, {remaining}s remaining)")
            except Exception as e:
                print(f"  [Tick {tick:02d}] Injection failed: {e}")

            tick += 1
            time.sleep(interval)

    print("\n" + "=" * 65)
    print(f"  [OK] Anomaly injection finished for '{svc_name}'.")
    print("=" * 65)


if __name__ == "__main__":
    scenario_choice = sys.argv[1] if len(sys.argv) > 1 else "1"
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 45
    inject_anomaly(scenario_choice, duration)
