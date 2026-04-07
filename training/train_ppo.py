"""
PPO Offline Training Script
Trains the Lagrangian PPO policy using simulated infrastructure traces.
"""

from __future__ import annotations

import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from shared.schemas import ActionType, StateVector, ServiceMetrics, AgentOutput
from services.orchestrator.app.cmdp import CMDPConfig, CMDPEnvironment
from services.orchestrator.app.ppo_agent import LagrangianPPOAgent

ACTION_LIST = [
    ActionType.SCALE,
    ActionType.RESTART,
    ActionType.THROTTLE,
    ActionType.ROLLBACK,
    ActionType.ISOLATE,
]
ACTION_TO_IDX = {a.value: i for i, a in enumerate(ACTION_LIST)}


def load_traces(data_path: str = "training/data/traces.jsonl", max_steps: int = 50000):
    """Load simulated trace data."""
    steps = []
    if not os.path.exists(data_path):
        print(f"Data file not found: {data_path}")
        print("Run: python training/simulate_traces.py first")
        return steps

    with open(data_path, "r") as f:
        for i, line in enumerate(f):
            if i >= max_steps:
                break
            steps.append(json.loads(line))

    print(f"Loaded {len(steps)} steps from {data_path}")
    return steps


def trace_to_state_vector(step_data: dict) -> StateVector:
    """Convert trace data to StateVector."""
    services = {}
    for name, metrics_dict in step_data.get("services", {}).items():
        services[name] = ServiceMetrics(
            service_name=name,
            **{k: v for k, v in metrics_dict.items() if k != "service_name"}
        )

    cpu_values = [m.cpu_usage for m in services.values()]
    mem_values = [m.memory_usage for m in services.values()]
    err_values = [m.error_rate for m in services.values()]
    lat_values = [m.latency_p99 for m in services.values()]

    return StateVector(
        services=services,
        global_cpu_avg=float(np.mean(cpu_values)) if cpu_values else 0,
        global_memory_avg=float(np.mean(mem_values)) if mem_values else 0,
        global_error_rate=float(np.mean(err_values)) if err_values else 0,
        global_latency_p99=float(np.percentile(lat_values, 99)) if lat_values else 0,
        total_services=len(services),
        unhealthy_services=sum(
            1 for m in services.values()
            if m.error_rate > 5 or m.cpu_usage > 90 or m.latency_p99 > 500
        ),
    )


def create_mock_agent_outputs(
    step_data: dict,
    state: StateVector,
    optimal: dict,
) -> list:
    """Create mock agent outputs based on optimal action labels."""
    action = ActionType(optimal.get("action", "noop"))
    target = optimal.get("target", "none")

    outputs = [
        AgentOutput(
            agent_name="ops-agent",
            agent_type="operations",
            action=action,
            target_service=target,
            confidence=0.8,
            utility=0.7,
            risk=0.2,
            cost=1.5,
            compliance_score=0.95,
            reasoning_trace=f"Training: {optimal.get('reason', '')}",
        ),
        AgentOutput(
            agent_name="risk-agent",
            agent_type="risk",
            action=action,
            target_service=target,
            confidence=0.75,
            utility=0.6,
            risk=0.25,
            cost=0.0,
            compliance_score=1.0,
            reasoning_trace="Training risk assessment",
        ),
    ]
    return outputs


def train(
    data_path: str = "training/data/traces.jsonl",
    checkpoint_dir: str = "training/checkpoints",
    num_epochs: int = 5,
    batch_size: int = 64,
    max_steps: int = 50000,
):
    """Run offline PPO training."""
    print("=" * 60)
    print("A-ADCT Offline PPO Training")
    print("=" * 60)

    # Load data
    traces = load_traces(data_path, max_steps)
    if not traces:
        return

    # Initialize
    cmdp_config = CMDPConfig()
    cmdp = CMDPEnvironment(cmdp_config)
    agent = LagrangianPPOAgent(
        state_dim=64,
        action_dim=5,
        lr=3e-4,
        clip_ratio=0.2,
        gamma=0.99,
        gae_lambda=0.95,
        lagrangian_lr=1e-3,
        checkpoint_dir=checkpoint_dir,
    )

    os.makedirs(checkpoint_dir, exist_ok=True)
    start_time = time.time()
    total_reward = 0
    step_count = 0

    print(f"\nTraining on {len(traces)} steps for {num_epochs} epochs...")

    for epoch in range(num_epochs):
        epoch_reward = 0
        epoch_steps = 0

        for step_data in traces:
            # Convert to state vector
            state = trace_to_state_vector(step_data)
            optimal = step_data.get("optimal_action", {})

            if optimal.get("action") == "noop":
                continue

            # Create agent outputs
            agent_outputs = create_mock_agent_outputs(step_data, state, optimal)

            # Get state vector for policy
            state_vec = cmdp.state_to_vector(state)
            if optimal["action"] in ACTION_TO_IDX:
                target_action = ACTION_TO_IDX[optimal["action"]]
            else:
                continue

            # Select action from policy
            action_idx, log_prob, info = agent.select_action(state_vec)

            # Compute reward
            action_type = ACTION_LIST[action_idx]
            reward = cmdp.compute_reward(state, action_type, agent_outputs)

            # Bonus for matching expert action
            if action_idx == target_action:
                reward += 0.2

            # Compute constraint costs
            constraint_costs = cmdp.compute_constraint_costs(
                state, action_type, agent_outputs
            )

            # Store transition
            agent.store_transition(
                state=state_vec,
                action=action_idx,
                reward=reward,
                constraint_costs=constraint_costs,
                log_prob=log_prob,
            )

            epoch_reward += reward
            epoch_steps += 1
            step_count += 1

            # Update periodically
            if len(agent._buffer) >= batch_size * 4:
                metrics = agent.update(epochs=4, batch_size=batch_size)
                agent._buffer = agent._buffer[-batch_size:]

        # End of epoch
        avg_reward = epoch_reward / max(epoch_steps, 1)
        total_reward += epoch_reward
        elapsed = time.time() - start_time

        print(
            f"Epoch {epoch + 1}/{num_epochs}: "
            f"avg_reward={avg_reward:.4f}, "
            f"steps={epoch_steps}, "
            f"total_steps={step_count}, "
            f"elapsed={elapsed:.1f}s"
        )

        # Save checkpoint
        ckpt_path = os.path.join(checkpoint_dir, f"ppo_epoch_{epoch + 1}.pt")
        agent.save_checkpoint(ckpt_path)

    # Final checkpoint
    final_path = os.path.join(checkpoint_dir, "latest.pt")
    agent.save_checkpoint(final_path)

    total_time = time.time() - start_time
    print(f"\nTraining complete in {total_time:.1f}s")
    print(f"Total steps: {step_count}")
    print(f"Average reward: {total_reward / max(step_count, 1):.4f}")
    print(f"Final checkpoint: {final_path}")


if __name__ == "__main__":
    train()
