# Video Essay Studio Blueprint (Netflix/Vox Production Mode)

This blueprint turns your existing stack into a repeatable documentary engine:

- Research intelligence: multi-agent research + script ideation
- Visual intelligence: NIM vision QA on assets and rendered frames
- Edit intelligence: scene manifest generation from script + assets + audio
- Production engine: Remotion scrapbook composition rendered fully in code

## 1) Pre-Production Intelligence

Inputs:
- Script draft (`notes/script.txt`)
- Narration audio (`mobster-video/public/audio/narration.mp3`)
- Working asset pool (`mobster-video/public/images`, `mobster-video/public/cutouts`)

Use the editing brain to convert script into timed scenes:

```bash
python research-agents/video_studio/nim_editing_brain.py plan \
  --title "Episode Draft" \
  --script-path "notes/script.txt" \
  --public-dir "mobster-video/public" \
  --assets-dir "mobster-video/public/images" \
  --assets-dir "mobster-video/public/cutouts" \
  --audio-path "mobster-video/public/audio/narration.mp3" \
  --output-manifest "mobster-video/public/manifests/generated_manifest.json" \
  --output-report "research-agents/output/production/editing_brain_plan.json"
```

## 2) Visual Asset Factory

Generate additional B-roll with NIM Flux:

```bash
python research-agents/video_studio/nim_visual_lab.py generate \
  --output-dir "mobster-video/public/generated" \
  --prompts-file "notes/visual_prompts.txt"
```

Create scrapbook cutouts:

```bash
python research-agents/video_studio/nim_visual_lab.py cutout \
  --input-dir "mobster-video/public/generated" \
  --output-dir "mobster-video/public/cutouts"
```

## 3) Edit + Render (Code-Native)

The composition id is `ScrapbookDocuEssay` and reads from:
- `mobster-video/public/manifests/generated_manifest.json`

Render:

```bash
cd mobster-video
npm run render:scrapbook
```

## 4) Real-Time QA Loop (Vision Feedback)

One-shot review:

```bash
python research-agents/video_studio/nim_editing_brain.py review \
  --video-path "mobster-video/out/scrapbook.mp4" \
  --output-report "research-agents/output/production/editing_brain_review.json"
```

Continuous watch loop while you iterate:

```bash
python research-agents/video_studio/nim_editing_brain.py review \
  --video-path "mobster-video/out/scrapbook.mp4" \
  --output-report "research-agents/output/production/editing_brain_review.json" \
  --watch
```

## 5) Recommended NIM Model Roles

- Research synthesis: `deepseek-ai/deepseek-v3.2`
- Structural reasoning: `qwen/qwq-32b`
- Script polish / rewrites: `meta/llama-3.3-70b-instruct` or `writer/palmyra-creative-122b`
- Visual QA: `meta/llama-3.2-90b-vision-instruct`
- Still image generation: Flux endpoint (`black-forest-labs/flux.1-schnell`)

## 6) Operating Rhythm

1. Research pass
2. Script pass
3. Manifest generation
4. Asset generation + cutouts
5. Render
6. Vision QA
7. Patch manifest and repeat

This loop is designed for fast iteration speed while preserving documentary-grade narrative structure.
