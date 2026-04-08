# Autonomous AI Decision Control Tower (A-ADCT)

> **Production-Grade Autonomous Infrastructure Control System**
> Transforms real-time infrastructure telemetry into safe, optimized, and compliant autonomous actions.

## 🧠 Architecture

```
Telemetry → Anomaly Detection → Multi-Agent Reasoning → Meta-Orchestrator (CMDP+PPO) → Deterministic Guard → Execution → Feedback Loop
```

### Services

| Service | Port | Purpose |
|---------|------|---------|
| `telemetry-service` | 8001 | OTLP-compatible telemetry ingestion, state vector S_t construction |
| `anomaly-service` | 8002 | Isolation Forest + EWMA streaming anomaly detection |
| `ops-agent-service` | 8003 | Graph Attention Network (GAT) for root cause analysis |
| `risk-agent-service` | 8004 | Bayesian Belief Network for failure prediction P(f\|s,a) |
| `cost-agent-service` | 8005 | FinOps engine (MCP, ROES, budget tracking) |
| `critic-agent-service` | 8006 | RAG + LLM compliance validator (GDPR, SOC2) |
| `orchestrator-service` | 8007 | CMDP + Lagrangian PPO meta-orchestrator |
| `execution-service` | 8008 | Deterministic guard + Kubernetes executor |
| `audit-service` | 8009 | Immutable decision audit trail with integrity hashing |

## 🚀 Quick Start
<img width="1895" height="909" alt="image" src="https://github.com/user-attachments/assets/453c03ff-84cd-415f-ba69-be1d55988c0b" />
<img width="1896" height="912" alt="image" src="https://github.com/user-attachments/assets/14ed236a-ae94-4a0d-b748-1800ca204002" />
<img width="1898" height="915" alt="image" src="https://github.com/user-attachments/assets/f231548c-4fb3-4eb1-b8b1-861a4cb84e80" />
<img width="1898" height="916" alt="image" src="https://github.com/user-attachments/assets/e70f7589-0dba-49eb-b0b5-1a6b38716c6e" />

### Prerequisites
- Python 3.10+
- Docker & Docker Compose (for full deployment)

### Run End-to-End Demo (No External Dependencies)

```bash
cd aadct
pip install -e ".[dev]"
python tests/test_e2e_pipeline.py
```

### Run Unit Tests

```bash
cd aadct
python -m pytest tests/test_unit.py -v
```

### Docker Compose (Full Stack)

```bash
cd aadct
docker-compose up -d
```

This starts all 9 services + Redis + Prometheus + Grafana.

### Kubernetes Deployment

```bash
kubectl apply -f deploy/namespace.yaml
kubectl apply -f deploy/configmap.yaml
kubectl apply -f deploy/services/all-services.yaml
```

<img width="1883" height="902" alt="image" src="https://github.com/user-attachments/assets/bab26149-8614-4600-bfda-b0af0c23440e" />
<img width="1917" height="891" alt="image" src="https://github.com/user-attachments/assets/cab7ffa1-641f-42a9-8549-5e8ab36bf119" />


## 🏋️ Training

### Generate Training Data
```bash
python training/simulate_traces.py
```

### Train PPO Policy
```bash
python training/train_ppo.py
```

## 🔒 Safety Guarantees

1. **No LLM Execution**: The Critic Agent's LLM is read-only advisory. It NEVER triggers actions.
2. **Deterministic Guard**: All actions pass through hard constraint checks (budget, compliance, risk, rate limits).
3. **Full Audit Trail**: Every decision is recorded with cryptographic chain hashing.
4. **Graceful Degradation**: Each component has heuristic fallbacks when ML models are unavailable.

## ⚙️ Configuration

All services are configured via environment variables. See `shared/config.py` for the full list.

Key variables:
- `AADCT_BROKER_TYPE`: `redis` or `kafka`
- `LLM_PROVIDER`: `ollama`, `openai`, or `none`
- `DRY_RUN_MODE`: `true` for safe testing without K8s execution
- `K8S_IN_CLUSTER`: `true` when deployed inside K8s

## 📊 Monitoring

- **Prometheus**: http://localhost:9090
- **Grafana**: http://localhost:3000 (admin / aadct-admin)
- **Audit API**: http://localhost:8009/v1/audit/stats

## 👤 Author

**Tanay Singh**  
B.Tech Computer Science (AI/ML Specialization)  
Sir Padampat Singhania University, Udaipur

[![GitHub](https://img.shields.io/badge/GitHub-tanaysingh0312-181717?style=flat&logo=github)](https://github.com/tanaysingh0312)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-stanay657-0A66C2?style=flat&logo=linkedin)](https://linkedin.com/in/stanay657)
