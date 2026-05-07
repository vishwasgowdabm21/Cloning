---
description: Set up the gaming PC (RTX 3060, 16GB RAM, Windows) as a 24/7 AI + video server
---

# 🎮→🤖 Gaming PC Setup Workflow

**Machine:** Gaming PC with RTX 3060 (12GB VRAM), 16GB RAM, Windows  
**Goal:** Turn it into a 24/7 AI inference + video rendering server  
**Security:** All services run in Docker (isolated from personal files)  
**Networking:** Tailscale VPN connects Gaming PC ↔ VPS ↔ Mac  

---

## Phase 0: Clean Up Personal Data (5 minutes)

Do this ON the gaming PC:

1. **Chrome:** Sign out of all Google accounts → Settings → "Clear browsing data" → All time → Check everything → Clear. Or uninstall Chrome entirely.
2. **Downloads folder:** Delete everything in `C:\Users\YourName\Downloads\`
3. **Documents folder:** Delete personal files from `C:\Users\YourName\Documents\`
4. **Saved passwords:** Windows Settings → Accounts → Sign-in options → Remove saved passwords
5. **OneDrive:** Sign out if signed in
6. **Any banking/personal apps:** Uninstall them

---

## Phase 1: Install Prerequisites on Gaming PC (20 minutes)

### 1.1 Update NVIDIA Drivers
- Go to https://www.nvidia.com/drivers
- Download latest Game Ready or Studio driver for RTX 3060
- Install and restart

### 1.2 Verify GPU Works
Open Command Prompt (cmd) and run:
```cmd
nvidia-smi
```
You should see your RTX 3060 with 12GB VRAM listed.

### 1.3 Install Docker Desktop
- Download from https://www.docker.com/products/docker-desktop/
- During install, enable **WSL 2** backend (it will prompt you)
- After install, restart the PC
- Open Docker Desktop → Settings → Resources → WSL Integration → Enable
- **IMPORTANT:** Settings → Docker Engine → Check "Use GPU" is available

### 1.4 Install NVIDIA Container Toolkit
Open PowerShell as Administrator:
```powershell
# This enables Docker containers to use your GPU
wsl --install  # If WSL2 not already installed
wsl --update
```

Then inside WSL (open Ubuntu from Start menu):
```bash
# Add NVIDIA container toolkit repo
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
```

Restart Docker Desktop after this.

### 1.5 Verify GPU Works in Docker
```bash
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```
You should see your RTX 3060 info. If this works, you're golden.

---

## Phase 2: Install Tailscale VPN (10 minutes)

Tailscale creates a private encrypted network between your machines.

### 2.1 On the Gaming PC (Windows)
- Download from https://tailscale.com/download/windows
- Install and sign in (use Google/GitHub account)
- Note the Tailscale IP it assigns (e.g., `100.x.y.z`)

### 2.2 On your Mac
```bash
# Install via Homebrew
brew install --cask tailscale
```
- Open Tailscale, sign in with SAME account
- Note the Tailscale IP

### 2.3 On your VPS
```bash
ssh root@160.250.205.122
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```
- Follow the auth URL it prints
- Sign in with SAME account
- Note the Tailscale IP

### 2.4 Verify All Machines Can Talk
From your Mac:
```bash
# Ping the gaming PC via Tailscale
ping 100.x.y.z  # Gaming PC's Tailscale IP

# Ping the VPS via Tailscale  
ping 100.a.b.c  # VPS's Tailscale IP
```

All 3 machines can now talk privately. Nobody else on the internet can reach them via these IPs.

---

## Phase 3: Install Ollama (AI Brain) — 10 minutes

### 3.1 Run Ollama in Docker with GPU
```bash
docker run -d \
  --name ollama \
  --gpus all \
  -p 11434:11434 \
  -v ollama_data:/root/.ollama \
  -e OLLAMA_HOST=0.0.0.0 \
  --restart unless-stopped \
  ollama/ollama
```

This runs Ollama 24/7, auto-restarts if the PC reboots, and exposes the API on port 11434.

### 3.2 Pull Qwen 3 Models
```bash
# Main model: Qwen 3 14B (fits in 12GB VRAM, smart)
docker exec ollama ollama pull qwen3:14b

# Backup lightweight model (for when GPU is busy with video)
docker exec ollama ollama pull qwen3:8b
```

### 3.3 Test It Works
```bash
# Quick test
docker exec ollama ollama run qwen3:14b "What is the meaning of life? Be brief."
```

### 3.4 Test from VPS via Tailscale
From your VPS:
```bash
curl http://GAMING_PC_TAILSCALE_IP:11434/api/generate \
  -d '{"model": "qwen3:14b", "prompt": "Hello from the VPS!", "stream": false}'
```

If this returns a response, your VPS can now use your gaming PC's GPU for AI! 🎉

---

## Phase 4: Install Video Rendering Stack (15 minutes)

### 4.1 Create a Work Directory
On the gaming PC, create a folder for all project files:
```cmd
mkdir C:\ai-factory
mkdir C:\ai-factory\episodes
mkdir C:\ai-factory\renders
mkdir C:\ai-factory\frames
```

### 4.2 FFmpeg with NVIDIA NVENC (GPU video encoding)
```bash
docker run -d \
  --name ffmpeg-worker \
  --gpus all \
  -v /mnt/c/ai-factory:/workspace \
  --restart unless-stopped \
  jrottenberg/ffmpeg:latest \
  -version
```

Or install FFmpeg natively on Windows:
- Download from https://ffmpeg.org/download.html (get the "full" build with NVENC)
- Add to PATH

Test GPU encoding:
```bash
ffmpeg -i input.mkv -c:v h264_nvenc -preset fast -cq 23 output.mp4
```

### 4.3 Remotion (Programmatic Video)
In WSL or on Windows with Node.js:
```bash
# Install Node.js 20+ if not already installed
# Then create a Remotion project
npx -y create-video@latest bojack-renderer
cd bojack-renderer
npm install
```

---

## Phase 5: Connect OpenClaw to Your Gaming PC (10 minutes)

### 5.1 Update OpenClaw Config on VPS
SSH into VPS and modify the config to use your local Ollama:

```bash
ssh root@160.250.205.122

# Edit OpenClaw config
nano /root/.openclaw/openclaw.json
```

In the agents section, you can add your local Ollama as a model provider:
```json
{
  "agents": {
    "defaults": {
      "model": {
        "primary": "ollama/qwen3:14b"
      }
    }
  }
}
```

The exact config format depends on OpenClaw's ollama integration support.

### 5.2 Restart OpenClaw Gateway
```bash
systemctl --user restart openclaw-gateway
```

---

## Phase 6: Auto-Start on Boot (5 minutes)

### 6.1 Docker Desktop Auto-Start
- Docker Desktop → Settings → General → "Start Docker Desktop when you log in" ✅

### 6.2 Windows Auto-Login (for headless operation)
If you want the PC to start without needing to type a password:
```cmd
netplwiz
```
- Uncheck "Users must enter a user name and password to use this computer"
- Set your account

### 6.3 Tailscale Auto-Start
Tailscale starts automatically by default on Windows. Verify in:
- Settings → Apps → Startup → Tailscale ✅

### 6.4 Disable Sleep/Hibernation
```cmd
powercfg -change -standby-timeout-ac 0
powercfg -change -hibernate-timeout-ac 0
powercfg -change -monitor-timeout-ac 10
```

---

## Phase 7: Security Hardening (5 minutes)

### 7.1 Windows Firewall
- Only allow Tailscale traffic for Ollama/API ports
- Block Ollama port (11434) from public network:
```cmd
netsh advfirewall firewall add rule name="Block Ollama Public" dir=in action=block protocol=tcp localport=11434 profile=public
netsh advfirewall firewall add rule name="Allow Ollama Tailscale" dir=in action=allow protocol=tcp localport=11434 remoteip=100.0.0.0/8
```

### 7.2 Tailscale ACLs
In Tailscale admin console (https://login.tailscale.com/admin/acls):
- Only your 3 devices can talk to each other
- No one else can reach your gaming PC

### 7.3 Docker Isolation
Docker containers cannot access `C:\Users\` by default. Only the `C:\ai-factory\` folder is shared. Your personal files are safe.

---

## Summary: What Runs Where

| Machine | Role | Runs |
|---------|------|------|
| **Gaming PC** | GPU workhorse | Ollama (Qwen 3 14B), FFmpeg NVENC, Remotion, episode storage |
| **VPS** (160.250.205.122) | Orchestrator | OpenClaw Gateway, Cutie, all agents, Picasso, Telegram bot |
| **Mac** (M3 Pro) | Your desk | Development, review videos, SSH into other machines |

## How They Talk

```
Mac ──Tailscale──→ Gaming PC (GPU tasks)
Mac ──Tailscale──→ VPS (OpenClaw commands)
VPS ──Tailscale──→ Gaming PC (send render jobs, query Ollama)
```

## Quick Reference IPs (fill in after Tailscale setup)

| Machine | Tailscale IP | Services |
|---------|-------------|----------|
| Gaming PC | 100.___.___.___  | Ollama :11434, Remotion :3000 |
| VPS | 100.___.___.___  | OpenClaw Gateway |
| Mac | 100.___.___.___  | Development |
