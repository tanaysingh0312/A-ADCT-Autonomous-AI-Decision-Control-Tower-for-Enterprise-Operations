"""
Telemetry Ingestion Engine
Processes incoming metrics, logs, and traces. Stores in Redis for feature engineering.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

from shared.schemas import (
    LogBatch, MetricsBatch, ServiceMetrics, TraceBatch, TraceSpan
)
from shared.redis_client import RedisCache

logger = logging.getLogger("aadct.telemetry.ingestion")


class TelemetryIngestion:
    """Handles ingestion of all telemetry data types."""

    def __init__(self, cache: RedisCache):
        self.cache = cache
        self._metrics_buffer: Dict[str, List[ServiceMetrics]] = defaultdict(list)
        self._trace_buffer: Dict[str, List[TraceSpan]] = defaultdict(list)
        self._service_registry: set = set()
        self._max_buffer_size = 1000

    async def ingest_metrics(self, batch: MetricsBatch) -> int:
        """Ingest a batch of service metrics."""
        count = 0
        for metric in batch.metrics:
            service_name = metric.service_name
            self._service_registry.add(service_name)

            # Buffer locally
            buffer = self._metrics_buffer[service_name]
            buffer.append(metric)
            if len(buffer) > self._max_buffer_size:
                buffer.pop(0)

            # Store latest in cache
            await self.cache.set(
                f"metrics:latest:{service_name}",
                metric.model_dump(),
                ttl=300
            )

            # Store in time-series list
            await self.cache.list_push(
                f"metrics:history:{service_name}",
                metric.model_dump(),
                max_len=self._max_buffer_size,
            )

            count += 1

        # Persist registry to cache for FeatureEngineer
        await self.cache.set("service:registry", list(self._service_registry), ttl=3600)

        logger.info(f"Ingested {count} metrics from {len(batch.metrics)} services")
        return count

    async def ingest_logs(self, batch: LogBatch) -> int:
        """Ingest a batch of log entries."""
        count = 0
        error_counts: Dict[str, int] = defaultdict(int)

        for log in batch.logs:
            self._service_registry.add(log.service_name)

            if log.level.upper() in ("ERROR", "FATAL", "CRITICAL"):
                error_counts[log.service_name] += 1

            # Store recent logs
            await self.cache.list_push(
                f"logs:recent:{log.service_name}",
                log.model_dump(),
                max_len=200,
            )
            count += 1

        # Update error counters
        for service, err_count in error_counts.items():
            await self.cache.increment(f"errors:count:{service}", err_count)

        logger.info(f"Ingested {count} logs, {sum(error_counts.values())} errors")
        return count

    async def ingest_traces(self, batch: TraceBatch) -> int:
        """Ingest trace spans and build dependency graph."""
        count = 0
        dependencies: Dict[str, set] = defaultdict(set)

        for span in batch.spans:
            self._service_registry.add(span.service_name)

            # Buffer trace data
            self._trace_buffer[span.service_name].append(span)
            if len(self._trace_buffer[span.service_name]) > self._max_buffer_size:
                self._trace_buffer[span.service_name].pop(0)

            # Extract dependencies from parent spans
            if span.parent_span_id:
                # Find parent service
                for svc, spans in self._trace_buffer.items():
                    for s in spans:
                        if s.span_id == span.parent_span_id:
                            dependencies[svc].add(span.service_name)
                            break

            count += 1

        # Store dependency graph
        dep_graph = {k: list(v) for k, v in dependencies.items()}
        if dep_graph:
            await self.cache.set("graph:dependencies", dep_graph, ttl=600)

        logger.info(f"Ingested {count} spans, {len(dep_graph)} dependency edges")
        return count

    async def get_monitored_services(self) -> List[str]:
        """Get list of all monitored services."""
        return sorted(list(self._service_registry))

    async def get_latest_metrics(self, service_name: str) -> Optional[Dict]:
        """Get latest metrics for a specific service."""
        return await self.cache.get(f"metrics:latest:{service_name}")

    async def get_metrics_history(
        self, service_name: str, count: int = 100
    ) -> List[Dict]:
        """Get historical metrics for a service."""
        return await self.cache.list_range(
            f"metrics:history:{service_name}", 0, count - 1
        )

    async def get_dependency_graph(self) -> Dict[str, List[str]]:
        """Get current service dependency graph."""
        graph = await self.cache.get("graph:dependencies")
        return graph or {}
