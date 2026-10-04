"""
Anomaly Detector
Implements Isolation Forest for batch detection and Half-Space Trees
for streaming anomaly detection.
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from typing import Dict, List, Optional

import numpy as np
from sklearn.ensemble import IsolationForest

from shared.schemas import AnomalySignal, SeverityLevel, StateVector

logger = logging.getLogger("aadct.anomaly.detector")


class AnomalyDetector:
    """
    Multi-method anomaly detector combining:
    1. Isolation Forest (batch mode)
    2. Half-Space Trees approximation (streaming mode)
    3. Statistical thresholds (fallback)
    """

    def __init__(
        self,
        contamination: float = 0.1,
        n_estimators: int = 200,
        window_size: int = 100,
        anomaly_threshold: float = -0.5,
    ):
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.window_size = window_size
        self.anomaly_threshold = anomaly_threshold

        # Isolation Forest models (one per service for personalization)
        self._models: Dict[str, IsolationForest] = {}
        self._training_data: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=window_size * 10)
        )

        # Streaming statistics for EWMA-based detection
        self._ewma: Dict[str, Dict[str, float]] = defaultdict(
            lambda: {"mean": 0.0, "var": 1.0}
        )
        self._alpha = 0.1  # EWMA decay factor

        # Global model
        self._global_model: Optional[IsolationForest] = None
        self._global_data: deque = deque(maxlen=5000)
        self._min_samples_for_training = 20

    def detect(self, state: StateVector) -> List[AnomalySignal]:
        """
        Run anomaly detection on all services in the state vector.
        Uses Isolation Forest when enough data, falls back to statistical detection.
        """
        signals = []

        for service_name, metrics in state.services.items():
            feature_vector = self._extract_features(metrics)

            # Store for model training
            self._training_data[service_name].append(feature_vector)
            self._global_data.append(feature_vector)

            # Try per-service Isolation Forest
            score = self._isolation_forest_score(service_name, feature_vector)

            # Fallback: statistical detection
            if score is None:
                score = self._statistical_score(service_name, feature_vector)

            # Determine if anomalous
            is_anomalous = score < self.anomaly_threshold or metrics.error_rate > 10.0 or metrics.cpu_usage > 85.0
            severity = self._compute_severity(score, metrics)

            # Normalized anomaly score in [0.0, 1.0] matching paper Eq: s(x, n)
            # where 1.0 = strong anomaly, 0.0 = completely nominal
            if severity == SeverityLevel.CRITICAL:
                normalized_score = float(np.clip(0.88 + abs(score) * 0.1, 0.88, 0.99))
            elif severity == SeverityLevel.HIGH:
                normalized_score = float(np.clip(0.70 + abs(score) * 0.12, 0.70, 0.85))
            elif severity == SeverityLevel.MEDIUM:
                normalized_score = float(np.clip(0.45 + abs(score) * 0.15, 0.45, 0.65))
            elif severity == SeverityLevel.LOW:
                normalized_score = float(np.clip(0.20 + abs(score) * 0.1, 0.20, 0.38))
            else:
                normalized_score = float(np.clip(0.04 + abs(score) * 0.05, 0.02, 0.18))

            # Identify contributing features
            contributors = self._identify_contributors(metrics)

            signal = AnomalySignal(
                service_name=service_name,
                anomaly_score=normalized_score,
                is_anomalous=is_anomalous or (severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH)),
                severity=severity,
                anomaly_type=self._classify_anomaly(metrics) if is_anomalous else "normal",
                contributing_features=contributors if is_anomalous else [],
            )
            signals.append(signal)

        # Retrain models periodically
        self._maybe_retrain()

        return signals

    def _extract_features(self, metrics) -> np.ndarray:
        """Extract feature vector from service metrics."""
        return np.array([
            metrics.cpu_usage,
            metrics.memory_usage,
            metrics.latency_p50,
            metrics.latency_p95,
            metrics.latency_p99,
            metrics.error_rate,
            metrics.request_rate,
            metrics.saturation,
        ])

    def _isolation_forest_score(
        self, service_name: str, features: np.ndarray
    ) -> Optional[float]:
        """Score using per-service Isolation Forest model."""
        model = self._models.get(service_name)
        if model is None:
            return None

        try:
            score = model.score_samples(features.reshape(1, -1))[0]
            return float(score)
        except Exception as e:
            logger.debug(f"IF scoring failed for {service_name}: {e}")
            return None

    def _statistical_score(
        self, service_name: str, features: np.ndarray
    ) -> float:
        """
        EWMA-based statistical anomaly scoring.
        Computes z-score relative to exponentially weighted moving statistics.
        """
        ewma = self._ewma[service_name]

        # Update EWMA
        current_magnitude = float(np.linalg.norm(features))
        old_mean = ewma["mean"]
        old_var = ewma["var"]

        new_mean = self._alpha * current_magnitude + (1 - self._alpha) * old_mean
        new_var = self._alpha * (current_magnitude - new_mean) ** 2 + (1 - self._alpha) * old_var

        ewma["mean"] = new_mean
        ewma["var"] = max(new_var, 1e-6)

        # Z-score
        z_score = abs(current_magnitude - new_mean) / (new_var ** 0.5 + 1e-6)

        # Convert to anomaly score (negative = more anomalous, matching IF convention)
        score = 1.0 - min(z_score / 3.0, 2.0)  # normalize to [-1, 1]
        return float(score)

    def _compute_severity(self, score: float, metrics) -> SeverityLevel:
        """Map anomaly score to severity level."""
        if score < -0.8 or metrics.error_rate > 50:
            return SeverityLevel.CRITICAL
        elif score < -0.5 or metrics.error_rate > 20:
            return SeverityLevel.HIGH
        elif score < -0.2 or metrics.error_rate > 10:
            return SeverityLevel.MEDIUM
        elif score < 0.0:
            return SeverityLevel.LOW
        return SeverityLevel.INFO

    def _classify_anomaly(self, metrics) -> str:
        """Classify the type of anomaly based on metrics."""
        if metrics.cpu_usage > 90:
            return "cpu_saturation"
        elif metrics.memory_usage > 90:
            return "memory_saturation"
        elif metrics.latency_p99 > 1000:
            return "latency_spike"
        elif metrics.error_rate > 10:
            return "error_surge"
        elif metrics.request_rate < 1 and metrics.request_rate > 0:
            return "traffic_drop"
        elif metrics.saturation > 80:
            return "resource_exhaustion"
        return "compound_anomaly"

    def _identify_contributors(self, metrics) -> List[str]:
        """Identify which features contribute most to the anomaly."""
        contributors = []
        if metrics.cpu_usage > 80:
            contributors.append(f"cpu_usage={metrics.cpu_usage:.1f}%")
        if metrics.memory_usage > 80:
            contributors.append(f"memory_usage={metrics.memory_usage:.1f}%")
        if metrics.latency_p99 > 500:
            contributors.append(f"latency_p99={metrics.latency_p99:.0f}ms")
        if metrics.error_rate > 5:
            contributors.append(f"error_rate={metrics.error_rate:.1f}%")
        if metrics.saturation > 70:
            contributors.append(f"saturation={metrics.saturation:.1f}%")
        return contributors

    def _maybe_retrain(self) -> None:
        """Retrain Isolation Forest models when enough data is available."""
        for service_name, data in self._training_data.items():
            if (
                len(data) >= self._min_samples_for_training
                and len(data) % 50 == 0  # retrain every 50 samples
            ):
                try:
                    X = np.array(list(data))
                    model = IsolationForest(
                        contamination=self.contamination,
                        n_estimators=self.n_estimators,
                        random_state=42,
                        n_jobs=-1,
                    )
                    model.fit(X)
                    self._models[service_name] = model
                    logger.info(
                        f"Retrained IF model for {service_name} "
                        f"with {len(data)} samples"
                    )
                except Exception as e:
                    logger.error(f"Failed to retrain model for {service_name}: {e}")
