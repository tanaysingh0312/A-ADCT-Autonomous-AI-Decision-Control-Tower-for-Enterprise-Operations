"""
A-ADCT Local Development Runner
Starts all 9 microservices on localhost using subprocesses.
Automatically clears stale ports and manages process lifecycles.
"""

import os
import sys
import subprocess
import time
import socket

ROOT = os.path.abspath(os.path.dirname(__file__))

# Environment for all services
ENV = os.environ.copy()
ENV.update({
    "PYTHONPATH": ROOT,
    "AADCT_BROKER_TYPE": "redis",
    "AADCT_ENV": "development",
    "LOG_LEVEL": "INFO",
    "REDIS_URL": "redis://localhost:6379",
    "LLM_PROVIDER": "none",
    "DRY_RUN_MODE": "true",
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


def free_port(port: int):
    """Ensure port is available on Windows."""
    if os.name == "nt":
        try:
            cmd = f'powershell -Command "Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"'
            out = subprocess.check_output(cmd, shell=True, text=True).strip()
            if out:
                for pid_str in out.splitlines():
                    pid = int(pid_str.strip())
                    if pid > 4 and pid != os.getpid():
                        subprocess.run(f"taskkill /F /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


def main():
    print("=" * 65)
    print("  A-ADCT Local Microservice Cluster Runner")
    print("  Initializing 9 microservices on localhost...")
    print("=" * 65)

    processes = []
    python_exe = sys.executable

    # Free ports first
    for _, _, port in SERVICES:
        free_port(port)

    time.sleep(1)

    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)

    for name, module_path, port in SERVICES:
        env = ENV.copy()
        env["AADCT_SERVICE_NAME"] = name
        env["AADCT_PORT"] = str(port)

        log_file = open(os.path.join(ROOT, "logs", f"{name}.log"), "w", encoding="utf-8")

        p = subprocess.Popen(
            [python_exe, "-m", module_path],
            env=env,
            cwd=ROOT,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        processes.append((name, port, p, log_file))
        print(f"  [+] {name:24s} -> http://localhost:{port}  (pid={p.pid})")

    print("=" * 65)
    print()
    print("  Interactive Swagger Endpoints:")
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

    print("  Waiting for services to initialize...")
    time.sleep(4)

    # Health check
    try:
        import httpx
        healthy = 0
        for name, port, p, log_file in processes:
            if p.poll() is not None:
                print(f"  [DEAD] {name} exited with code {p.returncode}")
                continue
            try:
                r = httpx.get(f"http://localhost:{port}/health", timeout=3.0)
                if r.status_code == 200:
                    healthy += 1
                    data = r.json()
                    print(f"  [ OK ] {name:24s} v{data.get('version', '?')} (status: healthy)")
                else:
                    print(f"  [FAIL] {name:24s} returned status {r.status_code}")
            except Exception as e:
                print(f"  [WAIT] {name:24s} not ready yet ({type(e).__name__})")

        print(f"\n  >> {healthy}/{len(SERVICES)} services healthy and online <<")
    except ImportError:
        pass

    print()
    print("  Press Ctrl+C to stop all services")
    print("=" * 65)

    # Keep alive loop
    try:
        while True:
            time.sleep(2)
            dead = [(n, p) for n, _, p, _ in processes if p.poll() is not None]
            if dead:
                for n, p in dead:
                    print(f"  [!!] {n} stopped (exit code={p.returncode})")
                processes = [(n, port, p, f) for n, port, p, f in processes if p.poll() is None]
                if not processes:
                    print("  All services have stopped.")
                    break
    except KeyboardInterrupt:
        print("\n  Gracefully shutting down all services...")
        for name, port, p, log_file in processes:
            p.terminate()
            log_file.close()
        time.sleep(1)
        for name, port, p, _ in processes:
            if p.poll() is None:
                p.kill()
        print("  All services stopped.")


if __name__ == "__main__":
    main()
