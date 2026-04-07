import redis
import json

def inspect_telemetry():
    r = redis.from_url("redis://localhost:6379", decode_responses=True)
    
    print("Checking 'state:current'...")
    state = r.get("state:current")
    if state:
        state_data = json.loads(state)
        user_service = state_data.get("services", {}).get("user-service", {})
        print(f"User Service State: Latency P99 = {user_service.get('latency_p99')}, CPU = {user_service.get('cpu_usage')}")
    else:
        print("No 'state:current' found.")

    print("\nChecking 'metrics:latest:user-service'...")
    latest = r.get("metrics:latest:user-service")
    if latest:
        print(f"Latest User Metrics: {json.loads(latest)}")

if __name__ == "__main__":
    inspect_telemetry()
