"""
Feature Engineering for State Vector S_t
Aggregates raw telemetry into normalized feature vectors for ML consumption.
"""

from __future__ import annotations

import logging
from typing import Dict, List

import numpy as np

from shared.schemas import ServiceMetrics, StateVector
from shared.redis_client import RedisCache

logger = logging.getLogger("aadct.telemetry.features")


class FeatureEngineer:
    """Constructs normalized state vectors from raw telemetry data."""

    def __init__(
        self,
        cache: RedisCache,
        window_sizes: List[int] = None,
    ):
        self.cache = cache
        self.window_sizes = window_sizes or [60, 300, 900]

    async def build_state_vector(self) -> StateVector:
        """
        Build the current system state vector S_t.
        Aggregates all service metrics into a unified representation.
        """
        state = StateVector()

        # Get all known services from cache keys
        # In production, this would come from a service registry
        services = await self._discover_services()

        if not services:
            logger.warning("No services found for state vector construction")
            return state

        cpu_values = []
        mem_values = []
        error_values = []
        latency_values = []
        feature_vectors = []

        for service_name in services:
            metrics_data = await self.cache.get(f"metrics:latest:{service_name}")
            if not metrics_data:
                continue

            try:
                metrics = ServiceMetrics(**metrics_data)
                state.services[service_name] = metrics

                cpu_values.append(metrics.cpu_usage)
                mem_values.append(metrics.memory_usage)
                error_values.append(metrics.error_rate)
                latency_values.append(metrics.latency_p99)

                # Per-service feature vector
                svc_features = self._extract_service_features(metrics)
                feature_vectors.extend(svc_features)

            except Exception as e:
                logger.warning(f"Failed to process metrics for {service_name}: {e}")

        # Global aggregates
        if cpu_values:
            state.global_cpu_avg = float(np.mean(cpu_values))
            state.global_memory_avg = float(np.mean(mem_values))
            state.global_error_rate = float(np.mean(error_values))
            state.global_latency_p99 = float(np.percentile(latency_values, 99)) if latency_values else 0.0

        # Fetch latest business metrics
        business = await self.cache.get("business:latest")
        if business:
            state.business_mrr = float(business.get("mrr", 0.0))
            state.business_roes = float(business.get("roes", 0.0))
            state.business_ltv = float(business.get("ltv", 0.0))
            state.business_cac = float(business.get("cac", 0.0))

        state.total_services = len(services)
        state.unhealthy_services = sum(
            1 for s in state.services.values()
            if s.error_rate > 5.0 or s.cpu_usage > 90.0 or s.latency_p99 > 500.0
        )

        # Normalized global feature vector
        state.feature_vector = self._build_global_features(
            cpu_values, mem_values, error_values, latency_values
        )

        # Cache the state vector
        await self.cache.set(
            f"state:current",
            state.model_dump(),
            ttl=120,
        )

        logger.info(
            f"State vector built: {state.total_services} services, "
            f"{state.unhealthy_services} unhealthy"
        )
        return state

    def _extract_service_features(self, metrics: ServiceMetrics) -> List[float]:
        """Extract normalized feature vector for a single service."""
        return [
            metrics.cpu_usage / 100.0,
            metrics.memory_usage / 100.0,
            min(metrics.latency_p50 / 1000.0, 1.0),
            min(metrics.latency_p95 / 1000.0, 1.0),
            min(metrics.latency_p99 / 1000.0, 1.0),
            metrics.error_rate / 100.0,
            min(metrics.request_rate / 10000.0, 1.0),
            metrics.saturation / 100.0,
        ]

    def _build_global_features(
        self,
        cpu: List[float],
        mem: List[float],
        errors: List[float],
        latency: List[float],
    ) -> List[float]:
        """Build normalized global feature vector."""
        if not cpu:
            return [0.0] * 16

        features = []

        for values in [cpu, mem, errors, latency]:
            arr = np.array(values) if values else np.array([0.0])
            features.extend([
                float(np.mean(arr)) / 100.0,
                float(np.std(arr)) / 100.0,
                float(np.max(arr)) / 100.0,
                float(np.percentile(arr, 95)) / 100.0,
            ])

        return features

    async def _discover_services(self) -> List[str]:
        """Discover services with recent telemetry data."""
        # In production, this would query a service registry
        # For now, we check cached metrics
        services = []
        # Try to get from a maintained registry in cache
        registry = await self.cache.get("service:registry")
        if registry:
            return registry

        return services

    async def get_windowed_features(
        self, service_name: str, window_seconds: int = 300
    ) -> Dict:
        """Get aggregated features over a time window."""
        history = await self.cache.list_range(
            f"metrics:history:{service_name}", 0, window_seconds
        )

        if not history:
            return {}

        cpu_values = [m.get("cpu_usage", 0) for m in history]
        mem_values = [m.get("memory_usage", 0) for m in history]
        latency_values = [m.get("latency_p99", 0) for m in history]
        error_values = [m.get("error_rate", 0) for m in history]

        return {
            "cpu": {
                "mean": float(np.mean(cpu_values)),
                "std": float(np.std(cpu_values)),
                "max": float(np.max(cpu_values)),
                "trend": float(np.polyfit(range(len(cpu_values)), cpu_values, 1)[0])
                if len(cpu_values) > 1 else 0.0,
            },
            "memory": {
                "mean": float(np.mean(mem_values)),
                "std": float(np.std(mem_values)),
                "max": float(np.max(mem_values)),
            },
            "latency_p99": {
                "mean": float(np.mean(latency_values)),
                "p95": float(np.percentile(latency_values, 95)),
                "max": float(np.max(latency_values)),
            },
            "error_rate": {
                "mean": float(np.mean(error_values)),
                "max": float(np.max(error_values)),
            },
            "samples": len(history),
        }
