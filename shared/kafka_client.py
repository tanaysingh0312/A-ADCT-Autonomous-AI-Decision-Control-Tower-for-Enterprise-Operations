"""
A-ADCT Async Message Broker Client
Supports both Kafka and Redis Streams with a unified interface.
"""

from __future__ import annotations

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("aadct.messaging")


# ─── Topic Registry ────────────────────────────────────────────────────────

class Topics:
    TELEMETRY_RAW = "telemetry.raw"
    TELEMETRY_FEATURES = "telemetry.features"
    ANOMALY_DETECTED = "anomaly.detected"
    AGENT_OPS = "agent.ops"
    AGENT_RISK = "agent.risk"
    AGENT_COST = "agent.cost"
    AGENT_CRITIC = "agent.critic"
    DECISION_APPROVED = "decision.approved"
    DECISION_REJECTED = "decision.rejected"
    EXECUTION_RESULT = "execution.result"
    AUDIT_LOG = "audit.log"


# ─── Abstract Base ─────────────────────────────────────────────────────────

class MessageBroker(ABC):
    """Abstract message broker interface."""

    @abstractmethod
    async def connect(self) -> None:
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        ...

    @abstractmethod
    async def publish(self, topic: str, message: Dict[str, Any]) -> None:
        ...

    @abstractmethod
    async def subscribe(
        self, topics: List[str], callback: Callable, group: str = "default"
    ) -> None:
        ...

    @abstractmethod
    async def consume_one(self, topic: str, timeout_ms: int = 5000) -> Optional[Dict]:
        ...


# ─── Kafka Implementation ──────────────────────────────────────────────────

class KafkaBroker(MessageBroker):
    """Async Kafka producer/consumer using aiokafka."""

    def __init__(self, bootstrap_servers: str, group_id: str = "aadct-group"):
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self._producer = None
        self._consumers: Dict[str, Any] = {}

    async def connect(self) -> None:
        try:
            from aiokafka import AIOKafkaProducer

            self._producer = AIOKafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                compression_type="gzip",
                acks="all",
            )
            await self._producer.start()
            logger.info(f"Kafka producer connected to {self.bootstrap_servers}")
        except ImportError:
            logger.warning("aiokafka not installed, Kafka broker unavailable")
            raise
        except Exception as e:
            logger.error(f"Failed to connect Kafka producer: {e}")
            raise

    async def disconnect(self) -> None:
        if self._producer:
            await self._producer.stop()
        for consumer in self._consumers.values():
            await consumer.stop()
        logger.info("Kafka broker disconnected")

    async def publish(self, topic: str, message: Dict[str, Any]) -> None:
        if not self._producer:
            raise RuntimeError("Kafka producer not connected")
        await self._producer.send_and_wait(topic, message)
        logger.debug(f"Published to {topic}")

    async def subscribe(
        self, topics: List[str], callback: Callable, group: str = "default"
    ) -> None:
        from aiokafka import AIOKafkaConsumer

        consumer = AIOKafkaConsumer(
            *topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=f"{self.group_id}-{group}",
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            auto_offset_reset="latest",
        )
        await consumer.start()
        self._consumers[group] = consumer

        async def _consume_loop():
            try:
                async for msg in consumer:
                    await callback(msg.topic, msg.value)
            except asyncio.CancelledError:
                pass

        asyncio.create_task(_consume_loop())

    async def consume_one(self, topic: str, timeout_ms: int = 5000) -> Optional[Dict]:
        from aiokafka import AIOKafkaConsumer

        consumer = AIOKafkaConsumer(
            topic,
            bootstrap_servers=self.bootstrap_servers,
            group_id=f"{self.group_id}-oneshot",
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            auto_offset_reset="latest",
        )
        await consumer.start()
        try:
            data = await consumer.getmany(timeout_ms=timeout_ms)
            for tp, messages in data.items():
                if messages:
                    return messages[-1].value
            return None
        finally:
            await consumer.stop()


# ─── Redis Streams Implementation ──────────────────────────────────────────

class RedisBroker(MessageBroker):
    """Redis Streams-based message broker for lightweight deployments."""

    def __init__(self, redis_url: str = "redis://localhost:6379", max_len: int = 10000):
        self.redis_url = redis_url
        self.max_len = max_len
        self._redis = None

    async def connect(self) -> None:
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(
                self.redis_url, decode_responses=True
            )
            await self._redis.ping()
            logger.info(f"Redis broker connected to {self.redis_url}")
        except ImportError:
            logger.warning("redis package not installed, Redis broker unavailable")
            raise
        except Exception as e:
            logger.error(f"Failed to connect Redis: {e}")
            raise

    async def disconnect(self) -> None:
        if self._redis:
            await self._redis.close()
        logger.info("Redis broker disconnected")

    async def publish(self, topic: str, message: Dict[str, Any]) -> None:
        if not self._redis:
            raise RuntimeError("Redis not connected")
        serialized = {
            "data": json.dumps(message, default=str)
        }
        await self._redis.xadd(topic, serialized, maxlen=self.max_len)
        logger.debug(f"Published to Redis stream {topic}")

    async def subscribe(
        self, topics: List[str], callback: Callable, group: str = "default"
    ) -> None:
        if not self._redis:
            raise RuntimeError("Redis not connected")

        consumer_name = f"consumer-{id(callback)}"

        # Create consumer groups
        for topic in topics:
            try:
                await self._redis.xgroup_create(
                    topic, group, id="0", mkstream=True
                )
            except Exception:
                pass  # Group may already exist

        async def _consume_loop():
            streams = {t: ">" for t in topics}
            while True:
                try:
                    results = await self._redis.xreadgroup(
                        group, consumer_name, streams,
                        count=10, block=1000
                    )
                    for stream, messages in results:
                        for msg_id, fields in messages:
                            data = json.loads(fields.get("data", "{}"))
                            await callback(stream, data)
                            await self._redis.xack(stream, group, msg_id)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Redis consume error: {e}")
                    await asyncio.sleep(1)

        asyncio.create_task(_consume_loop())

    async def consume_one(self, topic: str, timeout_ms: int = 5000) -> Optional[Dict]:
        if not self._redis:
            raise RuntimeError("Redis not connected")
        results = await self._redis.xrevrange(topic, count=1)
        if results:
            msg_id, fields = results[0]
            return json.loads(fields.get("data", "{}"))
        return None


# ─── In-Memory Broker (for testing) ────────────────────────────────────────

class InMemoryBroker(MessageBroker):
    """In-memory message broker for testing and development."""

    def __init__(self):
        self._streams: Dict[str, List[Dict]] = {}
        self._subscribers: Dict[str, List[Callable]] = {}

    async def connect(self) -> None:
        logger.info("In-memory broker ready")

    async def disconnect(self) -> None:
        self._streams.clear()
        self._subscribers.clear()

    async def publish(self, topic: str, message: Dict[str, Any]) -> None:
        if topic not in self._streams:
            self._streams[topic] = []
        self._streams[topic].append(message)

        for cb in self._subscribers.get(topic, []):
            await cb(topic, message)

    async def subscribe(
        self, topics: List[str], callback: Callable, group: str = "default"
    ) -> None:
        for topic in topics:
            if topic not in self._subscribers:
                self._subscribers[topic] = []
            self._subscribers[topic].append(callback)

    async def consume_one(self, topic: str, timeout_ms: int = 5000) -> Optional[Dict]:
        messages = self._streams.get(topic, [])
        return messages[-1] if messages else None


# ─── Factory ────────────────────────────────────────────────────────────────

def create_broker(
    broker_type: str = "redis",
    kafka_servers: str = "localhost:9092",
    redis_url: str = "redis://localhost:6379",
    group_id: str = "aadct-group",
) -> MessageBroker:
    """Create a message broker instance based on configuration."""
    if broker_type == "kafka":
        return KafkaBroker(kafka_servers, group_id)
    elif broker_type == "redis":
        return RedisBroker(redis_url)
    elif broker_type == "memory":
        return InMemoryBroker()
    else:
        logger.warning(f"Unknown broker type '{broker_type}', falling back to in-memory")
        return InMemoryBroker()
