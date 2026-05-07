# Second Brain Runbook

## Start the UI

From the repo root:

```bash
bash start_second_brain.sh
```

Then open:

- `http://127.0.0.1:8000`

## What the UI is

The UI is served by:

- `/Users/akshaye/Documents/Claw Bot/dashboard/server.py`
- `/Users/akshaye/Documents/Claw Bot/dashboard/static/index.html`
- `/Users/akshaye/Documents/Claw Bot/dashboard/static/app.js`
- `/Users/akshaye/Documents/Claw Bot/dashboard/static/style.css`

It currently gives you:

- idea intake
- operator feedback capture
- doctrine editing via channel bibles
- creator-intel aware mission board
- active brief hero
- agent roster
- recent run tracker
- creator profile memory
- learned rules and recent edit memory
- autonomous channel bible generation from saved creator intel

## How you interact with it

1. Open the app in the browser.
2. Fill `Idea Intake` with a title, angle, creators, and constraints.
3. Click `Ignite Run`.
4. Move cards across `Story River` as work advances.
5. Use `Feedback Engine` whenever you rewrite or change strategy.
6. Use `Channel Bible Atelier` to edit doctrine directly or generate a bible from saved creator intel.
7. The feedback engine stores those lessons as reusable rules.

## Current limitations

- The app now uses SQLite-backed memory at `dashboard/data/second_brain.db`.
- Feedback is injected into the script writer prompt path, but not yet into every other agent.
- The editor surface is still control-plane first; block editing and text selection comments are not built yet.
- Creator intelligence is stored and surfaced in the UI, but detailed drill-down views are still light.

## Verified locally

- Dashboard server responds on `http://127.0.0.1:8000`
- NVIDIA NIM connectivity succeeded with a minimal completion test
