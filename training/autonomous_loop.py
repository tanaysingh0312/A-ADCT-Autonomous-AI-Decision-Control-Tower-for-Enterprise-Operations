import asyncio
import json
import httpx
import redis.asyncio as aioredis
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("autonomous-loop")

ORCHESTRATOR_URL = "http://localhost:8007/v1/orchestrate/decide"
TELEMETRY_URL = "http://localhost:8001/v1/telemetry/state"
REDIS_URL = "redis://localhost:6379"

async def run_autonomous_loop():
    logger.info("Starting Autonomous BRIDGE Loop...")
    r = aioredis.from_url(REDIS_URL, decode_responses=True)
    
    # Subscribe to anomalies via Redis Streams (matching shared/kafka_client.py logic)
    topic = "anomaly.detected"
    group = "autonomous-bridge"
    consumer_name = "bridge-1"
    
    try:
        await r.xgroup_create(topic, group, id="0", mkstream=True)
    except Exception:
        pass # Group exists

    async with httpx.AsyncClient(timeout=30.0) as client:
        while True:
            try:
                # Read from the anomaly stream
                results = await r.xreadgroup(group, consumer_name, {topic: ">"}, count=1, block=5000)
                
                for stream, messages in results:
                    for msg_id, fields in messages:
                        anomaly_data = json.loads(fields.get("data", "{}"))
                        logger.info(f"ANOMALY DETECTED: {anomaly_data}")
                        
                        # Trigger Orchestrator
                        logger.info("Triggering Meta-Orchestrator...")
                        
                        # 1. Get current state
                        state_resp = await client.get(TELEMETRY_URL)
                        if state_resp.status_code != 200:
                            logger.error("Failed to fetch state vector")
                            continue
                        
                        state_vector = state_resp.json()
                        
                        # 2. Decide
                        payload = {
                            "state_vector": state_vector,
                            "anomaly_state": anomaly_data,
                            "agent_outputs": [] # Orchestrator will call sub-agents itself
                        }
                        
                        decide_resp = await client.post(ORCHESTRATOR_URL, json=payload)
                        if decide_resp.status_code == 200:
                            decision = decide_resp.json()
                            logger.info(f"ORCHESTRATOR DECISION: {decision['action']} on {decision['target_service']}")
                            logger.info(f"REASONING: {decision['reasoning']}")
                        else:
                            logger.error(f"Orchestrator failed: {decide_resp.status_code} {decide_resp.text}")
                        
                        # Acknowledge message
                        await r.xack(topic, group, msg_id)
                        
            except Exception as e:
                logger.error(f"Loop error: {e}")
                await asyncio.sleep(2)

if __name__ == "__main__":
    asyncio.run(run_autonomous_loop())
