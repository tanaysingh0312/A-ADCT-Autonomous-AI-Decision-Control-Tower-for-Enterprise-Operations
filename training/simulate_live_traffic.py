"""
A-ADCT Live Traffic Simulator
Continuously generates and pushes realistic telemetry data
to the Telemetry Service (Port 8001) to simulate a live environment.
"""

import asyncio
import httpx
import math
import random
import time
from datetime import datetime
import numpy as np

TELEMETRY_URL = "http://localhost:8001/v1/telemetry/metrics"
BUSINESS_URL = "http://localhost:8001/v1/telemetry/business"

SERVICES = [
    {"name": "api-gateway", "base_cpu": 30, "base_mem": 40, "base_rps": 5000},
    {"name": "auth-service", "base_cpu": 20, "base_mem": 30, "base_rps": 3000},
    {"name": "user-service", "base_cpu": 25, "base_mem": 35, "base_rps": 2000},
    {"name": "order-service", "base_cpu": 35, "base_mem": 45, "base_rps": 1500},
    {"name": "payment-service", "base_cpu": 15, "base_mem": 25, "base_rps": 800},
    {"name": "inventory-service", "base_cpu": 20, "base_mem": 30, "base_rps": 1000},
    {"name": "cache-service", "base_cpu": 15, "base_mem": 60, "base_rps": 8000},
    {"name": "db-proxy", "base_cpu": 25, "base_mem": 35, "base_rps": 4000},
]


async def run_live_simulation():
    print(f"Starting Live Traffic Simulator to {TELEMETRY_URL}")
    print("Press Ctrl+C to stop.")
    
    t = 0
    rng = np.random.RandomState(42)
    
    # Active failure simulation
    active_failure = None
    failure_remaining = 0
    
    async with httpx.AsyncClient() as client:
        while True:
            # Diurnal pattern
            hour = (t % 288) / 12.0
            diurnal = 0.5 + 0.5 * math.sin(2 * math.pi * (hour - 6) / 24)
            
            # Inject an anomaly every 10 seconds (every 5 ticks at 2s/tick)
            cycle_phase = t % 10  # 10 ticks = 20s cycle (10s anomaly, 10s nominal)
            if cycle_phase == 0:
                # Pick rotating service
                svc_idx = (t // 10) % len(SERVICES)
                active_failure = SERVICES[svc_idx]
                failure_remaining = 5  # Active for 5 ticks = 10 seconds
                print(f"\n[!] INJECTING ANOMALY: 10s failure burst on '{active_failure['name']}' (Cycle tick {t})")
            elif failure_remaining > 0:
                failure_remaining -= 1
                if failure_remaining == 0:
                    print(f"\n[o] ANOMALY RESOLVED on '{active_failure['name']}' -> Returning to Nominal Baseline")
                    active_failure = None

            metrics_list = []
            
            # Generate metrics for each service
            for svc in SERVICES:
                noise = rng.normal(0, 1) * 3
                
                rps = svc["base_rps"] * diurnal * (1 + rng.normal(0, 0.1))
                cpu = svc["base_cpu"] * diurnal + noise + rng.normal(0, 2)
                mem = svc["base_mem"] + rng.normal(0, 3)
                
                # Introduce failure degradation
                if active_failure and svc["name"] == active_failure["name"]:
                    cpu += min(100 - cpu, rng.uniform(30, 60))
                    mem += min(100 - mem, rng.uniform(20, 40))
                    error_rate = min(100, rng.uniform(5, 45))
                    latency_base = 800 + rng.uniform(0, 1500)
                else:
                    error_rate = max(0, rng.normal(0, 0.5))
                    latency_base = 20 + (cpu / 100) * 50
                
                metrics_list.append({
                    "service_name": svc["name"],
                    "cpu_usage": float(np.clip(cpu, 0.0, 100.0)),
                    "memory_usage": float(np.clip(mem, 0.0, 100.0)),
                    "latency_p50": float(max(1.0, latency_base + rng.normal(0, 5))),
                    "latency_p95": float(max(1.0, latency_base * 1.5 + rng.normal(0, 10))),
                    "latency_p99": float(max(1.0, latency_base * 2.0 + rng.normal(0, 20))),
                    "error_rate": float(np.clip(error_rate, 0.0, 100.0)),
                    "request_rate": float(max(0.0, rps)),
                    "saturation": float(np.clip(cpu * 0.8 + mem * 0.2, 0.0, 100.0)),
                    "pod_count": max(1, int(rps / 1000) + 1),
                    "restart_count": 0,
                    "timestamp": datetime.utcnow().isoformat(),
                })
            
            payload = {
                "source": "live-simulator",
                "metrics": metrics_list,
                "batch_id": f"sim-batch-{t}"
            }
            
            try:
                # Post to telemetry ingestion API
                response = await client.post(TELEMETRY_URL, json=payload, timeout=2.0)
                
                # 2. Push Business Metrics
                mrr_noise = np.random.normal(0, 500)
                cac_noise = np.random.normal(0, 5)
                business_payload = {
                    "mrr": float(max(150000.0, 155000.0 + mrr_noise)),
                    "roes": float(2.4 + np.random.normal(0, 0.05)),
                    "ltv": float(1200.0 + (t % 100) * 0.1),
                    "cac": float(350.0 + cac_noise)
                }
                business_resp = await client.post(
                    BUSINESS_URL,
                    json=business_payload,
                    timeout=2.0
                )

                if response.status_code in (200, 202):
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Tick {t}: Ingested 8 services (diurnal={diurnal:.2f}), Business MRR=${business_payload['mrr']:.0f}")
                else:
                    print(f"[!] Warning: Backend returned {response.status_code}")
            except Exception as e:
                print(f"[!] Error pushing to backend: {e}")
                
            t += 1
            await asyncio.sleep(2)  # Update every 2 seconds for smooth dashboard

if __name__ == "__main__":
    try:
        asyncio.run(run_live_simulation())
    except KeyboardInterrupt:
        print("Simulation stopped.")
