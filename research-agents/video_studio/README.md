# NVIDIA NIM Video Studio Brain

This folder provides an intelligent editing workflow for documentary / video essay production:

1. `plan` turns script + assets + audio into a Remotion scene manifest.
2. `review` inspects rendered frames with a vision model and returns fast fixes.
3. `review --watch` keeps reviewing as renders update for near real-time feedback.
4. `nim_visual_lab.py` generates missing b-roll stills and creates cutouts.

## Environment

Set these env vars (do not hardcode keys in files):

```bash
export NVIDIA_API_KEY="..."
export NVIDIA_NIM_BASE_URL="https://integrate.api.nvidia.com/v1"
# optional overrides
export NVIDIA_NIM_MODEL="meta/llama-3.3-70b-instruct"
export NVIDIA_NIM_VISION_MODEL="meta/llama-3.2-90b-vision-instruct"
```

Bootstrap dependencies:

```bash
bash research-agents/video_studio/bootstrap.sh .venv/bin/python
```

## Generate a Manifest

```bash
cd /Users/akshaye/Documents/Claw\ Bot
python research-agents/video_studio/nim_editing_brain.py plan \
  --title "Documentary Draft" \
  --script-path "notes/script.txt" \
  --public-dir "mobster-video/public" \
  --assets-dir "mobster-video/public/images" \
  --assets-dir "mobster-video/public/cutouts" \
  --audio-path "mobster-video/public/audio/narration.mp3" \
  --output-manifest "mobster-video/public/manifests/generated_manifest.json" \
  --output-report "research-agents/output/production/editing_brain_plan.json" \
  --max-scenes 20
```

## Review a Render

```bash
python research-agents/video_studio/nim_editing_brain.py review \
  --video-path "mobster-video/out/scrapbook.mp4" \
  --output-report "research-agents/output/production/editing_brain_review.json" \
  --sample-every-sec 6 \
  --max-frames 24
```

## Live Review Loop

```bash
python research-agents/video_studio/nim_editing_brain.py review \
  --video-path "mobster-video/out/scrapbook.mp4" \
  --output-report "research-agents/output/production/editing_brain_review.json" \
  --watch --poll-interval-sec 20
```

This loop re-runs vision QA when render output changes and quickly flags composition/clutter/readability issues.

## Generate B-Roll Still Images With NIM (Flux)

```bash
python research-agents/video_studio/nim_visual_lab.py generate \
  --output-dir "mobster-video/public/generated" \
  --prompt "Archive-style photo collage wall of red-string investigations, cinematic, 16:9"
```

You can also provide many prompts in a file:

```bash
python research-agents/video_studio/nim_visual_lab.py generate \
  --output-dir "mobster-video/public/generated" \
  --prompts-file "notes/visual_prompts.txt"
```

## Remove Backgrounds for Scrapbook Cutouts

```bash
python research-agents/video_studio/nim_visual_lab.py cutout \
  --input-dir "mobster-video/public/generated" \
  --output-dir "mobster-video/public/cutouts" \
  --limit 40
```
