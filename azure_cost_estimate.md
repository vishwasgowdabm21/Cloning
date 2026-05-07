# Azure Cost Estimation & Runway (Based on Epstein Video)

## Video Profile (The "Epstein" Benchmark)
- **Duration:** ~10-15 minutes
- **Research Phase:** Scrapes 5+ subreddits, processes ~500 posts/comments
- **Script/Narration:** ~2,000 - 3,000 words
- **Visuals:** 30-50 generated B-roll images + cutouts
- **Render:** 1080p 60fps Remotion video

---

## 1. Per-Video Cost Breakdown (Azure + AI APIs)

### A. Compute (Azure Virtual Machines)
*We assume an aggressive spin-up/spin-down workflow, meaning the VM is ONLY running when actively working.*
- **Research & Scripting (General Compute VM - e.g., D4s v5, 4 vCPU, 16GB RAM):**
  - Rate: ~$0.19 / hour
  - Time per video: 0.5 hours
  - **Cost:** ~$0.10
- **Rendering (Compute Optimized VM - e.g., F16s v2, 16 vCPU, 32GB RAM):**
  - Rate: ~$0.68 / hour
  - Time per video: 0.5 hours (Remotion loves parallel CPUs)
  - **Cost:** ~$0.34
- **Visual Lab / GPU Tasks (N-Series, e.g., NC4as T4 v3):**
  - *Note: You currently use NIM APIs, but if you ran local generation:*
  - Rate: ~$0.70 / hour
  - Time per video: 0.25 hours
  - **Cost (if local):** ~$0.18

### B. AI APIs (NIM / OpenAI / DeepSeek / 11Labs)
- **DeepSeek/Llama/Qwen (Research & Scripting):** ~$0.05
- **Vision QA (Llama 3.2 90B Vision):** Analyzing 50 frames ~ $0.15
- **Image Generation (NIM Flux):** 50 images @ $0.03 ea = $1.50
- **ElevenLabs Voiceover:** ~3,000 words (~15,000 chars) @ $0.30 per 1k chars = ~$4.50

### 💰 Total Estimated Cost per Video
- **Azure Infrastructure Cost:** ~$0.44 to $0.62 per video
- **External API Cost:** ~$6.20 per video
- **GRAND TOTAL:** **~$6.80 per video**
 *(Note: 65% of your cost is just ElevenLabs audio!)*

---

## 2. Time Estimation per Video

1. **Research & Web Scraping:** 10 mins
2. **Script Generation & Editing Brain:** 5 mins
3. **Voiceover Generation (11Labs):** 2 mins
4. **Visual Lab (Generating 50 B-roll images + Cutouts):** 5-10 mins
5. **Remotion Render (16-Core Azure VM):** 10-15 mins
6. **Vision QA Loop:** 5 mins

⏱️ **Total Time:** **~35 to 45 minutes** from "Idea" to "Final MP4".

---

## 3. Your $1,000 Runway

Because your Azure infra costs are actually hyper-optimized (spinning down VMs when not in use), the $1,000 in Azure credits acts purely as your compute and rendering bank.

- **Azure Spend per Video:** ~$0.62
- **Runway:** $1,000 / $0.62 = **~1,600 Videos**

You have enough Azure compute credits to render an astonishing **1,600 documentaries**. 

*The Real Bottleneck:* 
To render 1,600 videos, you would need to spend over **$10,000 externally** on ElevenLabs and NIM Image generation. 

**How to extend the runway to infinity:** 
Use your $1,000 Azure credits to rent a beefy **GPU instance (NC-series)** and run **Stable Diffusion (for images) and XTTS/Kokoro (for voice synthesis) locally on the VM**. If you do this, your API costs drop to $0, and your $1,000 Azure credit will fully cover the entire compute, generation, and rendering of approximately **800 to 1,000 videos**.

---

## 4. Distributing the Workload: Azure vs. Google Cloud (GCP)
You also have **₹30,000 INR (~$360 USD)** in Google Cloud (GCP) credits. To perfectly optimize runway and stop these credits from burning simultaneously, we should split the media factory across both clouds natively based on their unique strengths.

### The Hybrid Cloud Split

**Google Cloud (The Brain & The Assets) - ₹30,000 INR**
GCP is excellent for cheap, long-standing persistent data and orchestrated serverless functions:
- **Cloud Run / Functions (The Orchestrator):** Host your Python Agent scripts (like the newly rewritten `run_deep_reddit.py`) on serverless instances. GCP will scrape Reddit and Twitter for pennies.
- **Google Cloud Storage (The Data Lake):** GCP storage is exceptionally fast and cheap for holding your generated MP3s, Scripts, and B-Roll cutout assets before rendering.
- **The Workflow:** GCP does the "thinking and organizing" 24/7 without burning heavy hourly rates.

**Microsoft Azure (The Heavy Metal Factory) - $1,000 USD**
Azure is for raw, massive parallel compute that you only pay for when rendering.
- **N-Series GPUs (The Gen Lab):** Use your $1,000 Azure bank to host the custom Stable Diffusion (B-roll) and Kokoro (Voice) servers. 
- **F-Series VMs (The Remotion Renderer):** When GCP finalizes the video manifest, it pings Azure to boot up a 32-core beast, downloads the assets from GCP, renders the final MP4 in 10 minutes, and immediately deallocates.

**Result of this Split:**
* GCP handles the persistent intelligence.
* Azure handles the transient heavy rendering/generative lifting.
* You never pay for an "idle" heavy server.
