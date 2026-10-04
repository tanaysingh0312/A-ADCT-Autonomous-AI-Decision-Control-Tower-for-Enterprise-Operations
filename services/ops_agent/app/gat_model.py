"""
Graph Attention Network (GAT) Model
2-layer GAT for root cause analysis on service dependency graphs.
Uses attention mechanism to reveal which dependencies contribute to issues.
"""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger("aadct.ops_agent.gat")

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not available, GAT will use fallback heuristic mode")

try:
    from torch_geometric.nn import GATv2Conv
    PYG_AVAILABLE = True
except ImportError:
    PYG_AVAILABLE = False
    logger.warning("PyTorch Geometric not available, using custom GAT implementation")


# ─── Custom GAT Layer (fallback when PyG unavailable) ──────────────────────

if TORCH_AVAILABLE:

    class GATLayer(nn.Module):
        """Custom Graph Attention Layer (when PyG is not installed)."""

        def __init__(self, in_features: int, out_features: int, num_heads: int = 4, dropout: float = 0.1):
            super().__init__()
            self.num_heads = num_heads
            self.out_features = out_features
            self.head_dim = out_features // num_heads

            self.W = nn.Linear(in_features, out_features, bias=False)
            self.a_src = nn.Parameter(torch.zeros(num_heads, self.head_dim))
            self.a_dst = nn.Parameter(torch.zeros(num_heads, self.head_dim))
            nn.init.xavier_uniform_(self.a_src.unsqueeze(0))
            nn.init.xavier_uniform_(self.a_dst.unsqueeze(0))
            self.leaky_relu = nn.LeakyReLU(0.2)
            self.dropout = nn.Dropout(dropout)

        def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
            """
            Args:
                x: Node features [num_nodes, in_features]
                edge_index: Edge indices [2, num_edges]
            Returns:
                Updated node features and attention weights
            """
            N = x.size(0)
            h = self.W(x)  # [N, out_features]
            h = h.view(N, self.num_heads, self.head_dim)  # [N, heads, head_dim]

            src, dst = edge_index  # [num_edges], [num_edges]

            # Attention scores
            e_src = (h[src] * self.a_src.unsqueeze(0)).sum(dim=-1)  # [num_edges, heads]
            e_dst = (h[dst] * self.a_dst.unsqueeze(0)).sum(dim=-1)  # [num_edges, heads]
            e = self.leaky_relu(e_src + e_dst)  # [num_edges, heads]

            # Softmax over neighbors
            alpha = torch.zeros(N, N, self.num_heads, device=x.device)
            alpha[dst, src] = e
            alpha = F.softmax(alpha, dim=1)
            alpha = self.dropout(alpha)

            # Aggregate
            # For each node, weighted sum of neighbor features
            attn_weights = alpha[edge_index[1], edge_index[0]]  # [num_edges, heads]
            out = torch.zeros(N, self.num_heads, self.head_dim, device=x.device)

            for i in range(edge_index.size(1)):
                s, d = src[i], dst[i]
                out[d] += attn_weights[i].unsqueeze(-1) * h[s]

            out = out.view(N, -1)  # [N, out_features]
            return out, alpha


    class ServiceGAT(nn.Module):
        """
        2-layer Graph Attention Network for infrastructure root cause analysis.

        Input: Service metrics as node features + dependency graph
        Output: Per-node root cause probability + recommended action scores
        """

        def __init__(
            self,
            node_feature_dim: int = 8,
            hidden_dim: int = 64,
            num_heads: int = 4,
            num_layers: int = 3,
            num_actions: int = 5,
            dropout: float = 0.1,
        ):
            super().__init__()
            self.node_feature_dim = node_feature_dim
            self.hidden_dim = hidden_dim
            self.num_actions = num_actions

            # Input projection
            self.input_proj = nn.Linear(node_feature_dim, hidden_dim)

            # GAT layers
            if PYG_AVAILABLE:
                self.gat_layers = nn.ModuleList([
                    GATv2Conv(
                        hidden_dim, hidden_dim // num_heads,
                        heads=num_heads, dropout=dropout, concat=True
                    )
                    for _ in range(num_layers)
                ])
            else:
                self.gat_layers = nn.ModuleList([
                    GATLayer(hidden_dim, hidden_dim, num_heads, dropout)
                    for _ in range(num_layers)
                ])

            self.layer_norms = nn.ModuleList([
                nn.LayerNorm(hidden_dim) for _ in range(num_layers)
            ])

            # Output heads
            self.root_cause_head = nn.Sequential(
                nn.Linear(hidden_dim, hidden_dim // 2),
                nn.ReLU(),
                nn.Dropout(dropout),
                nn.Linear(hidden_dim // 2, 1),
                nn.Sigmoid(),
            )

            self.action_head = nn.Sequential(
                nn.Linear(hidden_dim, hidden_dim // 2),
                nn.ReLU(),
                nn.Dropout(dropout),
                nn.Linear(hidden_dim // 2, num_actions),
            )

            self.performance_head = nn.Sequential(
                nn.Linear(hidden_dim, hidden_dim // 2),
                nn.ReLU(),
                nn.Linear(hidden_dim // 2, 1),
                nn.Sigmoid(),
            )

        def forward(
            self, x: torch.Tensor, edge_index: torch.Tensor
        ) -> Dict[str, torch.Tensor]:
            """
            Forward pass.

            Args:
                x: Node features [num_nodes, node_feature_dim]
                edge_index: Edge indices [2, num_edges]

            Returns:
                Dict with root_cause_prob, action_scores, performance_gain, attention_weights
            """
            h = self.input_proj(x)
            attention_weights = []

            for i, gat_layer in enumerate(self.gat_layers):
                residual = h
                if PYG_AVAILABLE:
                    h, attn = gat_layer(h, edge_index, return_attention_weights=True)
                    attention_weights.append(attn)
                else:
                    h, attn = gat_layer(h, edge_index)
                    attention_weights.append(attn)
                h = F.elu(h)
                h = self.layer_norms[i](h + residual)

            # Output predictions
            root_cause_prob = self.root_cause_head(h).squeeze(-1)
            action_scores = self.action_head(h)
            performance_gain = self.performance_head(h).squeeze(-1)

            return {
                "root_cause_prob": root_cause_prob,
                "action_scores": action_scores,
                "performance_gain": performance_gain,
                "node_embeddings": h,
                "attention_weights": attention_weights,
            }


# ─── Fallback Heuristic Model ──────────────────────────────────────────────

class HeuristicGAT:
    """
    Fallback heuristic-based root cause analyzer when PyTorch is unavailable.
    Uses graph topology and metric severity for analysis.
    """

    def __init__(self):
        self.action_names = ["scale", "restart", "throttle", "rollback", "isolate"]

    def analyze(
        self,
        node_features: Dict[str, List[float]],
        edges: List[Tuple[str, str]],
    ) -> Dict[str, Dict]:
        """
        Heuristic root cause analysis.

        Args:
            node_features: {service_name: [cpu, mem, lat_p50, lat_p95, lat_p99, err, rps, sat]}
            edges: [(caller, callee), ...]
        """
        results = {}

        # Build adjacency
        in_degree = {}
        out_degree = {}
        for src, dst in edges:
            out_degree[src] = out_degree.get(src, 0) + 1
            in_degree[dst] = in_degree.get(dst, 0) + 1

        for service, features in node_features.items():
            cpu, mem, lat50, lat95, lat99, err, rps, sat = features

            # Severity score (higher = more problematic)
            severity = (
                0.20 * min(cpu / 100, 1.0) +
                0.15 * min(mem / 100, 1.0) +
                0.25 * min(lat99 / 1000, 1.0) +
                0.25 * min(err / 100, 1.0) +
                0.15 * min(sat / 100, 1.0)
            )

            # Root cause probability: high severity + high out-degree = likely root cause
            out_d = out_degree.get(service, 0)
            in_d = in_degree.get(service, 0)
            root_cause_prob = severity * (1.0 + 0.1 * out_d) / (1.0 + 0.05 * in_d)
            root_cause_prob = min(root_cause_prob, 1.0)

            # Determine best action
            action_scores = self._compute_action_scores(features)

            # Performance gain estimate
            perf_gain = severity * 0.6  # rough estimate

            results[service] = {
                "root_cause_prob": float(root_cause_prob),
                "action_scores": {
                    name: float(score)
                    for name, score in zip(self.action_names, action_scores)
                },
                "performance_gain": float(perf_gain),
                "severity": float(severity),
            }

        return results

    def _compute_action_scores(self, features: List[float]) -> List[float]:
        """Compute action scores based on feature patterns."""
        cpu, mem, lat50, lat95, lat99, err, rps, sat = features

        scores = [0.0] * 5  # scale, restart, throttle, rollback, isolate

        # Scale: high CPU/memory/saturation with high request rate
        if cpu > 70 or sat > 70:
            scores[0] = 0.3 + 0.7 * (cpu / 100)

        # Restart: high error rate, memory leaks
        if err > 10 or (mem > 85 and cpu < 50):
            scores[1] = 0.3 + 0.7 * (err / 100)

        # Throttle: high request rate causing latency
        if rps > 1000 and lat99 > 500:
            scores[2] = 0.3 + 0.5 * min(lat99 / 2000, 1.0)

        # Rollback: sudden error spike
        if err > 30:
            scores[3] = 0.4 + 0.6 * (err / 100)

        # Isolate: extreme failure, protect upstream
        if err > 50 or (cpu > 95 and lat99 > 2000):
            scores[4] = 0.5 + 0.5 * min(err / 100, 1.0)

        # Normalize
        total = sum(scores) + 1e-6
        return [s / total for s in scores]


def create_gat_model(config=None):
    """Factory: create GAT model, falling back to heuristic if PyTorch unavailable."""
    if TORCH_AVAILABLE:
        model = ServiceGAT(
            node_feature_dim=config.node_feature_dim if config else 8,
            hidden_dim=config.gat_hidden_dim if config else 64,
            num_heads=config.gat_num_heads if config else 4,
            num_layers=config.gat_num_layers if config else 3,
            dropout=config.gat_dropout if config else 0.1,
        )
        model.eval()
        return model
    else:
        return HeuristicGAT()
