#!/usr/bin/env bash
# ==============================================================================
# A-ADCT Cloud VM One-Click Setup Script (Ubuntu/Debian)
# Deploys A-ADCT full stack with Docker Compose and Nginx
# ==============================================================================

set -e

echo "=================================================================="
echo "  Deploying Autonomous AI Decision Control Tower (A-ADCT) Online"
echo "=================================================================="

# 1. Update system packages
sudo apt-get update -y
sudo apt-get upgrade -y

# 2. Install Docker and Docker Compose plugin if not present
if ! command -v docker &> /dev/null; then
    echo "[*] Installing Docker engine..."
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    sudo usermod -aG docker $USER
    rm get-docker.sh
fi

if ! docker compose version &> /dev/null; then
    echo "[*] Installing Docker Compose plugin..."
    sudo apt-get install -y docker-compose-plugin
fi

# 3. Verify Docker is running
sudo systemctl enable docker
sudo systemctl start docker

# 4. Build and run containers
echo "[*] Building and starting all 12 A-ADCT containers..."
sudo docker compose up -d --build

echo ""
echo "=================================================================="
echo "  A-ADCT Stack is now online!"
echo "  - Control Tower UI: http://$(curl -s ifconfig.me):8080"
echo "  - Or standard HTTP: http://$(curl -s ifconfig.me)"
echo "  - Telemetry API:    http://$(curl -s ifconfig.me):8001/docs"
echo "  - Orchestrator:     http://$(curl -s ifconfig.me):8007/docs"
echo "  - Grafana Monitor:  http://$(curl -s ifconfig.me):3000"
echo "=================================================================="
