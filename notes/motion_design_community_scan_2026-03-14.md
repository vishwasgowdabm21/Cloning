# Motion + Design Community Scan

Date: 2026-03-14

This is a prep note for improving Claw Bot's video editor, image finder, and research-to-render flow before the next documentary run.

## What looked most useful

1. Remotion already has an official template ecosystem, not just a core SDK.
Source: https://www.remotion.dev/templates
Why it matters: the project should treat reusable scene systems, editors, caption rigs, and server-render workflows as first-class inputs instead of reinventing every composition.

2. The main Remotion repo is active, large, and explicitly positioned around reusable React composition patterns.
Source: https://github.com/remotion-dev/remotion
Why it matters: stay close to the official composition model for production reliability, and borrow from its showcase/template patterns instead of drifting into custom one-off rendering logic.

3. There is already open-source work around Remotion-based editors and template libraries.
Sources:
- https://github.com/reactvideoeditor/remotion-templates
- https://github.com/designcombo/react-video-editor
- https://github.com/reactvideoeditor/free-react-video-editor
Why it matters: we should keep our editor flow template-driven and graph-visible, not hidden behind raw scripts and logs.

4. Figma-adjacent open source keeps pointing toward design handoff and animation scripting, not static mockups.
Sources:
- https://github.com/mariohamann/figma-export-assets
- https://github.com/devforth/scriptimate
- https://github.com/apple/ml-keyframer
Why it matters: the better path is to turn design references into motion tokens, animation presets, and asset-export pipelines that code can consume.

5. The Reddit signal is less about "what library should I use?" and more about workflow confidence.
High-signal communities scanned:
- r/remotion
- r/motiondesign
- r/FigmaDesign
- r/videoediting
- r/editors
- r/n8n
Saved scan output:
- /Users/akshaye/Documents/Claw Bot/research-agents/output/community_motion_scan.json

## What we should steal

1. Motion presets, not random pans.
Scene types should map to motion styles like `urgent-cut`, `slow-drift`, `parallax-glide`, and `documentary-push`.

2. Design tokens in the manifest.
Every scene should carry hints for:
- motion preset
- caption style
- font direction
- texture direction

3. Asset curation as a separate layer.
Scraping is not the hard part. Ranking is the hard part.
Every image should carry:
- caption
- tags
- best use
- text density
- clutter
- human presence
- documentary score

4. Figma export should be pipeline-friendly.
If we want design-led motion later, exportable assets and SVG-based animation inputs need to feed the renderer cleanly.

5. Workflow visibility beats magical hidden automation.
The community consistently rewards systems that show stage status, asset choices, and render intent.

## Immediate code implications

1. Community scanning now has a reusable CLI and broader defaults in:
- /Users/akshaye/Documents/Claw Bot/factory/community_signal.py

2. Vision analysis now produces structured editorial metadata in:
- /Users/akshaye/Documents/Claw Bot/research-agents/agents/vision_agent.py

3. The editing brain now uses richer asset metadata plus scene design/motion presets in:
- /Users/akshaye/Documents/Claw Bot/research-agents/video_studio/nim_editing_brain.py

## Next moves after you hand over the Epstein assets

1. Run the new prep flow on the script/audio.
2. Refresh the community-informed image scan if we want a second pass on motion/design references.
3. Generate missing landscape stills from the curated prompts.
4. Run the NIM editing brain with vision annotations enabled.
5. Review the render and tighten any clutter/readability issues.
