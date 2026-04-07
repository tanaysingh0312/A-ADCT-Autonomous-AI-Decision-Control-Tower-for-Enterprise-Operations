"""
Lagrangian PPO Agent
Proximal Policy Optimization with Lagrangian constraint handling for CMDP.
Implements Actor-Critic with cost critics and adaptive Lagrange multipliers.
"""

from __future__ import annotations

import logging
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger("aadct.orchestrator.ppo")

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torch.distributions import Categorical
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available, using heuristic policy")


# ─── Neural Network Architecture ───────────────────────────────────────────

if TORCH_AVAILABLE:

    class PolicyNetwork(nn.Module):
        """Actor network: state → action probabilities."""

        def __init__(self, state_dim: int = 64, action_dim: int = 5, hidden_dim: int = 128):
            super().__init__()
            self.network = nn.Sequential(
                nn.Linear(state_dim, hidden_dim),
                nn.ReLU(),
                nn.LayerNorm(hidden_dim),
                nn.Linear(hidden_dim, hidden_dim),
                nn.ReLU(),
                nn.LayerNorm(hidden_dim),
                nn.Linear(hidden_dim, action_dim),
            )

        def forward(self, state: torch.Tensor) -> torch.Tensor:
            return F.softmax(self.network(state), dim=-1)

    class ValueNetwork(nn.Module):
        """Critic network: state → expected return V(s)."""

        def __init__(self, state_dim: int = 64, hidden_dim: int = 128):
            super().__init__()
            self.network = nn.Sequential(
                nn.Linear(state_dim, hidden_dim),
                nn.ReLU(),
                nn.LayerNorm(hidden_dim),
                nn.Linear(hidden_dim, hidden_dim),
                nn.ReLU(),
                nn.Linear(hidden_dim, 1),
            )

        def forward(self, state: torch.Tensor) -> torch.Tensor:
            return self.network(state)

    class CostCriticNetwork(nn.Module):
        """Cost critic: state → expected constraint cost."""

        def __init__(self, state_dim: int = 64, hidden_dim: int = 64):
            super().__init__()
            self.network = nn.Sequential(
                nn.Linear(state_dim, hidden_dim),
                nn.ReLU(),
                nn.Linear(hidden_dim, 1),
            )

        def forward(self, state: torch.Tensor) -> torch.Tensor:
            return self.network(state)


# ─── Lagrangian PPO Agent ───────────────────────────────────────────────────

class LagrangianPPOAgent:
    """
    PPO agent with Lagrangian constraint handling.

    Solves: max_π min_λ≥0 L(π,λ) = J(π) - Σ λ_i (E[C_i] - d_i)

    Where:
    - J(π) is the expected reward
    - C_i are constraint costs
    - d_i are constraint limits
    - λ_i are Lagrange multipliers (learned)
    """

    CONSTRAINT_NAMES = ["budget", "latency", "compliance", "error_rate"]

    def __init__(
        self,
        state_dim: int = 64,
        action_dim: int = 5,
        lr: float = 3e-4,
        clip_ratio: float = 0.2,
        gamma: float = 0.99,
        gae_lambda: float = 0.95,
        lagrangian_lr: float = 1e-3,
        lambda_init: float = 0.1,
        checkpoint_dir: str = "checkpoints",
    ):
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.clip_ratio = clip_ratio
        self.gamma = gamma
        self.gae_lambda = gae_lambda
        self.lagrangian_lr = lagrangian_lr
        self.checkpoint_dir = checkpoint_dir

        if TORCH_AVAILABLE:
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

            # Actor
            self.policy = PolicyNetwork(state_dim, action_dim).to(self.device)
            self.policy_optimizer = torch.optim.Adam(self.policy.parameters(), lr=lr)

            # Value Critic
            self.value_critic = ValueNetwork(state_dim).to(self.device)
            self.value_optimizer = torch.optim.Adam(self.value_critic.parameters(), lr=lr)

            # Cost Critics (one per constraint)
            self.cost_critics = {
                name: CostCriticNetwork(state_dim).to(self.device)
                for name in self.CONSTRAINT_NAMES
            }
            self.cost_optimizers = {
                name: torch.optim.Adam(critic.parameters(), lr=lr)
                for name, critic in self.cost_critics.items()
            }

            # Lagrange multipliers (learned)
            self.log_lambdas = {
                name: torch.tensor(np.log(max(lambda_init, 1e-8)),
                                   requires_grad=True, device=self.device)
                for name in self.CONSTRAINT_NAMES
            }
            self.lambda_optimizer = torch.optim.Adam(
                list(self.log_lambdas.values()), lr=lagrangian_lr
            )
        else:
            self.device = None
            self._heuristic_weights = np.ones(action_dim) / action_dim

        # Experience buffer
        self._buffer: List[Dict] = []
        self._max_buffer_size = 2048
        self._update_step = 0

    def select_action(
        self,
        state_vector: np.ndarray,
        feasible_mask: Optional[np.ndarray] = None,
    ) -> Tuple[int, float, Dict]:
        """
        Select action from policy given state vector.

        Args:
            state_vector: [state_dim] numpy array
            feasible_mask: [action_dim] boolean mask (True = feasible)

        Returns:
            (action_index, log_prob, info_dict)
        """
        if not TORCH_AVAILABLE:
            return self._heuristic_select(state_vector, feasible_mask)

        state_tensor = torch.FloatTensor(state_vector).unsqueeze(0).to(self.device)

        with torch.no_grad():
            action_probs = self.policy(state_tensor).squeeze(0)

            # Apply feasibility mask
            if feasible_mask is not None:
                mask = torch.BoolTensor(feasible_mask).to(self.device)
                action_probs = action_probs * mask.float()
                # Renormalize
                prob_sum = action_probs.sum()
                if prob_sum > 0:
                    action_probs = action_probs / prob_sum
                else:
                    action_probs = torch.ones(self.action_dim).to(self.device) / self.action_dim

            dist = Categorical(action_probs)
            action = dist.sample()
            log_prob = dist.log_prob(action)

            # Value estimate
            value = self.value_critic(state_tensor).item()

        info = {
            "action_probs": action_probs.cpu().numpy().tolist(),
            "value_estimate": value,
            "lambdas": {
                name: torch.exp(log_lam).item()
                for name, log_lam in self.log_lambdas.items()
            },
        }

        return action.item(), log_prob.item(), info

    def store_transition(
        self,
        state: np.ndarray,
        action: int,
        reward: float,
        constraint_costs: Dict[str, float],
        log_prob: float,
        done: bool = False,
    ) -> None:
        """Store transition in experience buffer."""
        self._buffer.append({
            "state": state,
            "action": action,
            "reward": reward,
            "constraint_costs": constraint_costs,
            "log_prob": log_prob,
            "done": done,
        })

        if len(self._buffer) >= self._max_buffer_size:
            self._buffer = self._buffer[-self._max_buffer_size:]

    def update(self, epochs: int = 10, batch_size: int = 64) -> Dict[str, float]:
        """
        Run PPO update with Lagrangian constraint handling.

        Returns training metrics.
        """
        if not TORCH_AVAILABLE or len(self._buffer) < batch_size:
            return {"status": "skipped", "buffer_size": len(self._buffer)}

        # Prepare batch
        states = torch.FloatTensor(
            np.array([t["state"] for t in self._buffer])
        ).to(self.device)
        actions = torch.LongTensor(
            [t["action"] for t in self._buffer]
        ).to(self.device)
        rewards = torch.FloatTensor(
            [t["reward"] for t in self._buffer]
        ).to(self.device)
        old_log_probs = torch.FloatTensor(
            [t["log_prob"] for t in self._buffer]
        ).to(self.device)

        # Constraint costs per constraint
        constraint_costs_batch = {
            name: torch.FloatTensor([
                t["constraint_costs"].get(name, 0.0) for t in self._buffer
            ]).to(self.device)
            for name in self.CONSTRAINT_NAMES
        }

        # Compute advantages (GAE)
        with torch.no_grad():
            values = self.value_critic(states).squeeze(-1)
            advantages = self._compute_gae(rewards, values)
            returns = advantages + values

        # Normalize advantages
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)

        metrics = {"policy_loss": 0.0, "value_loss": 0.0, "constraint_loss": 0.0}

        for _ in range(epochs):
            # Sample mini-batch
            indices = np.random.choice(len(self._buffer), min(batch_size, len(self._buffer)), replace=False)
            idx = torch.LongTensor(indices).to(self.device)

            # Policy loss
            action_probs = self.policy(states[idx])
            dist = Categorical(action_probs)
            new_log_probs = dist.log_prob(actions[idx])
            entropy = dist.entropy().mean()

            ratio = torch.exp(new_log_probs - old_log_probs[idx])
            surr1 = ratio * advantages[idx]
            surr2 = torch.clamp(ratio, 1 - self.clip_ratio, 1 + self.clip_ratio) * advantages[idx]

            # Lagrangian penalty
            lagrangian_penalty = torch.tensor(0.0, device=self.device)
            for name in self.CONSTRAINT_NAMES:
                lam = torch.exp(self.log_lambdas[name])
                cost_values = constraint_costs_batch[name][idx]
                lagrangian_penalty += lam * cost_values.mean()

            policy_loss = -(torch.min(surr1, surr2).mean() + 0.01 * entropy - lagrangian_penalty)

            self.policy_optimizer.zero_grad()
            policy_loss.backward()
            torch.nn.utils.clip_grad_norm_(self.policy.parameters(), 0.5)
            self.policy_optimizer.step()

            # Value loss
            value_pred = self.value_critic(states[idx]).squeeze(-1)
            value_loss = F.mse_loss(value_pred, returns[idx])

            self.value_optimizer.zero_grad()
            value_loss.backward()
            self.value_optimizer.step()

            # Cost critic losses
            for name in self.CONSTRAINT_NAMES:
                cost_pred = self.cost_critics[name](states[idx]).squeeze(-1)
                cost_target = constraint_costs_batch[name][idx]
                cost_loss = F.mse_loss(cost_pred, cost_target)

                self.cost_optimizers[name].zero_grad()
                cost_loss.backward()
                self.cost_optimizers[name].step()

            # Update Lagrange multipliers (dual ascent)
            lambda_loss = torch.tensor(0.0, device=self.device)
            for name in self.CONSTRAINT_NAMES:
                lam = torch.exp(self.log_lambdas[name])
                constraint_violation = constraint_costs_batch[name].mean()
                lambda_loss -= lam * constraint_violation

            self.lambda_optimizer.zero_grad()
            lambda_loss.backward()
            self.lambda_optimizer.step()

            # Clamp lambdas
            with torch.no_grad():
                for name in self.CONSTRAINT_NAMES:
                    self.log_lambdas[name].clamp_(min=-10, max=10)

            metrics["policy_loss"] += policy_loss.item()
            metrics["value_loss"] += value_loss.item()

        self._update_step += 1

        # Average metrics
        for k in metrics:
            metrics[k] /= epochs

        metrics["update_step"] = self._update_step
        metrics["buffer_size"] = len(self._buffer)
        metrics["lambdas"] = {
            name: torch.exp(log_lam).item()
            for name, log_lam in self.log_lambdas.items()
        }

        logger.info(f"PPO update #{self._update_step}: {metrics}")
        return metrics

    def _compute_gae(
        self,
        rewards: "torch.Tensor",
        values: "torch.Tensor",
    ) -> "torch.Tensor":
        """Compute Generalized Advantage Estimation."""
        advantages = torch.zeros_like(rewards)
        last_gae = 0.0

        for t in reversed(range(len(rewards))):
            if t == len(rewards) - 1:
                next_value = 0.0
            else:
                next_value = values[t + 1]

            delta = rewards[t] + self.gamma * next_value - values[t]
            advantages[t] = last_gae = delta + self.gamma * self.gae_lambda * last_gae

        return advantages

    def _heuristic_select(
        self,
        state_vector: np.ndarray,
        feasible_mask: Optional[np.ndarray],
    ) -> Tuple[int, float, Dict]:
        """Heuristic action selection when PyTorch is unavailable."""
        # Simple rule-based policy
        scores = np.zeros(self.action_dim)

        # Extract key features
        if len(state_vector) >= 6:
            cpu = state_vector[0]
            mem = state_vector[1]
            err = state_vector[2]
            lat = state_vector[3]

            # Scale if high CPU/memory
            scores[0] = 0.3 * cpu + 0.2 * mem
            # Restart if high errors
            scores[1] = 0.5 * err
            # Throttle if high latency
            scores[2] = 0.4 * lat
            # Rollback if very high errors
            scores[3] = 0.6 * err if err > 0.3 else 0.0
            # Isolate if extreme
            scores[4] = 0.4 * err + 0.3 * lat if err > 0.5 else 0.0

        # Apply feasibility mask
        if feasible_mask is not None:
            scores *= feasible_mask

        # Softmax
        exp_scores = np.exp(scores - np.max(scores))
        probs = exp_scores / (exp_scores.sum() + 1e-8)

        action = np.random.choice(self.action_dim, p=probs)
        return action, float(np.log(probs[action] + 1e-8)), {"action_probs": probs.tolist()}

    def save_checkpoint(self, path: Optional[str] = None) -> str:
        """Save model checkpoint."""
        if not TORCH_AVAILABLE:
            return "no_torch"

        path = path or os.path.join(self.checkpoint_dir, f"ppo_step_{self._update_step}.pt")
        os.makedirs(os.path.dirname(path), exist_ok=True)

        checkpoint = {
            "policy_state": self.policy.state_dict(),
            "value_critic_state": self.value_critic.state_dict(),
            "cost_critics_state": {
                name: critic.state_dict()
                for name, critic in self.cost_critics.items()
            },
            "log_lambdas": {
                name: lam.detach().cpu() for name, lam in self.log_lambdas.items()
            },
            "update_step": self._update_step,
        }
        torch.save(checkpoint, path)
        logger.info(f"Saved checkpoint to {path}")
        return path

    def load_checkpoint(self, path: str) -> bool:
        """Load model checkpoint."""
        if not TORCH_AVAILABLE:
            return False

        try:
            checkpoint = torch.load(path, map_location=self.device)
            self.policy.load_state_dict(checkpoint["policy_state"])
            self.value_critic.load_state_dict(checkpoint["value_critic_state"])
            for name, state in checkpoint["cost_critics_state"].items():
                if name in self.cost_critics:
                    self.cost_critics[name].load_state_dict(state)
            self._update_step = checkpoint.get("update_step", 0)
            logger.info(f"Loaded checkpoint from {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to load checkpoint: {e}")
            return False
