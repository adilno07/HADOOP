#!/bin/bash
# ============================================================
#  run_pipeline.sh v2 — Smart Mobility MapReduce Pipeline
#  5 MapReduce jobs + data profiler + dashboard
# ============================================================
set -e

HADOOP_HOME=${HADOOP_HOME:-/opt/hadoop}
STREAMING_JAR=$(find "${HADOOP_HOME}/share/hadoop/tools/lib/" -name "hadoop-streaming-*.jar" | head -1)
MR_DIR="/opt/mapreduce"
HDFS_ROOT="/transport"
RESULTS_DIR="/opt/results"
LOG_FILE="${RESULTS_DIR}/pipeline_$(date +%Y%m%d_%H%M%S).log"
mkdir -p "${RESULTS_DIR}"

GREEN='\033[0;32m'; CYAN='\033[0;36m'; YELLOW='\033[1;33m'
RED='\033[0;31m'; BOLD='\033[1m'; NC='\033[0m'
log()     { echo -e "$@" | tee -a "${LOG_FILE}"; }
ok()      { log "${GREEN}  [OK] $*${NC}"; }
info()    { log "${CYAN}  -->  $*${NC}"; }
warn()    { log "${YELLOW}  [!]  $*${NC}"; }

START_TOTAL=$(date +%s)

# ── run_job function ──────────────────────────────────────────────────────────
run_job() {
    local NUM="$1" NAME="$2" MAPPER="$3" REDUCER="$4" INPUT="$5" OUTPUT="$6"
    local REDUCERS="${7:-4}"

    log ""
    log "${BOLD}${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    log "${BOLD}  JOB ${NUM} — ${NAME}${NC}"
    log "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    info "Input  : ${INPUT}"
    info "Output : ${OUTPUT}"
    hdfs dfs -rm -r -f "${OUTPUT}" 2>/dev/null || true
    local T0=$(date +%s)

    hadoop jar "${STREAMING_JAR}" \
        -D mapreduce.job.name="Job${NUM}_${NAME}" \
        -D mapreduce.job.reduces="${REDUCERS}" \
        -D mapreduce.map.output.compress=true \
        -files "${MAPPER}","${REDUCER}" \
        -mapper  "python3 $(basename ${MAPPER})" \
        -reducer "python3 $(basename ${REDUCER})" \
        -input  "${INPUT}" \
        -output "${OUTPUT}" \
        2>&1 | tee -a "${LOG_FILE}" \
             | grep -E "(INFO mapreduce|WARN|Bytes|Map input|Reduce output|Job)" || true

    local ELAPSED=$(( $(date +%s) - T0 ))
    ok "Job ${NUM} done in ${ELAPSED}s"
    info "Sample output:"
    hdfs dfs -cat "${OUTPUT}/part-*" 2>/dev/null | head -4 | tee -a "${LOG_FILE}"
    log "  ..."
}

# ── Banner ────────────────────────────────────────────────────────────────────
log ""
log "${BOLD}╔══════════════════════════════════════════════════════════════╗${NC}"
log "${BOLD}║  Smart Mobility v2 — 5-Job MapReduce Pipeline                ║${NC}"
log "${BOLD}║  Start: $(date '+%Y-%m-%d %H:%M:%S')                             ║${NC}"
log "${BOLD}╚══════════════════════════════════════════════════════════════╝${NC}"

# ── Step 0: HDFS setup ───────────────────────────────────────────────────────
log ""
log "${BOLD}[0] HDFS setup${NC}"
/opt/scripts/setup_hdfs.sh 2>&1 | tee -a "${LOG_FILE}"

RAW_COUNT=$(hdfs dfs -cat "${HDFS_ROOT}/raw/transport_raw.csv" 2>/dev/null | wc -l)
RAW_COUNT=$((RAW_COUNT - 1))
info "Raw rows: ${RAW_COUNT}"

# ── Jobs 1–5 ─────────────────────────────────────────────────────────────────
run_job 1 "Nettoyage"         \
    "${MR_DIR}/job1_cleaning/mapper.py"    \
    "${MR_DIR}/job1_cleaning/reducer.py"   \
    "${HDFS_ROOT}/raw"     "${HDFS_ROOT}/clean"  2

CLEAN_COUNT=$(hdfs dfs -cat "${HDFS_ROOT}/clean/part-*" 2>/dev/null | wc -l)
REJECT=$((RAW_COUNT - CLEAN_COUNT))
REJECT_PCT=$(echo "scale=1; ${REJECT} * 100 / ${RAW_COUNT}" | bc 2>/dev/null || echo "?")
info "Cleaning: ${CLEAN_COUNT} valid | ${REJECT} rejected (${REJECT_PCT}%)"

run_job 2 "Agregation"        \
    "${MR_DIR}/job2_aggregation/mapper.py" \
    "${MR_DIR}/job2_aggregation/reducer.py"\
    "${HDFS_ROOT}/clean"   "${HDFS_ROOT}/aggregated" 4

run_job 3 "Score_Congestion"  \
    "${MR_DIR}/job3_score/mapper.py"       \
    "${MR_DIR}/job3_score/reducer.py"      \
    "${HDFS_ROOT}/aggregated" "${HDFS_ROOT}/scored" 4

run_job 4 "Detection_Anomalies" \
    "${MR_DIR}/job4_anomalies/mapper.py"   \
    "${MR_DIR}/job4_anomalies/reducer.py"  \
    "${HDFS_ROOT}/scored"  "${HDFS_ROOT}/anomalies" 4

ALERT_COUNT=$(hdfs dfs -cat "${HDFS_ROOT}/anomalies/part-*" 2>/dev/null \
    | grep -c "OUI" || echo "0")
info "Anomalies flagged: ${ALERT_COUNT}"

run_job 5 "Classement_Final"  \
    "${MR_DIR}/job5_ranking/mapper.py"     \
    "${MR_DIR}/job5_ranking/reducer.py"    \
    "${HDFS_ROOT}/anomalies" "${HDFS_ROOT}/ranking" 1

# ── Export results ────────────────────────────────────────────────────────────
log ""
log "${BOLD}[6] Exporting results to ${RESULTS_DIR}${NC}"
for zone in clean aggregated scored anomalies ranking; do
    hdfs dfs -cat "${HDFS_ROOT}/${zone}/part-*" 2>/dev/null \
        > "${RESULTS_DIR}/${zone}.csv" || true
    SIZE=$(wc -l < "${RESULTS_DIR}/${zone}.csv" 2>/dev/null || echo 0)
    info "${zone}.csv — ${SIZE} lines"
done

# ── Dashboard ─────────────────────────────────────────────────────────────────
log ""
log "${BOLD}[7] Generating dashboard${NC}"
RESULTS_DIR="${RESULTS_DIR}" python3 /opt/dashboard/visualize.py \
    2>&1 | tee -a "${LOG_FILE}" || warn "Dashboard generation failed (non-fatal)"

# ── Data profiler ─────────────────────────────────────────────────────────────
log ""
log "${BOLD}[8] Running data profiler${NC}"
python3 /opt/data/data_profiler.py \
    --input   /opt/data/transport_raw.csv \
    --out-dir "${RESULTS_DIR}" \
    2>&1 | tee -a "${LOG_FILE}" || warn "Profiler failed (non-fatal)"

# ── Final report ──────────────────────────────────────────────────────────────
ELAPSED_TOTAL=$(( $(date +%s) - START_TOTAL ))
log ""
log "${BOLD}${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
log "${BOLD}${GREEN}║  PIPELINE COMPLETE                                           ║${NC}"
log "${BOLD}${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "  Total time      : ${ELAPSED_TOTAL}s  ($(echo "scale=1; ${ELAPSED_TOTAL}/60" | bc) min)"
log "  Raw rows        : ${RAW_COUNT}"
log "  Cleaned rows    : ${CLEAN_COUNT}  (${REJECT} rejected)"
log "  Anomaly alerts  : ${ALERT_COUNT}"
log ""
log "  Outputs in ${RESULTS_DIR}:"
ls -lh "${RESULTS_DIR}/" | tee -a "${LOG_FILE}"
log ""
log "  TOP 10 zones congestionnées :"
hdfs dfs -cat "${HDFS_ROOT}/ranking/part-*" 2>/dev/null \
    | grep "^#" | head -12 | tee -a "${LOG_FILE}"
