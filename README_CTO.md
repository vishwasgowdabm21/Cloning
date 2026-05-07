# 🎥 The Claw Bot Media Factory: CTO Directives & System Overview

## 1. Project Vision
Claw Bot is not just a video generator; it is an **Autonomous AI-Native Media Factory**. Our goal is to programmatically research, direct, edit, and render documentary-grade video content (at Netflix/Vox levels) with zero human intervention.

## 2. Technical Architecture (The Hybrid Cloud Split)
We operate on a "Brain-and-Body" architecture to optimize costs across our $1,000 Azure and ₹30k GCP credits:

*   **The Brain (GCP - Serverless):** 
    *   Runs on **Google Cloud Run** for 24/7 reliability. 
    *   Handles Telegram command listening, web scraping (Deep Reddit), and multi-agent synthesis.
    *   Orchestrates the heavy-lifting tasks.
*   **The Body (Azure - Heavy Metal):** 
    *   Runs on **Azure N-Series GPUs** and **F-Series CPU clusters**.
    *   Handles generative B-roll (Nvidia/Flux), vision-based QA, and the final **Remotion parallel rendering**.
    *   Resources are spun down immediately after rendering to preserve budget.

## 3. CTO Directives & Operational Rules
1.  **Code-Native Production:** Everything must be rendered in code using **Remotion/React**. No manual dragging of clips.
2.  **Autonomous Failover:** All production scripts must include self-diagnosis logic. If an API limit (e.g., Nvidia NIM) is hit, the agent must automatically rotate keys or switch to a fallback local model on Azure.
3.  **Financial Safety First:** The `azure_cost_guard.py` must be active at all times. If total Azure spending crosses **$900**, the system must initiate an emergency shutdown of all VM resources.
4.  **Zero-Zero Iteration:** The long-term goal is "Zero Prompts, Zero Edits." The system should listen to global news trends and produce videos before they are requested.

## 4. How to Run (Standard Operating Procedure)

### Phase 1: Deep Research
```bash
# Triggers the multi-agent swarm to scrape and synthesize a topic
python research-agents/run_deep_reddit.py --topic "Your Topic"
```

### Phase 2: Production Pipeline
```bash
# Converts research into a timed manifest and generates visual assets
python research-agents/video_studio/nim_editing_brain.py plan
python research-agents/video_studio/nim_visual_lab.py generate
```

### Phase 3: Cloud Render
```bash
# Deploys or triggers the Azure rendering cluster
bash deploy_gcp_brain.sh
```

## 5. System Expectations
*   **Speed:** A 10-minute documentary should move from "Research" to "MP4" in under 45 minutes.
*   **Aesthetics:** High-fidelity, minimalist, "scrapbook-cinematic" style.
*   **Narrative:** Multi-agent synthesis should provide deep-dive insights, not surface-level GPT summaries.

---
*Authorized by: CTO @ Claw Bot HQ*
