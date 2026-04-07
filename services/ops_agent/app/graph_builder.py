"""
Service Dependency Graph Builder
Constructs and maintains the service dependency graph from trace data.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger("aadct.ops_agent.graph")

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


class GraphBuilder:
    """
    Builds and maintains the service dependency graph.
    Converts trace-derived dependencies into graph structures for GAT inference.
    """

    def __init__(self):
        self._edges: Dict[Tuple[str, str], Dict[str, float]] = {}
        self._service_index: Dict[str, int] = {}
        self._reverse_index: Dict[int, str] = {}
        self._call_counts: Dict[Tuple[str, str], int] = defaultdict(int)

    def update_from_dependencies(self, dep_graph: Dict[str, List[str]]) -> None:
        """Update graph from a dependency mapping {caller: [callees]}."""
        for caller, callees in dep_graph.items():
            self._ensure_indexed(caller)
            for callee in callees:
                self._ensure_indexed(callee)
                edge = (caller, callee)
                self._call_counts[edge] += 1
                self._edges[edge] = {
                    "weight": min(self._call_counts[edge] / 100.0, 1.0),
                    "call_count": self._call_counts[edge],
                }

    def _ensure_indexed(self, service: str) -> int:
        """Ensure service has a node index."""
        if service not in self._service_index:
            idx = len(self._service_index)
            self._service_index[service] = idx
            self._reverse_index[idx] = service
        return self._service_index[service]

    def get_node_features(
        self, service_metrics: Dict[str, Any]
    ) -> Tuple[Any, List[str]]:
        """
        Build node feature matrix from service metrics.

        Returns:
            (feature_matrix, ordered_service_names)
            feature_matrix: [num_nodes, 8] numpy array or torch tensor
        """
        services = sorted(self._service_index.keys())
        num_nodes = len(services)

        if num_nodes == 0:
            return np.zeros((1, 8)), ["unknown"]

        features = np.zeros((num_nodes, 8))

        for i, svc in enumerate(services):
            metrics = service_metrics.get(svc)
            if metrics:
                if isinstance(metrics, dict):
                    features[i] = [
                        metrics.get("cpu_usage", 0) / 100.0,
                        metrics.get("memory_usage", 0) / 100.0,
                        min(metrics.get("latency_p50", 0) / 1000.0, 1.0),
                        min(metrics.get("latency_p95", 0) / 1000.0, 1.0),
                        min(metrics.get("latency_p99", 0) / 1000.0, 1.0),
                        metrics.get("error_rate", 0) / 100.0,
                        min(metrics.get("request_rate", 0) / 10000.0, 1.0),
                        metrics.get("saturation", 0) / 100.0,
                    ]
                else:
                    features[i] = [
                        metrics.cpu_usage / 100.0,
                        metrics.memory_usage / 100.0,
                        min(metrics.latency_p50 / 1000.0, 1.0),
                        min(metrics.latency_p95 / 1000.0, 1.0),
                        min(metrics.latency_p99 / 1000.0, 1.0),
                        metrics.error_rate / 100.0,
                        min(metrics.request_rate / 10000.0, 1.0),
                        metrics.saturation / 100.0,
                    ]

        if TORCH_AVAILABLE:
            return torch.FloatTensor(features), services
        return features, services

    def get_edge_index(self) -> Any:
        """
        Build edge index tensor for GAT.

        Returns:
            [2, num_edges] tensor/array
        """
        if not self._edges:
            if TORCH_AVAILABLE:
                return torch.zeros((2, 0), dtype=torch.long)
            return np.zeros((2, 0), dtype=np.int64)

        src_indices = []
        dst_indices = []

        for (src, dst) in self._edges:
            if src in self._service_index and dst in self._service_index:
                src_indices.append(self._service_index[src])
                dst_indices.append(self._service_index[dst])

        edge_index = np.array([src_indices, dst_indices], dtype=np.int64)

        if TORCH_AVAILABLE:
            return torch.LongTensor(edge_index)
        return edge_index

    def get_service_name(self, index: int) -> str:
        """Get service name from node index."""
        return self._reverse_index.get(index, f"unknown-{index}")

    def get_node_count(self) -> int:
        return len(self._service_index)

    def get_edge_count(self) -> int:
        return len(self._edges)

    def get_edges_list(self) -> List[Tuple[str, str]]:
        """Get edges as list of (source, target) tuples."""
        return list(self._edges.keys())
