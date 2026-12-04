#!/bin/bash
# ==============================================================================
# Synology Task Scheduler Specification:
# Schedule: 30 9 * * 1-5 (Mon-Fri 09:30 AM EST / 14:30 UTC - Market Open)
# Execution: Master DAG cycle (quant_levels -> unusual_flow -> gexdex -> confluence)
# ==============================================================================
export PATH="/sbin:/bin:/usr/sbin:/usr/bin:/usr/syno/sbin:/usr/syno/bin:/usr/local/sbin:/usr/local/bin:$PATH"

LOG_FILE="/volume2/homes/rachardv/logs/daily_pipelines.log"
mkdir -p "/volume2/homes/rachardv/logs"

PYTHON_BIN="/volume2/homes/rachardv/venvs/quant-pipelines/bin/python"
export NTFY_ENDPOINT="https://richntfynotifier.synology.me"
export POSTGRES_HOST="192.168.1.68"
export POSTGRES_PORT="5435"
export POSTGRES_DB="quant_db"
export POSTGRES_USER="quant_admin"
export POSTGRES_PASSWORD="quant_secure_pass"

MASTER_DIR="/volume2/homes/rachardv/git-repos/master"
cd "$MASTER_DIR" || exit 1
export PYTHONPATH="$MASTER_DIR/common-lib:$MASTER_DIR"

send_shell_alert() {
    local exit_code="$1"
    local log_tail=$(tail -n 25 "$LOG_FILE" 2>/dev/null)
    local body="Daily morning quant pipeline DAG cycle failed with exit code $exit_code on $(date).

Recent Log:
$log_tail"

    # Attempt localhost port 8008 first, then fallback to public https
    curl -s -X POST \
         -H "Title: PIPELINE FAILURE: Daily Morning Cycle (DAG Crash)" \
         -H "Priority: 5" \
         -H "Tags: rotating_light,skull,error" \
         -d "$body" \
         http://127.0.0.1:8008/quant_alerts || \
    curl -s -X POST \
         -H "Title: PIPELINE FAILURE: Daily Morning Cycle (DAG Crash)" \
         -H "Priority: 5" \
         -H "Tags: rotating_light,skull,error" \
         -d "$body" \
         https://richntfynotifier.synology.me/quant_alerts
}

echo "======================================================================" >> "$LOG_FILE"
echo "[INFO] [START] Daily Quant Pipelines Triggered via Unified Orchestrator at $(date)" >> "$LOG_FILE"
echo "======================================================================" >> "$LOG_FILE"

$PYTHON_BIN scripts/run_daily_cycle.py >> "$LOG_FILE" 2>&1
CYCLE_STATUS=$?

echo "======================================================================" >> "$LOG_FILE"
echo "[INFO] [END] Daily Quant Pipelines completed with exit code: $CYCLE_STATUS at $(date)" >> "$LOG_FILE"
echo "======================================================================" >> "$LOG_FILE"

if [ $CYCLE_STATUS -ne 0 ]; then
    send_shell_alert $CYCLE_STATUS
fi

exit $CYCLE_STATUS
