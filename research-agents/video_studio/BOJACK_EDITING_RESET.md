# BoJack Editing Reset

## The Call

Do not pre-splice five seasons into one giant intermediate video.

That would make iteration slower, timeline mistakes harder to catch, and parallel retrieval much more fragile. For BoJack, the right move is:

1. Keep episode files as canonical sources.
2. Build a subtitle-level timing index.
3. Let agents query the index for exact episode/time windows.
4. Extract only the frames or short clips we need.
5. Use those results as inputs to the editing brain and Remotion.

This gives us speed, precision, and auditability.

## What We Need To Prove

For BoJack essays, every shot choice should be defensible in one of three ways:

1. Dialogue proof
   The chosen timestamp contains the line or nearby cue that the script references.
2. Sequence proof
   The chosen timestamp sits inside the exact story beat being discussed.
3. Visual proof
   The chosen frame set comes from the matched episode window and can be vision-ranked after extraction.

The new timeline tooling supports that by returning:

- `episodeId`
- `startSec`
- `endSec`
- the matched subtitle text
- the local episode video path, if available

That means we can always say why a frame was selected and where it came from.

## Visual Language Reset

The BoJack work should not look like a generic documentary explainer.

Recommended visual language:

- Decayed prestige TV
  Clean compositions, but with emotional corrosion: film grain, dimmed neon, paper textures, soft highlight bloom, slight chromatic dirt.
- Confessional text rewards
  Important emotional lines should land as deliberate on-screen reward text, not just passive captions.
- Psychological evidence boards
  Use clustered frames, tiny annotations, orbiting callouts, and relationship maps when we are explaining patterns, not just events.
- Rich stillness over empty motion
  BoJack often works best with emotionally loaded still frames, slow camera drift, and deliberate pauses rather than constant kinetic movement.
- Episode memory fracture
  When a section jumps across seasons, let the language change slightly: aspect ratio masks, frame stamps, TV-timecode treatment, or scrapbook overlays.

## Reward Text Rules

Use reward text when a line does one of these jobs:

1. Compresses the thesis into 3-8 words.
2. Reframes the audience's interpretation.
3. Pays off a setup from 20-60 seconds earlier.
4. Names a pattern BoJack is exposing.

Examples of reward-text style:

- `THE EXHAUSTION OF THE PERFORMANCE`
- `WINNING IS NOT THE HARD PART`
- `SELF-AWARENESS IS NOT REDEMPTION`
- `ANESTHESIA, NOT ESCAPE`

This text should feel earned, not constant. The edit should “reward” attention with crisp conceptual labels.

## Retrieval Architecture

### Source of truth

- Episode videos remain untouched in their season/episode files.
- Subtitles provide exact timestamps.
- Optional episode scripts provide broader episode-level recall.

### Retrieval flow

1. Essay script comes in.
2. Split it into paragraph-sized blocks.
3. Match each block against the BoJack subtitle index.
4. Keep the top episode/time windows.
5. Extract a few frames per window.
6. Optionally run vision ranking on those extracted frames.
7. Feed the approved frames/clips into the Remotion manifest.

### Why this beats full pre-processing

- Faster iteration: no giant pre-render step.
- Better precision: we preserve season/episode provenance.
- Better parallelism: agents can query different lines at once.
- Better correction: if a match is wrong, we replace one shot, not rebuild a mega-cache.

## What The New Tool Does

File:

- `research-agents/video_studio/bojack_timeline_tool.py`

Capabilities:

- `fetch-subs`
  Downloads timestamped English BoJack subtitles from OpenSubtitles.
- `build-index`
  Builds a searchable subtitle window index and attaches local episode video paths.
- `lookup`
  Finds top candidate episode/time windows for a query.
- `match-script`
  Runs a whole essay script block-by-block.
- `retrieve-frames`
  Looks up a query and extracts exact candidate frames.
- `extract-clip`
  Cuts an exact clip from a resolved episode source.
- `serve`
  Runs a lightweight HTTP service for parallel agents.

## Recommended Operating Model

### First-time setup

1. Fetch subtitles.
2. Point the tool at the folder that contains the episode videos.
3. Build the index.
4. Keep that index on disk and refresh only when the source library changes.

### During writing/editing

1. Run `match-script` on the essay draft.
2. Review the returned episode/time windows.
3. Run `retrieve-frames` for lines that need visual evidence.
4. If a block needs motion rather than stills, cut a short clip from the exact matched window.

## Missing Episode Handling

If the script matches an episode beat but the source video is not available yet, keep the slot.

Do this:

1. Preserve the matched `episodeId`, `startSec`, `endSec`, and subtitle proof.
2. Mark the result as a placeholder instead of deleting it.
3. Keep the intended duration in the cut.
4. Fill that slot later when the missing episode file is uploaded.

The timeline tool now returns these fields for unavailable sources:

- `sourceAvailable`
- `placeholderRequired`
- `placeholderReason`
- `placeholderDurationSec`
- `placeholderLabel`

That lets us keep the structure of the BoJack essay intact even if some episodes have not been uploaded to GCP yet.

## Example Commands

Fetch subtitles:

```bash
python research-agents/video_studio/bojack_timeline_tool.py fetch-subs \
  --output-dir research-agents/output/bojack/subtitles
```

Build index:

```bash
python research-agents/video_studio/bojack_timeline_tool.py build-index \
  --subtitles-dir research-agents/output/bojack/subtitles \
  --episodes-dir "/path/to/bojack/episodes" \
  --scripts-dir "/path/to/bojack/scripts" \
  --gcs-prefix "gs://your-bucket/bojack_ingest/..." \
  --output-index research-agents/output/bojack/bojack_timeline_index.json
```

Match a full essay:

```bash
python research-agents/video_studio/bojack_timeline_tool.py match-script \
  --index-path research-agents/output/bojack/bojack_timeline_index.json \
  --script-path final_bojack_script.txt \
  --top-k-per-block 5
```

Ask for frames from a concept:

```bash
python research-agents/video_studio/bojack_timeline_tool.py retrieve-frames \
  --index-path research-agents/output/bojack/bojack_timeline_index.json \
  --query "BoJack and Sarah Lynn in the planetarium" \
  --output-dir research-agents/output/bojack/frame_pulls/planetarium \
  --cache-dir research-agents/output/bojack/video_cache \
  --matches 3 \
  --frames-per-match 4
```

Run the local endpoint:

```bash
python research-agents/video_studio/bojack_timeline_tool.py serve \
  --index-path research-agents/output/bojack/bojack_timeline_index.json \
  --host 127.0.0.1 \
  --port 8765
```

## Suggested Endpoint Usage

### `POST /lookup`

```json
{
  "query": "stupid piece of shit monologue",
  "top_k": 8,
  "episode_limit": 4
}
```

### `POST /match-script`

```json
{
  "script_path": "/Users/akshaye/Documents/Claw Bot/final_bojack_script.txt",
  "top_k_per_block": 5
}
```

### `POST /retrieve/frames`

```json
{
  "query": "BoJack and Sarah Lynn in the planetarium",
  "output_dir": "/Users/akshaye/Documents/Claw Bot/research-agents/output/bojack/frame_pulls/planetarium",
  "cache_dir": "/Users/akshaye/Documents/Claw Bot/research-agents/output/bojack/video_cache",
  "matches": 3,
  "frames_per_match": 4
}
```

## Next Practical Step

Once the episode video directory is available locally or mounted from the server, we should:

1. Fetch the subtitles.
2. Build the index against the actual episode files.
3. Run `match-script` on the current BoJack essay draft.
4. Inspect 3-5 important blocks manually to calibrate the scoring before we automate frame ranking with vision.
