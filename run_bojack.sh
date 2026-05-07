#!/usr/bin/env bash
# BoJack Horseman overnight research + script pipeline
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESEARCH_DIR="$SCRIPT_DIR/research-agents"
VENV="$SCRIPT_DIR/.venv"
LOG_DIR="$SCRIPT_DIR/logs/overnight_2026-04-08_17-06"
mkdir -p "$LOG_DIR"

echo "=== BOJACK RUN STARTING: $(date) ===" | tee "$LOG_DIR/bojack.log"

# Activate venv
source "$VENV/bin/activate"
echo "[OK] .venv activated" | tee -a "$LOG_DIR/bojack.log"

# Load env
set -a; source "$RESEARCH_DIR/.env"; set +a
echo "[OK] .env loaded" | tee -a "$LOG_DIR/bojack.log"

export PYTHONPATH="$RESEARCH_DIR:$SCRIPT_DIR"

# Swap in BoJack config
cp "$RESEARCH_DIR/research_config_bojack.json" "$RESEARCH_DIR/research_config.json"
echo "[OK] BoJack config active" | tee -a "$LOG_DIR/bojack.log"

# Run
cd "$RESEARCH_DIR"
python orchestrator.py 2>&1 | tee -a "$LOG_DIR/bojack.log" || true

echo "=== BOJACK RUN COMPLETE: $(date) ===" | tee -a "$LOG_DIR/bojack.log"

# Restore epstein config
cp "$LOG_DIR/epstein_config_backup.json" "$RESEARCH_DIR/research_config.json"
echo "[OK] Restored Epstein config" | tee -a "$LOG_DIR/bojack.log"

# Find the script
SCRIPT_PATH=$(find "$RESEARCH_DIR/output/BoJack Horseman" -name "script.md" 2>/dev/null | head -1 || true)
if [ -n "$SCRIPT_PATH" ]; then
    WORDS=$(wc -w < "$SCRIPT_PATH" 2>/dev/null || echo "?")
    echo "[DONE] BoJack script: $SCRIPT_PATH (~$WORDS words)" | tee -a "$LOG_DIR/bojack.log"
    osascript -e 'display notification "BoJack script ready!" with title "Claw Bot Done" sound name "Glass"' 2>/dev/null || true
else
    echo "[WARN] No script.md found in BoJack Horseman output" | tee -a "$LOG_DIR/bojack.log"
fi
