"""
A-ADCT Local Development Runner
Starts all 9 microservices on localhost using subprocesses.
No Docker, Redis, or Kafka required - uses in-memory broker.
"""

import os
import sys
import subprocess
import time
import signal

ROOT = os.path.abspath(os.path.dirname(__file__))

# Environment for all services
ENV = os.environ.copy()
ENV.update({
    "PYTHONPATH": ROOT,
    "AADCT_BROKER_TYPE": "redis",
    "AADCT_ENV": "development",
    "LOG_LEVEL": "INFO",
    "REDIS_URL": "redis://localhost:6379",
    "LLM_PROVIDER": "ollama",
    "LLM_MODEL": "qwen3",
    "DRY_RUN_MODE": "false",
    "K8S_IN_CLUSTER": "false",
})

SERVICES = [
    ("telemetry-service",    "services.telemetry.app.main",    8001),
    ("anomaly-service",      "services.anomaly.app.main",      8002),
    ("ops-agent-service",    "services.ops_agent.app.main",    8003),
    ("risk-agent-service",   "services.risk_agent.app.main",   8004),
    ("cost-agent-service",   "services.cost_agent.app.main",   8005),
    ("critic-agent-service", "services.critic_agent.app.main", 8006),
    ("orchestrator-service", "services.orchestrator.app.main", 8007),
    ("execution-service",    "services.execution.app.main",    8008),
    ("audit-service",        "services.audit.app.main",        8009),
]


def main():
    print("=" * 60)
    print("  A-ADCT Local Development Runner")
    print("  Starting 9 microservices...")
    print("=" * 60)

    processes = []
    python_exe = sys.executable

    for name, module_path, port in SERVICES:
        env = ENV.copy()
        env["AADCT_SERVICE_NAME"] = name
        env["AADCT_PORT"] = str(port)

        p = subprocess.Popen(
            [python_exe, "-m", module_path],
            env=env,
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        processes.append((name, port, p))
        print(f"  [+] {name:25s} -> http://localhost:{port}  (pid={p.pid})")

    print("=" * 60)
    print()
    print("  Endpoints (Swagger UI):")
    print("    Telemetry:     http://localhost:8001/docs")
    print("    Anomaly:       http://localhost:8002/docs")
    print("    Ops Agent:     http://localhost:8003/docs")
    print("    Risk Agent:    http://localhost:8004/docs")
    print("    Cost Agent:    http://localhost:8005/docs")
    print("    Critic Agent:  http://localhost:8006/docs")
    print("    Orchestrator:  http://localhost:8007/docs")
    print("    Execution:     http://localhost:8008/docs")
    print("    Audit:         http://localhost:8009/docs")
    print()

    # Wait for services to start
    print("  Waiting for services to start...")
    time.sleep(5)

    # Health check
    try:
        import httpx
        healthy = 0
        for name, port, p in processes:
            if p.poll() is not None:
                print(f"  [DEAD] {name} exited with code {p.returncode}")
                continue
            try:
                r = httpx.get(f"http://localhost:{port}/health", timeout=3)
                if r.status_code == 200:
                    healthy += 1
                    data = r.json()
                    print(f"  [ OK ] {name} v{data.get('version', '?')}")
                else:
                    print(f"  [FAIL] {name} returned {r.status_code}")
            except Exception as e:
                print(f"  [WAIT] {name} not ready yet ({type(e).__name__})")

        print(f"\n  {healthy}/{len(SERVICES)} services healthy")
    except ImportError:
        print("  (install httpx for health checks)")

    print()
    print("  Press Ctrl+C to stop all services")
    print("=" * 60)

    # Keep alive
    try:
        while True:
            time.sleep(2)
            dead = [(n, p) for n, _, p in processes if p.poll() is not None]
            if dead:
                for n, p in dead:
                    print(f"  [!!] {n} exited (code={p.returncode})")
                processes = [(n, port, p) for n, port, p in processes if p.poll() is None]
                if not processes:
                    print("  All services have exited.")
                    break
    except KeyboardInterrupt:
        print("\n  Shutting down all services...")
        for name, port, p in processes:
            p.terminate()
        time.sleep(1)
        for name, port, p in processes:
            if p.poll() is None:
                p.kill()
        print("  All services stopped.")


if __name__ == "__main__":
    main()
