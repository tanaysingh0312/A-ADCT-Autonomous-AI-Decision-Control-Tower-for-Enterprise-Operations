"""
Google Cluster Trace Simulator
Generates realistic infrastructure telemetry data for offline RL training.
Simulates workload patterns, failure scenarios, and cascading failures.
"""

from __future__ import annotations

import json
import math
import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

import numpy as np

# ─── Service Topology ──────────────────────────────────────────

SERVICES = [
    {"name": "api-gateway", "tier": "frontend", "base_cpu": 30, "base_mem": 40, "base_rps": 5000},
    {"name": "auth-service", "tier": "middleware", "base_cpu": 20, "base_mem": 30, "base_rps": 3000},
    {"name": "user-service", "tier": "middleware", "base_cpu": 25, "base_mem": 35, "base_rps": 2000},
    {"name": "order-service", "tier": "middleware", "base_cpu": 35, "base_mem": 45, "base_rps": 1500},
    {"name": "payment-service", "tier": "middleware", "base_cpu": 15, "base_mem": 25, "base_rps": 800},
    {"name": "inventory-service", "tier": "middleware", "base_cpu": 20, "base_mem": 30, "base_rps": 1000},
    {"name": "notification-service", "tier": "backend", "base_cpu": 10, "base_mem": 20, "base_rps": 500},
    {"name": "search-service", "tier": "middleware", "base_cpu": 40, "base_mem": 50, "base_rps": 2500},
    {"name": "cache-service", "tier": "backend", "base_cpu": 15, "base_mem": 60, "base_rps": 8000},
    {"name": "db-proxy", "tier": "backend", "base_cpu": 25, "base_mem": 35, "base_rps": 4000},
]

DEPENDENCIES = {
    "api-gateway": ["auth-service", "user-service", "order-service", "search-service"],
    "auth-service": ["db-proxy", "cache-service"],
    "user-service": ["db-proxy", "cache-service"],
    "order-service": ["payment-service", "inventory-service", "db-proxy"],
    "payment-service": ["db-proxy", "notification-service"],
    "inventory-service": ["db-proxy", "cache-service"],
    "search-service": ["db-proxy", "cache-service"],
    "notification-service": [],
    "cache-service": [],
    "db-proxy": [],
}


class FailureScenario:
    """Defines a failure injection scenario."""

    def __init__(self, name: str, target: str, duration_steps: int, params: Dict):
        self.name = name
        self.target = target
        self.duration_steps = duration_steps
        self.params = params


FAILURE_SCENARIOS = [
    FailureScenario("cpu_spike", "order-service", 20, {"cpu_boost": 60, "latency_boost": 300}),
    FailureScenario("memory_leak", "user-service", 50, {"mem_growth_rate": 1.5}),
    FailureScenario("error_surge", "payment-service", 15, {"error_rate": 45}),
    FailureScenario("traffic_surge", "api-gateway", 30, {"rps_multiplier": 3.0}),
    FailureScenario("cascade_failure", "db-proxy", 25, {"cpu_boost": 50, "error_rate": 30, "cascade": True}),
    FailureScenario("latency_spike", "search-service", 10, {"latency_boost": 800}),
    FailureScenario("resource_exhaustion", "cache-service", 20, {"cpu_boost": 40, "mem_boost": 35}),
]


class TraceSimulator:
    """
    Simulates Google Cluster Trace-style workload data.
    Generates realistic time-series telemetry with failure injection.
    """

    def __init__(self, seed: int = 42):
        self.rng = np.random.RandomState(seed)
        random.seed(seed)
        self.step = 0
        self._active_failures: List[Tuple[FailureScenario, int]] = []

    def generate_episode(
        self,
        num_steps: int = 500,
        failure_probability: float = 0.05,
    ) -> List[Dict]:
        """Generate a full episode of telemetry data."""
        episode = []
        self.step = 0
        self._active_failures = []

        for t in range(num_steps):
            self.step = t

            # Maybe inject failure
            if self.rng.random() < failure_probability and not self._active_failures:
                scenario = random.choice(FAILURE_SCENARIOS)
                self._active_failures.append((scenario, t))

            # Clean expired failures
            self._active_failures = [
                (s, start) for s, start in self._active_failures
                if t - start < s.duration_steps
            ]

            # Generate state
            state = self._generate_state(t)
            state["step"] = t
            state["active_failures"] = [
                {"name": s.name, "target": s.target, "elapsed": t - start}
                for s, start in self._active_failures
            ]

            # Determine optimal action (label for supervised pretraining)
            state["optimal_action"] = self._determine_optimal_action(state)

            episode.append(state)

        return episode

    def _generate_state(self, t: int) -> Dict:
        """Generate system state at time step t."""
        # Diurnal pattern (simulates day/night traffic)
        hour = (t % 288) / 12.0  # 288 steps = 24 hours at 5-min intervals
        diurnal = 0.5 + 0.5 * math.sin(2 * math.pi * (hour - 6) / 24)

        services = {}
        for svc in SERVICES:
            metrics = self._generate_service_metrics(svc, diurnal, t)
            services[svc["name"]] = metrics

        # Apply failure effects
        for scenario, start in self._active_failures:
            elapsed = t - start
            progress = elapsed / scenario.duration_steps
            self._apply_failure(services, scenario, progress)

        # Propagate effects through dependencies
        self._propagate_effects(services)

        return {
            "timestamp": (datetime(2024, 1, 1) + timedelta(minutes=t * 5)).isoformat(),
            "services": services,
            "dependencies": DEPENDENCIES,
        }

    def _generate_service_metrics(self, svc: Dict, diurnal: float, t: int) -> Dict:
        """Generate metrics for a single service."""
        noise = self.rng.normal(0, 1) * 3

        rps = svc["base_rps"] * diurnal * (1 + self.rng.normal(0, 0.1))
        cpu = svc["base_cpu"] * diurnal + noise + self.rng.normal(0, 2)
        mem = svc["base_mem"] + self.rng.normal(0, 3)

        # Latency correlates with CPU and RPS
        base_latency = 20 + (cpu / 100) * 50
        latency_p50 = max(5, base_latency + self.rng.normal(0, 5))
        latency_p95 = latency_p50 * (1.5 + self.rng.uniform(0, 0.5))
        latency_p99 = latency_p95 * (1.3 + self.rng.uniform(0, 0.3))

        error_rate = max(0, 0.5 + self.rng.normal(0, 0.3))

        return {
            "cpu_usage": float(np.clip(cpu, 0, 100)),
            "memory_usage": float(np.clip(mem, 0, 100)),
            "latency_p50": float(max(1, latency_p50)),
            "latency_p95": float(max(1, latency_p95)),
            "latency_p99": float(max(1, latency_p99)),
            "error_rate": float(np.clip(error_rate, 0, 100)),
            "request_rate": float(max(0, rps)),
            "saturation": float(np.clip(cpu * 0.8 + mem * 0.2, 0, 100)),
            "pod_count": max(1, int(rps / 1000) + 1),
            "restart_count": 0,
        }

    def _apply_failure(self, services: Dict, scenario: FailureScenario, progress: float):
        """Apply failure effects to target service."""
        target = services.get(scenario.target)
        if not target:
            return

        params = scenario.params
        # Ramp up, plateau, ramp down
        intensity = min(progress * 3, 1.0) if progress < 0.7 else max(0, 1.0 - (progress - 0.7) * 3)

        if "cpu_boost" in params:
            target["cpu_usage"] = min(100, target["cpu_usage"] + params["cpu_boost"] * intensity)

        if "mem_boost" in params:
            target["memory_usage"] = min(100, target["memory_usage"] + params["mem_boost"] * intensity)

        if "mem_growth_rate" in params:
            target["memory_usage"] = min(100, target["memory_usage"] + params["mem_growth_rate"] * progress * 40)

        if "error_rate" in params:
            target["error_rate"] = min(100, target["error_rate"] + params["error_rate"] * intensity)

        if "latency_boost" in params:
            target["latency_p99"] += params["latency_boost"] * intensity
            target["latency_p95"] += params["latency_boost"] * intensity * 0.7
            target["latency_p50"] += params["latency_boost"] * intensity * 0.3

        if "rps_multiplier" in params:
            target["request_rate"] *= 1 + (params["rps_multiplier"] - 1) * intensity
            target["cpu_usage"] = min(100, target["cpu_usage"] + 20 * intensity)

        target["saturation"] = min(100, target["cpu_usage"] * 0.7 + target["memory_usage"] * 0.3)

    def _propagate_effects(self, services: Dict):
        """Propagate failure effects through dependencies."""
        for parent, children in DEPENDENCIES.items():
            parent_metrics = services.get(parent)
            if not parent_metrics:
                continue

            # If parent is degraded, affect children
            if parent_metrics["error_rate"] > 10 or parent_metrics["latency_p99"] > 300:
                degradation = (
                    parent_metrics["error_rate"] / 100 * 0.3 +
                    min(parent_metrics["latency_p99"] / 1000, 1) * 0.3
                )

                for child in children:
                    child_metrics = services.get(child)
                    if child_metrics:
                        child_metrics["latency_p99"] += degradation * 100
                        child_metrics["error_rate"] = min(
                            100, child_metrics["error_rate"] + degradation * 10
                        )

    def _determine_optimal_action(self, state: Dict) -> Dict:
        """Determine the optimal action based on the current state (for training labels)."""
        services = state["services"]
        failures = state.get("active_failures", [])

        if not failures:
            return {"action": "noop", "target": "none", "reason": "No issues detected"}

        # Find the most affected service
        worst_service = None
        worst_score = 0

        for name, m in services.items():
            score = (
                m["error_rate"] / 100 * 0.4 +
                m["cpu_usage"] / 100 * 0.2 +
                min(m["latency_p99"] / 1000, 1) * 0.3 +
                m["saturation"] / 100 * 0.1
            )
            if score > worst_score:
                worst_score = score
                worst_service = name

        if not worst_service:
            return {"action": "noop", "target": "none", "reason": "No critical issues"}

        m = services[worst_service]

        # Decision logic
        if m["error_rate"] > 30:
            action = "rollback"
            reason = f"High error rate ({m['error_rate']:.1f}%)"
        elif m["cpu_usage"] > 85 or m["saturation"] > 80:
            action = "scale"
            reason = f"CPU saturation ({m['cpu_usage']:.1f}%)"
        elif m["memory_usage"] > 90:
            action = "restart"
            reason = f"Memory exhaustion ({m['memory_usage']:.1f}%)"
        elif m["latency_p99"] > 500:
            action = "throttle"
            reason = f"Latency spike ({m['latency_p99']:.0f}ms)"
        elif m["error_rate"] > 50:
            action = "isolate"
            reason = f"Critical failure ({m['error_rate']:.1f}%)"
        else:
            action = "scale"
            reason = f"General degradation (score={worst_score:.3f})"

        return {"action": action, "target": worst_service, "reason": reason}


def generate_training_dataset(
    num_episodes: int = 100,
    steps_per_episode: int = 500,
    output_path: str = "training/data/traces.jsonl",
) -> str:
    """Generate training dataset as JSONL file."""
    import os
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    simulator = TraceSimulator(seed=42)
    total_steps = 0

    with open(output_path, "w") as f:
        for ep in range(num_episodes):
            episode = simulator.generate_episode(
                num_steps=steps_per_episode,
                failure_probability=0.03 + (ep / num_episodes) * 0.05,
            )
            for step_data in episode:
                step_data["episode_id"] = ep
                f.write(json.dumps(step_data, default=str) + "\n")
                total_steps += 1

            if (ep + 1) % 10 == 0:
                print(f"Generated {ep + 1}/{num_episodes} episodes ({total_steps} steps)")

    print(f"Dataset saved to {output_path}: {num_episodes} episodes, {total_steps} total steps")
    return output_path


if __name__ == "__main__":
    generate_training_dataset()
