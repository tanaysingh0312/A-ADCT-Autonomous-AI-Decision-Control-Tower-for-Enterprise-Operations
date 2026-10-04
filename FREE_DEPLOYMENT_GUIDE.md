# 100% Free Deployment Guide for A-ADCT
### How to Host the Autonomous AI Decision Control Tower Online with Zero Cost ($0)

This guide provides 4 proven methods to deploy **A-ADCT** online for **$0**, ranging from an instant public demo link in 30 seconds to permanent 24/7 cloud servers.

---

## 🚀 Method 1: Instant Public HTTPS URL in 30 Seconds (Zero Sign-up, $0)

If you already have A-ADCT running on your laptop with `start_all.bat` and need an immediate public link to share with an investor, client, professor, or friend:

### Option A: Using Built-in Windows SSH (No installs needed)
Open a new terminal or Command Prompt and run:
```cmd
ssh -p 443 -R0:localhost:8080 qr@a.pinggy.io
```
* **Output**: It immediately gives you a public HTTPS URL (e.g. `https://xxxx.a.pinggy.link`).
* **Cost**: $0.
* **Requirements**: Zero installs (Windows 10/11 has OpenSSH pre-installed).

### Option B: Using Localtunnel (via Node.js)
```cmd
npx localtunnel --port 8080
```
* **Output**: Gives you a public link like `https://funny-tiger-42.loca.lt`.
* **Password**: When opening the link for the first time, click "Click to Continue" or enter your public IP (provided in terminal).

---

## 🌟 Method 2: Permanent 24/7 Free Cloud Hosting on Hugging Face Spaces ($0 Forever, 16 GB RAM)

Hugging Face Spaces offers a **100% Free Forever Tier** with **2 vCPUs and 16 GB of RAM**, which is large enough to run PyTorch, GAT, and all A-ADCT services without paying anything and without entering a credit card.

### Steps to Deploy on Hugging Face Spaces:

1. Create a free account at [huggingface.co](https://huggingface.co).
2. Click **New Space** $\to$ name it `aadct-control-tower`.
3. Space SDK: Select **Docker** (Blank).
4. Space Hardware: Select **Free (2 vCPU · 16 GB RAM)**.
5. In your local repository, push the code to your Hugging Face Space repository:
   ```bash
   git remote add space https://huggingface.co/spaces/YOUR_USERNAME/aadct-control-tower
   git push space main
   ```
6. Hugging Face automatically builds the container and serves your application at:
   ```
   https://YOUR_USERNAME-aadct-control-tower.hf.space
   ```

---

## 🏛️ Method 3: Oracle Cloud "Always Free" Tier (Real Cloud VM, 4 vCPU / 24 GB RAM, $0 Forever)

Oracle Cloud Infrastructure (OCI) has the most generous free cloud tier in the industry:
* **Specs**: 4 ARM Ampere vCPUs, 24 GB RAM, 200 GB SSD storage.
* **Cost**: $0.00 / month forever.
* **Can run**: All 12 Docker containers (Frontend + 9 microservices + Redis + Prometheus + Grafana) 24/7.

### Steps to Deploy on Oracle Cloud:

1. Sign up for an **Oracle Cloud Always Free** account at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/).
2. Create an **Ampere A1 Compute Instance**:
   * OS: Ubuntu 24.04 LTS
   * Shape: VM.Standard.A1.Flex (4 OCPUs, 24 GB RAM)
3. SSH into your instance:
   ```bash
   ssh -i your_key.pem ubuntu@YOUR_OCI_PUBLIC_IP
   ```
4. Clone and launch with the included script:
   ```bash
   git clone https://github.com/tanaysingh0312/A-ADCT-Autonomous-AI-Decision-Control-Tower-for-Enterprise-Operations.git aadct
   cd aadct
   chmod +x deploy/deploy_cloud_vm.sh
   ./deploy/deploy_cloud_vm.sh
   ```
5. In the OCI Console $\to$ **Virtual Cloud Network (VCN)** $\to$ **Security Lists**, add an Ingress Rule allowing ports `80` and `8080`.
6. Access your permanent free control tower at `http://YOUR_OCI_PUBLIC_IP:8080`.

---

## 🌐 Method 4: Free Jamstack (Vercel Frontend + Render Backend)

You can separate the frontend and backend to take advantage of free serverless hosting:

### Step 1: Deploy Frontend to Vercel (100% Free)
1. Go to [vercel.com](https://vercel.com) and connect your GitHub account.
2. Click **Add New Project** and select your repository.
3. Root Directory: Choose `Frontend`.
4. Framework Preset: **Vite**.
5. Click **Deploy**.
   * *Vercel hosts the React UI globally with automated HTTPS for $0.*

### Step 2: Deploy Backend to Render.com (100% Free)
1. Go to [render.com](https://render.com) and create a **Free Web Service**.
2. Connect your repository.
3. Runtime: **Python** or **Docker**.
4. Render gives you 512 MB RAM on the free tier.

---

## 💡 Recommendation: Which One Should You Pick?

| Your Goal | Recommended Method | Time Required |
| :--- | :--- | :---: |
| **I need a link right now for an investor / demo** | **Method 1 (Localtunnel or Pinggy SSH)** | **30 seconds** |
| **I want a permanent 24/7 web link with no server setup** | **Method 2 (Hugging Face Spaces)** | **5 minutes** |
| **I want a full enterprise cloud server running 24/7 for $0** | **Method 3 (Oracle Cloud Always Free)** | **15 minutes** |
