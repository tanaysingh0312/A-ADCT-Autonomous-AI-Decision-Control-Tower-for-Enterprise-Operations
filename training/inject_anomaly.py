import requests
import json
import time
from datetime import datetime

TELEMETRY_URL = "http://localhost:8001/v1/telemetry/metrics"

def inject_anomaly_persistent(duration_seconds=60):
    print(f"Injecting PERSISTENT ANOMALY: user-service latency spike for {duration_seconds}s")
    
    start_time = time.time()
    while time.time() - start_time < duration_seconds:
        # Critical Anomaly for user-service
        user_metrics = {
            "service_name": "user-service",
            "namespace": "default",
            "cpu_usage": 92.5,
            "memory_usage": 95.1,
            "latency_p50": 1200.0,
            "latency_p95": 3500.0,
            "latency_p99": 5000.0, # CRITICAL
            "error_rate": 25.5,    # HIGH
            "request_rate": 1500.0,
            "saturation": 95.0,
            "pod_count": 1,
            "restart_count": 0,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Healthy Baseline for other services
        api_gateway = {
            "service_name": "api-gateway",
            "namespace": "default",
            "cpu_usage": 20.0,
            "memory_usage": 35.0,
            "latency_p50": 8.0,
            "latency_p95": 20.0,
            "latency_p99": 40.0,
            "error_rate": 0.1,
            "request_rate": 2000.0,
            "saturation": 25.0,
            "pod_count": 3,
            "restart_count": 0,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        batch = {
            "metrics": [user_metrics, api_gateway],
            "source": "anomaly-injector-persistent",
            "timestamp": datetime.utcnow().isoformat()
        }
        
        try:
            requests.post(TELEMETRY_URL, json=batch)
        except Exception as e:
            print(f"Connection error: {e}")
        
        time.sleep(2) # Inject every 2 seconds
        
    print("Persistent anomaly injection complete.")

if __name__ == "__main__":
    inject_anomaly_persistent()
