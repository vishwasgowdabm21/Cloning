# Claw Bot: AI-Native Autoregressive Production Engine

## The Current State (Where We Are Today)
Currently, Claw Bot is a **command-line pipeline** that takes a single user prompt (e.g., "Make a documentary about Epstein") and manually executes sequential tasks. It leverages multi-agent web scraping (Reddit, Twitter), converts it into a factual script via deep LLMs, uses ElevenLabs for narration, triggers diffusion models (NIM/Stable Diffusion) to generate B-roll, and uses an engineer's editing framework (Remotion + React) to render a video on the local machine. 

Right now, it acts as a **"Co-Pilot for Video Essays"**, where the human is the orchestrator—running Python scripts natively, setting directories manually, and pushing renders out via their own GPU or basic server instances.

---

## The Master Vision (What We Are Building)
Claw Bot is evolving from a local "video script co-pilot" into the world's first **Fully Autonomous Media Factory**. We are building the programmatic equivalent of a Netflix/Vox production house that scales horizontally—meaning it can produce one documentary per day, or *one hundred*, based purely on API-driven intelligence and robust cloud mechanics.

In the final state, the system is fully **autoregressive**. The human defines the creative boundaries and topics just once, and the engine:
1. **Forecasts:** Scrapes social sentiment globally in real-time to identify breaking or deeply engaging topics before they peak.
2. **Synthesizes:** Deploys a self-improving swarm of research agents that cross-reference claims against trusted databases, bypassing hallucinations.
3. **Architects:** Auto-generates programmatic editing configurations (React/Remotion code manifests), syncing dynamically generated B-roll and cloned voiceovers with military precision.
4. **Iterates:** Uses a "Vision Agent" to literally *watch* the generated video frames via Multimodal LLMs, correcting visual pacing and bad image crops before it even hits the final render queue.
5. **Renders & Ships:** Spins up transient rendering farms in the cloud, renders the high-fidelity video, and directly publishes to YouTube/TikTok/Twitter.

It is no longer a tool you "use." It is an AI-native media company running code-generated cinema entirely autonomously.

---

## Technical Architecture & Microsoft Azure Requirements

To scale from a local Python environment to a planetary-scale media factory, Claw Bot relies heavily on hyper-scalable enterprise infrastructure, specifically leveraging the **Microsoft Azure Ecosystem**:

### 1. The Autonomous "Brain" (Azure Kubernetes Service)
We are moving away from running Python scripts sequentially on a local Mac. 
- **Requirement:** **Azure Kubernetes Service (AKS)**
- **Why?** The research swarm requires orchestrating dozens of self-healing containers. When a topic is triggered, Claw Bot spawns transient containers for Reddit scraping, YouTube transcription, and document analysis. AKS allows us to auto-scale these workers so the research phase takes 3 minutes instead of 3 hours, regardless of how many topics are generated concurrently.

### 2. High-Fidelity Rendering Farms (Azure Virtual Machines - Compute & Scale Sets)
Video rendering is entirely bounded by CPU and RAM threading (via Remotion code).
- **Requirement:** **Azure Virtual Machine Scale Sets (Compute Optimized F-Series)**
- **Why?** We are building a "serverless rendering farm." Instead of hanging a single local gaming PC on a Tailscale network, our engine will automatically deploy Azure VM Scale Sets the moment a video manifest is finalized. It splits a 20-minute video into 10 chunks, renders them concurrently across 10 Azure VMs, stitches them together, and immediately shuts the VMs down. 

### 3. Generative B-Roll Lab (Azure N-Series GPUs AI Compute)
Generating hyper-specific B-roll (Flux, Stable Diffusion) and running local Multimodal Vision Q/A (Llama-Vision) on thousands of frames requires bare-metal generative power without hitting rate-limit APIs.
- **Requirement:** **Azure N-Series VMs (A10 / A100 GPUs) & Azure Machine Learning**
- **Why?** We will host our own dedicated inference endpoints inside Azure. This guarantees privacy over our proprietary video datasets and removes third-party API throttling, allowing the generation of 5,000+ images per documentary at sub-second latency.

### 4. Media Asset Store & Streaming Pipelines
- **Requirement:** **Azure Blob Storage & Azure Content Delivery Network (CDN)**
- **Why?** Videos are massive. A single documentary may generate 50GB of raw cutouts, high-res audio stems, and intermediate video states. Azure Blob Storage acts as the ultra-fast data lake holding the manifest assets so the compute clusters can pull them instantly during the rendering phase.

### 5. Financial Safeguards (Azure Cost Management API)
- **Requirement:** **Azure Cost Management & Billing SDKs**
- **Why?** Our engine programmatically spends money (spinning up 100-core CPU renders). We have strictly built Python guardrails utilizing the `mgmt-costmanagement` SDK to enforce zero-tolerance financial shutdowns if the AI engine attempts to exceed hard-coded daily budget limits, keeping startup runway secure natively.
