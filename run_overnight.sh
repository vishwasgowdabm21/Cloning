#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# OVERNIGHT VIDEO FACTORY — Epstein + BoJack
# Runs both research + script pipelines sequentially overnight.
# Logs saved to: logs/overnight_YYYY-MM-DD/
# ═══════════════════════════════════════════════════════════════

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESEARCH_DIR="$SCRIPT_DIR/research-agents"
VENV="$SCRIPT_DIR/.venv"
DATE_TAG=$(date +"%Y-%m-%d_%H-%M")
LOG_DIR="$SCRIPT_DIR/logs/overnight_$DATE_TAG"

mkdir -p "$LOG_DIR"

# ── Activate virtualenv ──────────────────────────────────────
if [ -d "$VENV" ]; then
    source "$VENV/bin/activate"
    echo "✅ Activated .venv"
else
    echo "❌ No .venv found at $VENV — aborting" >&2
    exit 1
fi

# ── Load env ─────────────────────────────────────────────────
if [ -f "$RESEARCH_DIR/.env" ]; then
    set -a
    source "$RESEARCH_DIR/.env"
    set +a
    echo "✅ Loaded research-agents/.env"
fi

PYTHONPATH="$RESEARCH_DIR:$SCRIPT_DIR"
export PYTHONPATH

log_header() {
    echo ""
    echo "═══════════════════════════════════════════════════════════"
    echo "  $1"
    echo "  Started: $(date)"
    echo "═══════════════════════════════════════════════════════════"
}

# ═══════════════════════════════════════════════════════════════
# RUN 1: JEFFREY EPSTEIN
# ═══════════════════════════════════════════════════════════════
log_header "🔴 RUN 1 — Jeffrey Epstein" | tee "$LOG_DIR/epstein.log"

# Ensure the epstein config is active
cp "$RESEARCH_DIR/research_config.json" "$LOG_DIR/epstein_config_backup.json"

# Patch config to remove web_scraper (Playwright crashes in macOS background/nohup context)
python3 - <<'PYEOF'
import json, sys
with open("research_config.json") as f:
    c = json.load(f)
c["enabled_agents"] = [a for a in c.get("enabled_agents", []) if a != "web_scraper"]
with open("research_config.json", "w") as f:
    json.dump(c, f, indent=2)
print("✅ Patched: web_scraper removed for background run")
PYEOF

# Run orchestrator with epstein config
cd "$RESEARCH_DIR"
python orchestrator.py 2>&1 | tee -a "$LOG_DIR/epstein.log" || true
EPSTEIN_EXIT=${PIPESTATUS[0]}

if [ $EPSTEIN_EXIT -eq 0 ]; then
    echo "✅ Epstein pipeline DONE at $(date)" | tee -a "$LOG_DIR/epstein.log"
else
    echo "⚠️  Epstein pipeline exited with code $EPSTEIN_EXIT at $(date)" | tee -a "$LOG_DIR/epstein.log"
fi

# ═══════════════════════════════════════════════════════════════
# RUN 2: BOJACK HORSEMAN
# ═══════════════════════════════════════════════════════════════
log_header "🟡 RUN 2 — BoJack Horseman" | tee "$LOG_DIR/bojack.log"

# Swap in the BoJack config (backing up Epstein config first)
cp "$RESEARCH_DIR/research_config.json" "$LOG_DIR/epstein_config_active.json"
cp "$RESEARCH_DIR/research_config_bojack.json" "$RESEARCH_DIR/research_config.json"

cd "$RESEARCH_DIR"
python orchestrator.py 2>&1 | tee -a "$LOG_DIR/bojack.log" || true
BOJACK_EXIT=${PIPESTATUS[0]}

if [ $BOJACK_EXIT -eq 0 ]; then
    echo "✅ BoJack pipeline DONE at $(date)" | tee -a "$LOG_DIR/bojack.log"
else
    echo "⚠️  BoJack pipeline exited with code $BOJACK_EXIT at $(date)" | tee -a "$LOG_DIR/bojack.log"
fi

# ── Restore original epstein config ──────────────────────────
cp "$LOG_DIR/epstein_config_active.json" "$RESEARCH_DIR/research_config.json"
echo "✅ Restored research_config.json to Epstein config"

# ═══════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ═══════════════════════════════════════════════════════════════
echo ""
echo "═══════════════════════════════════════════════════════════"
echo "  🏁 OVERNIGHT RUN COMPLETE — $(date)"
echo "═══════════════════════════════════════════════════════════"
echo ""
echo "  Epstein exit:  $EPSTEIN_EXIT  $([ $EPSTEIN_EXIT -eq 0 ] && echo '✅' || echo '⚠️ ')"
echo "  BoJack exit:   $BOJACK_EXIT   $([ $BOJACK_EXIT -eq 0 ] && echo '✅' || echo '⚠️ ')"
echo ""
echo "  📂 Logs: $LOG_DIR"
echo ""

# ── Find output scripts ────────────────────────────────────────
EPSTEIN_SCRIPT=$(find "$RESEARCH_DIR/output" -name "script.md" -newer "$RESEARCH_DIR/research_config.json" 2>/dev/null | grep -i epstein | head -1 || true)
BOJACK_SCRIPT=$(find "$RESEARCH_DIR/output" -name "script.md" -newer "$RESEARCH_DIR/research_config.json" 2>/dev/null | grep -i bojack | head -1 || true)

if [ -n "$EPSTEIN_SCRIPT" ]; then
    EPSTEIN_WORDS=$(wc -w < "$EPSTEIN_SCRIPT" 2>/dev/null || echo "?")
    echo "  [SCRIPT] Epstein: $EPSTEIN_SCRIPT ($EPSTEIN_WORDS words)"
fi
if [ -n "$BOJACK_SCRIPT" ]; then
    BOJACK_WORDS=$(wc -w < "$BOJACK_SCRIPT" 2>/dev/null || echo "?")
    echo "  [SCRIPT] BoJack:  $BOJACK_SCRIPT ($BOJACK_WORDS words)"
fi

echo ""
echo "  Run these next:"
echo "  cat \"$LOG_DIR/epstein.log\" | tail -20"
echo "  cat \"$LOG_DIR/bojack.log\"  | tail -20"
echo ""

# macOS notification when done
osascript -e 'display notification "Claw Bot overnight run complete" with title "Claw Bot Done" sound name "Glass"' 2>/dev/null || true

exit 0
