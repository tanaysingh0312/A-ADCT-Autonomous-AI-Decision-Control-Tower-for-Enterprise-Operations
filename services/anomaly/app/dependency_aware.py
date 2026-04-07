"""
Dependency-Aware Anomaly Analysis
Correlates anomalies across service dependencies to identify propagation patterns.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Dict, List

from shared.schemas import (
    AnomalySignal, DependencyAnomalySignal, StateVector
)
from shared.redis_client import RedisCache

logger = logging.getLogger("aadct.anomaly.dependency")


class DependencyAwareAnalyzer:
    """
    Analyzes anomalies in the context of service dependencies.
    Identifies propagation patterns and causal relationships.
    """

    def __init__(self, cache: RedisCache, temporal_window: int = 60):
        self.cache = cache
        self.temporal_window = temporal_window
        self._anomaly_history: Dict[str, List[AnomalySignal]] = defaultdict(list)

    async def analyze(
        self,
        anomalies: List[AnomalySignal],
        state: StateVector,
    ) -> List[DependencyAnomalySignal]:
        """
        Analyze anomalies considering service dependencies.
        Returns dependency-aware signals showing propagation.
        """
        # Update history
        for anomaly in anomalies:
            if anomaly.is_anomalous:
                history = self._anomaly_history[anomaly.service_name]
                history.append(anomaly)
                # Keep only recent history
                if len(history) > 100:
                    self._anomaly_history[anomaly.service_name] = history[-100:]

        # Get dependency graph
        dep_graph = await self.cache.get("graph:dependencies")
        if not dep_graph:
            return []

        # Find anomalous services
        anomalous_services = {
            a.service_name for a in anomalies if a.is_anomalous
        }

        if not anomalous_services:
            return []

        signals = []

        for source_service in anomalous_services:
            # Find downstream services affected
            downstream = dep_graph.get(source_service, [])
            affected_downstream = [
                s for s in downstream if s in anomalous_services
            ]

            if affected_downstream:
                # Calculate propagation score based on correlation
                prop_score = self._compute_propagation_score(
                    source_service, affected_downstream, anomalies
                )

                signals.append(DependencyAnomalySignal(
                    source_service=source_service,
                    affected_services=affected_downstream,
                    propagation_score=prop_score,
                    causal_direction="downstream",
                ))

            # Check upstream dependencies
            upstream = self._find_upstream(source_service, dep_graph)
            affected_upstream = [
                s for s in upstream if s in anomalous_services
            ]

            if affected_upstream:
                prop_score = self._compute_propagation_score(
                    source_service, affected_upstream, anomalies
                )

                signals.append(DependencyAnomalySignal(
                    source_service=source_service,
                    affected_services=affected_upstream,
                    propagation_score=prop_score,
                    causal_direction="upstream",
                ))

        # Sort by propagation score (highest first)
        signals.sort(key=lambda s: s.propagation_score, reverse=True)

        logger.info(
            f"Dependency analysis: {len(signals)} propagation signals, "
            f"{len(anomalous_services)} anomalous services"
        )

        return signals

    def _compute_propagation_score(
        self,
        source: str,
        affected: List[str],
        anomalies: List[AnomalySignal],
    ) -> float:
        """
        Compute propagation score based on anomaly correlation.
        Higher score = stronger evidence of causal propagation.
        """
        if not affected:
            return 0.0

        # Get anomaly scores
        scores = {}
        for a in anomalies:
            if a.is_anomalous:
                scores[a.service_name] = abs(a.anomaly_score)

        source_score = scores.get(source, 0.0)
        affected_scores = [scores.get(s, 0.0) for s in affected]

        if not affected_scores:
            return 0.0

        # Propagation score components:
        # 1. Coverage: fraction of downstream services affected
        coverage = len(affected) / max(len(affected) + 1, 1)

        # 2. Severity correlation: how similar are the severity levels
        avg_affected = sum(affected_scores) / len(affected_scores)
        severity_corr = 1.0 - abs(source_score - avg_affected)

        # 3. Historical frequency: has this pattern happened before
        hist_freq = min(
            len(self._anomaly_history.get(source, [])) / 10.0, 1.0
        )

        # Weighted combination
        score = 0.4 * coverage + 0.4 * max(severity_corr, 0) + 0.2 * hist_freq
        return min(max(score, 0.0), 1.0)

    def _find_upstream(
        self, service: str, dep_graph: Dict[str, List[str]]
    ) -> List[str]:
        """Find services that depend on the given service (upstream callers)."""
        upstream = []
        for caller, callees in dep_graph.items():
            if service in callees:
                upstream.append(caller)
        return upstream
