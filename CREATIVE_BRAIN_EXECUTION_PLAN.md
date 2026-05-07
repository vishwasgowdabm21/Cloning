# Claw Bot Creative Brain Execution Plan

## What this becomes

You are not building a generic chatbot. You are building a persistent creative operating system for YouTube automation:

- an intake surface where you drop half-formed ideas
- an orchestration layer that delegates research to swarms
- a creator-intelligence layer that can ingest one YouTube link and unpack the whole creator
- a writer room that turns evidence into hooks, outlines, drafts, and rewrites
- a visual intelligence layer that reads article images, screenshots, thumbnails, and archived assets
- an edit brain that converts narrative intent into Remotion manifests and QA loops
- a memory layer that gets better with every run

The goal is a virtual producer brain, not a one-shot prompt box.

## Why this exists

The real problem is not writing speed.

The real problem is orchestration drag and context-switch tax.

You can write in 15 minutes.
But getting from vague idea to evidence, angle, structure, assets, edit plan, and channel-specific alignment turns that into a two-day interruption.

So the product must do three things:

- preserve your thinking state between agency work and creator work
- learn your philosophy from edits instead of making you restate it
- propagate those lessons across every relevant agent, channel, and workflow

This is why a normal kanban or Notion clone is not enough.
It needs to behave like personal software with memory, taste, and initiative.

It should think like:

- a creator hunting angles
- a writer chasing retention
- a ruthless YouTube operator studying titles, thumbnails, openings, and pacing
- a trend hacker trying to exploit the algorithm without losing narrative quality

## What already exists in this repo

Strong building blocks already exist:

- `research-agents/orchestrator.py`: concurrent collection plus sequential analysis
- `research-agents/agents/web_scraper_agent.py`: Playwright-based web reading
- `research-agents/agents/image_agent.py`: image download and cataloging
- `research-agents/agents/youtube_agent.py`: transcript and creator research foundation
- `research-agents/agents/vision_agent.py`: NVIDIA NIM vision analysis
- `research-agents/agents/analyst_agent.py`: research synthesis via NIM
- `research-agents/agents/script_writer_agent.py`: long-form script writing via NIM
- `research-agents/agents/editing_brain_agent.py`: bridge into the NIM edit brain
- `research-agents/video_studio/nim_editing_brain.py`: manifest planning and render review
- Remotion projects in `mobster-video`, `iran-video`, `bojack-video`, `epstein-video`
- `dashboard/`: an initial control tower, but currently only a passive state viewer

This means the product is not starting from zero. The missing layer is the control plane and the memory system.

## The gap

Right now the system is script-driven.

It can run agents.
It can generate scripts.
It can review renders.

But it does not yet have:

- a durable board of work across runs
- a first-class project brief object
- a source graph that persists evidence beyond a single script
- a feedback loop that stores why one draft worked and another failed
- a UI made for ideation, commenting, context switching, and structured delegation

## Use NVIDIA NIM for these roles

NIM should be the model fabric, not the crawler.

Use NIM for:

- research summarization
- contradiction detection across sources
- story angle generation
- outline planning
- script drafting and rewriting
- image and screenshot understanding
- edit manifest planning
- render QA
- tagging and indexing assets

Use Playwright and normal scraping workers for:

- crawling websites
- reading dynamic pages
- collecting article text
- screenshotting pages
- harvesting image URLs and captions
- extracting metadata from source pages

Use YouTube ingestion for:

- expanding a single video link into the creator profile
- listing recent and top videos for that creator
- downloading transcripts in bulk
- analyzing title formulas, description patterns, hooks, and topic clustering
- building reusable creator intelligence for future scripting

Use storage and search infrastructure for:

- durable source memory
- asset lineage
- retrieval over prior projects
- training data for future runs

## Recommended model roles

Based on what is already in the repo:

- Research synthesis: `deepseek-ai/deepseek-v3.2`
- Structure and reasoning: `qwen/qwq-32b`
- Script writing and rewrites: `writer/palmyra-creative-122b` or `meta/llama-3.3-70b-instruct`
- Vision QA and screenshot reading: `meta/llama-3.2-90b-vision-instruct`
- Still generation: Flux through NIM

## Target architecture

### 1. Control plane

This is the real product surface.

Core objects:

- `brief`: what you want to make, for whom, and why now
- `channel_bible`: canonical doctrine for one channel, including voice, pacing, guardrails, and forbidden moves
- `run`: one execution of the swarm against a brief
- `card`: a unit of work on the board
- `source`: a page, transcript, image, PDF, screenshot, or note
- `claim`: extracted assertion tied to evidence
- `asset`: downloaded or generated media with provenance
- `draft`: outline, script, manifest, or edit revision
- `feedback`: comments, approvals, rejections, quality scores

Board lanes:

- Idea Inbox
- Research Swarm
- Evidence Graph
- Script Lab
- Visual Lab
- Edit Brain
- Publish Queue

### 2. Worker architecture

Use an orchestrator plus specialized workers:

- intake agent: normalizes your initial thought into a structured brief
- planner agent: creates a run plan and agent assignments
- browser workers: crawl URLs and queries with Playwright
- creator intel worker: pulls a creator profile from one YouTube link and studies their catalog
- transcript workers: collect YouTube and media transcripts
- vision workers: analyze article images and screenshots
- evidence agent: extract claims, dates, names, quotes, entities
- writer agents: generate hooks, outlines, drafts, rewrite variants
- edit brain worker: produce Remotion manifests and review rendered frames
- librarian agent: saves everything back into memory

For execution, move from ad hoc scripts to a real queue:

- `FastAPI` control API
- `Postgres + pgvector` for core data and semantic retrieval
- `Redis` or `pg-boss` for jobs now
- `Temporal` later if you want reliable long-running workflows

### 3. Memory and training engine

Do not start with model fine-tuning.
Start with operational memory.

Store:

- every source with URL, publisher, crawl timestamp, screenshot path, extracted text
- every image with alt text, surrounding caption, source URL, hash, dimensions, EXIF if present
- every claim with evidence links
- every script version with user comments and quality ratings
- every render review with failure reasons
- every thumbnail/title/hook experiment with outcomes
- every channel bible revision and operator doctrine update
- every manual edit transformed into a reusable lesson

This gives you a training engine portal where you can see:

- which research sources repeatedly lead to strong videos
- which hooks convert
- which structures retain attention
- which visual styles pass QA
- which agent combinations work best for which channel/topic
- which creator patterns are worth stealing, remixing, or deliberately avoiding
- which of your own edits should become system-wide doctrine

That is the first real moat.

## UI direction

The current dashboard should evolve into three surfaces:

### 1. Mission Control

- kanban board
- active runs
- agent roster
- system logs
- cloud cost and worker state

### 2. Writer Studio

- rich text blocks, not one giant textarea
- outline pane + draft pane + evidence pane
- inline comments on text selection
- “rewrite this paragraph with stronger hook” actions
- context pills for tone, audience, format, and guardrails
- source-backed writing, where every strong claim can reveal evidence
- creator mode, where paragraphs can be rewritten in the structural style of a chosen channel

### 3. Training Portal

- run history
- channel bible management
- source graph
- asset lineage
- script comparison
- QA scorecards
- feedback analytics

## What to keep and what to change

Keep:

- the existing research agent classes
- the NIM edit brain and visual lab
- Remotion as the rendering layer
- the cloud split if costs still favor it

Change:

- stop treating state as a single flat JSON dashboard dump
- stop coupling orchestration to one-off Python entry scripts
- stop storing memory only inside per-run output folders
- stop treating YouTube research as just transcript download instead of creator intelligence

Add:

- a normalized project/run/source/claim/asset schema
- a `channel_bible` schema
- a feedback propagation engine
- a queue-backed orchestrator
- durable vector retrieval
- a proper operator UI

## Immediate build order

### Phase 1: stabilize the control plane

- create a real `brief` intake flow
- create a kanban board tied to structured cards
- define lane transitions
- let agents write status updates back into the board
- persist active run context separately from logs

### Phase 2: add evidence memory

- save crawled pages as first-class sources
- save screenshots and image metadata
- extract claims, entities, and quotes into a graph
- enable retrieval of prior projects by topic and pattern
- persist creator profiles, video catalogs, transcript corpora, and title/description pattern summaries
- persist channel bibles, operator lessons, and propagation targets

### Phase 3: build the writer studio

- block-based editor
- inline commenting
- rewrite commands
- source reveal for every paragraph
- draft comparison and approval flow
- creator emulation controls for pacing, hook style, and transition rhythm
- doctrine-aware rewrites that preserve your philosophy by default

### Phase 4: connect edit intelligence

- manifest generation from approved draft
- asset recommendation and generation
- render QA loop
- patch suggestions back into script and manifest

### Phase 5: training portal

- run analytics
- scorecards
- feedback capture
- style memory
- reusable narrative patterns
- creator leaderboard views for title, hook, and transcript pattern mining
- automatic propagation of approved lessons to writer, title, thumbnail, and planning agents

## Technical caution points

- Crawling newspapers and premium sources requires legal and operational discipline. Respect site terms, rate limits, robots, and copyright boundaries.
- Treat image analysis as evidence assistance, not factual certainty.
- For YouTube production, provenance matters. Every strong factual line should trace back to a saved source.
- Do not “train” on everything blindly. Curate approved outputs and high-performing artifacts.

## Recommendation for this repo

Short term:

- use the upgraded `dashboard/` as the first control-plane prototype
- keep Python for orchestration and NIM integration
- add a database-backed memory service next

Medium term:

- build a dedicated React control room for Mission Control + Writer Studio
- keep the FastAPI API as the backend contract

If you do this in order, you will stop running a pile of agents and start running a creative production system.
