# BoJack Runtime

Use the BoJack bridge instead of guessing episode order, quotes, or timestamps.

Commands:
`python3 /root/.openclaw/workspace/bojack/bojack_bridge.py health`
`python3 /root/.openclaw/workspace/bojack/bojack_bridge.py lookup --query "stupid piece of shit"`
`python3 /root/.openclaw/workspace/bojack/bojack_bridge.py match --script-path /root/.openclaw/workspace/my_bojack_script.txt`
`python3 /root/.openclaw/workspace/bojack/bojack_bridge.py frames --query "planetarium sarah lynn" --matches 3 --frames-per-match 4`
`python3 /root/.openclaw/workspace/bojack/bojack_bridge.py clip --episode-id S04E06 --start-sec 5.1 --end-sec 8.8`

Working rules:
- Trust the returned `episodeId`, `startSec`, and `endSec` over memory.
- If `placeholderRequired` is true, keep the beat in the edit and leave an empty block for backfill.
- Use `lookup` for quotes/moments, `match` for full narration blocks, `frames` for still selection, and `clip` for exact extraction.
- When checking chronology, verify across the returned season/episode matches before cutting.
