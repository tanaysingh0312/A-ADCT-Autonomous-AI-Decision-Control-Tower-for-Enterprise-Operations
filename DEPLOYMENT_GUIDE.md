# A-ADCT Cloud Deployment Guide
### How to Take Your Autonomous Control Tower Online for Demos, Investors, & Customers

This guide covers the three most common ways to deploy **A-ADCT (Autonomous AI Decision Control Tower)** online, from a fast 10-minute Cloud VPS to full Enterprise Kubernetes.

---

## ⚡ Option 1: 10-Minute Cloud VM / VPS (Recommended for Startup Launch & Demos)

This is the fastest, lowest-cost ($20–$40/mo), and most reliable way to host a live, interactive web application that investors and pilot customers can access from anywhere.

### Recommended Cloud Providers
- **DigitalOcean**: 1 Droplet (Ubuntu 24.04 LTS, 4 vCPUs, 8 GB RAM)
- **Hetzner Cloud**: CPX31 (4 vCPUs, 8 GB RAM, ~$15/mo)
- **AWS EC2**: `t3.xlarge` or `c6i.xlarge` (Ubuntu 22.04 / 24.04 LTS)
- **Google Cloud (GCP)**: `e2-standard-4` (4 vCPUs, 16 GB RAM)

---

### Step-by-Step Instructions

#### 1. SSH into your Cloud Server
```bash
ssh root@YOUR_SERVER_PUBLIC_IP
```

#### 2. Clone Your Repository
```bash
git clone https://github.com/tanaysingh0312/A-ADCT-Autonomous-AI-Decision-Control-Tower-for-Enterprise-Operations.git aadct
cd aadct
```

#### 3. Run the Automated Deployment Script
```bash
chmod +x deploy/deploy_cloud_vm.sh
./deploy/deploy_cloud_vm.sh
```
*(This automatically installs Docker, builds the multi-stage Frontend Nginx container, starts all 9 backend microservices, Redis, Prometheus, and Grafana in detached mode).*

#### 4. Access the Live Platform
Open your browser and navigate to:
```
http://YOUR_SERVER_PUBLIC_IP
```
Or:
```
http://YOUR_SERVER_PUBLIC_IP:8080
```

---

### Adding a Custom Domain & Free SSL (HTTPS)

To make it look like a real corporate product (e.g. `https://tower.yourdomain.com`):

#### 1. Point DNS
In your domain registrar (GoDaddy, Namecheap, Cloudflare, AWS Route 53):
- Add an **A Record**:
  - Host/Name: `tower` (or `@` for root domain)
  - Value: `YOUR_SERVER_PUBLIC_IP`
  - TTL: Auto / 300s

#### 2. Install Nginx & Certbot for SSL
```bash
sudo apt-get install -y nginx certbot python3-certbot-nginx
```

#### 3. Create Nginx Host Configuration
```bash
sudo nano /etc/nginx/sites-available/aadct
```
Paste this configuration (replace `tower.yourdomain.com` with your real domain):
```nginx
server {
    listen 80;
    server_name tower.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }
}
```

#### 4. Enable Site & Issue SSL Certificate
```bash
sudo ln -s /etc/nginx/sites-available/aadct /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# Obtain free Let's Encrypt SSL certificate
sudo certbot --nginx -d tower.yourdomain.com
```

Now your product is live with **green HTTPS padlock** at `https://tower.yourdomain.com`!

---

## ☁️ Option 2: Cloud PaaS (Railway / Render / Fly.io)

If you prefer a zero-server-management setup with automated Git deployments:

### Deploying via Railway.app
1. Create a free account on [Railway.app](https://railway.app).
2. Click **New Project** $\to$ **Deploy from GitHub repo**.
3. Select your `aadct` repository.
4. Railway will detect `docker-compose.yml` and spin up the architecture.
5. In Settings, enable **Generate Domain** or link your custom domain.

---

## 🏢 Option 3: Enterprise Production Kubernetes (EKS / GKE / AKS)

When selling to enterprise Fortune 500 customers who require on-premise or in-VPC deployment inside their own Kubernetes clusters:

#### 1. Build and Push Container Images to your Registry (ECR / GCR / Docker Hub)
```bash
export REGISTRY="your-docker-registry"

docker build --build-arg SERVICE_NAME=telemetry -t $REGISTRY/aadct-telemetry:latest .
docker build --build-arg SERVICE_NAME=anomaly -t $REGISTRY/aadct-anomaly:latest .
docker build --build-arg SERVICE_NAME=ops_agent -t $REGISTRY/aadct-ops-agent:latest .
docker build --build-arg SERVICE_NAME=risk_agent -t $REGISTRY/aadct-risk-agent:latest .
docker build --build-arg SERVICE_NAME=cost_agent -t $REGISTRY/aadct-cost-agent:latest .
docker build --build-arg SERVICE_NAME=critic_agent -t $REGISTRY/aadct-critic-agent:latest .
docker build --build-arg SERVICE_NAME=orchestrator -t $REGISTRY/aadct-orchestrator:latest .
docker build --build-arg SERVICE_NAME=execution -t $REGISTRY/aadct-execution:latest .
docker build --build-arg SERVICE_NAME=audit -t $REGISTRY/aadct-audit:latest .
docker build -t $REGISTRY/aadct-frontend:latest ./Frontend

docker push $REGISTRY/aadct-frontend:latest
# (repeat for all services)
```

#### 2. Apply Manifests
```bash
kubectl apply -f deploy/namespace.yaml
kubectl apply -f deploy/configmap.yaml
kubectl apply -f deploy/services/all-services.yaml
```

#### 3. Verify Pods
```bash
kubectl get pods -n aadct
```
All microservices will spin up with Horizontal Pod Autoscaling (HPA), liveness probes, and readiness probes enabled.

---

## 🔒 Security Best Practices for Public Hosting

1. **Firewall (UFW)**: Only allow SSH (port 22), HTTP (port 80), and HTTPS (port 443):
   ```bash
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow 22/tcp
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw enable
   ```
2. **Dry Run Mode**: In `docker-compose.yml`, keep `DRY_RUN_MODE: "true"` during public demos so simulated actions do not interact with live clusters unless explicitly configured.
3. **Grafana Password**: Change `GF_SECURITY_ADMIN_PASSWORD` in `docker-compose.yml` to a secure passkey before hosting publicly.
