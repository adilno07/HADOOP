#!/bin/bash
# ============================================================
#  ingest_real_data.sh
#  Full workflow to download Kaggle datasets, convert them
#  to unified schema, profile the data, and load into HDFS.
#
#  Prerequisites (on the HOST before running):
#    pip install kaggle
#    Place ~/.kaggle/kaggle.json with your API credentials
#    Then copy datasets into the container or use --kaggle flag
#
#  Usage inside the container:
#    /opt/scripts/ingest_real_data.sh [OPTIONS]
#
#  Options:
#    --taxi   <path>     Path to yellow_tripdata_*.csv
#    --metro  <path>     Path to Metro_Interstate_Traffic_Volume.csv
#    --uber   <path>     Path to uber-raw-data-*.csv
#    --unisys <path>     Path to unisys weather CSV
#    --min-rows <n>      Minimum rows in output (default: 80000)
#    --skip-download     Skip Kaggle download, use files already in /opt/data/
#    --profile-only      Only run data profiler, skip pipeline
#    --help
# ============================================================

set -e

# ── Defaults ──────────────────────────────────────────────────────────────────
TAXI_PATH=""
METRO_PATH=""
UBER_PATH=""
UNISYS_PATH=""
MIN_ROWS=80000
SKIP_DOWNLOAD=false
PROFILE_ONLY=false
DATA_DIR="/opt/data"
RESULTS_DIR="/opt/results"

GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

log()     { echo -e "$@"; }
ok()      { log "${GREEN}  [OK] $*${NC}"; }
info()    { log "${CYAN}  -->  $*${NC}"; }
warn()    { log "${YELLOW}  [!]  $*${NC}"; }
err()     { log "${RED}  [X]  $*${NC}"; }

# ── Argument parsing ──────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --taxi)        TAXI_PATH="$2";   shift 2 ;;
        --metro)       METRO_PATH="$2";  shift 2 ;;
        --uber)        UBER_PATH="$2";   shift 2 ;;
        --unisys)      UNISYS_PATH="$2"; shift 2 ;;
        --min-rows)    MIN_ROWS="$2";    shift 2 ;;
        --skip-download) SKIP_DOWNLOAD=true; shift ;;
        --profile-only)  PROFILE_ONLY=true;  shift ;;
        --help)
            grep '^#' "$0" | grep -v '!/bin' | sed 's/^# \?//'
            exit 0 ;;
        *)  warn "Unknown argument: $1"; shift ;;
    esac
done

# ── Banner ────────────────────────────────────────────────────────────────────
log ""
log "${BOLD}${CYAN}╔══════════════════════════════════════════════════════════════╗${NC}"
log "${BOLD}${CYAN}║   Smart Mobility — Real Data Ingestion Pipeline              ║${NC}"
log "${BOLD}${CYAN}╚══════════════════════════════════════════════════════════════╝${NC}"
log ""
log "  Data dir    : ${DATA_DIR}"
log "  Results dir : ${RESULTS_DIR}"
log "  Min rows    : ${MIN_ROWS}"
log ""

mkdir -p "${DATA_DIR}" "${RESULTS_DIR}"

# ══════════════════════════════════════════════════════════════════════════════
#  STEP 1 — Download from Kaggle (if available)
# ══════════════════════════════════════════════════════════════════════════════

if [ "${SKIP_DOWNLOAD}" = false ]; then
    log "${BOLD}[STEP 1] Kaggle dataset download${NC}"

    if ! command -v kaggle &> /dev/null; then
        warn "kaggle CLI not found. Install with: pip install kaggle"
        warn "Then place ~/.kaggle/kaggle.json with your credentials."
        warn "Skipping download — will use files already in ${DATA_DIR}/"
    elif [ ! -f "${HOME}/.kaggle/kaggle.json" ]; then
        warn "~/.kaggle/kaggle.json not found. Skipping download."
    else
        ok "kaggle CLI found. Downloading datasets..."

        # NYC Yellow Taxi (2015 — ~2GB, warn user)
        if [ -z "${TAXI_PATH}" ]; then
            info "Downloading NYC Yellow Taxi 2015-01..."
            kaggle datasets download -d elemento/nyc-yellow-taxi-trip-data \
                -f yellow_tripdata_2015-01.csv \
                -p "${DATA_DIR}" --quiet || warn "NYC Taxi download failed"
            [ -f "${DATA_DIR}/yellow_tripdata_2015-01.csv" ] && \
                TAXI_PATH="${DATA_DIR}/yellow_tripdata_2015-01.csv"
        fi

        # Metro Interstate (~1MB)
        if [ -z "${METRO_PATH}" ]; then
            info "Downloading Metro Interstate Traffic Volume..."
            kaggle datasets download -d anshtanwar/metro-interstate-traffic-volume \
                -f Metro_Interstate_Traffic_Volume.csv \
                -p "${DATA_DIR}" --quiet || warn "Metro download failed"
            [ -f "${DATA_DIR}/Metro_Interstate_Traffic_Volume.csv" ] && \
                METRO_PATH="${DATA_DIR}/Metro_Interstate_Traffic_Volume.csv"
        fi

        # Uber Movement
        if [ -z "${UBER_PATH}" ]; then
            info "Downloading Uber Movement data..."
            kaggle datasets download -d ishandutta/uber-travel-movement-data-2-billion-trips \
                -p "${DATA_DIR}" --quiet || warn "Uber download failed"
            # Unzip if needed
            if [ -f "${DATA_DIR}/*.zip" ]; then
                unzip -q "${DATA_DIR}/*.zip" -d "${DATA_DIR}/" 2>/dev/null || true
            fi
            UBER_CSV=$(find "${DATA_DIR}" -name "uber-raw-data*.csv" | head -1)
            [ -n "${UBER_CSV}" ] && UBER_PATH="${UBER_CSV}"
        fi

        # Unisys
        if [ -z "${UNISYS_PATH}" ]; then
            info "Downloading Unisys weather data..."
            kaggle datasets download -d rednivrug/unisys \
                -p "${DATA_DIR}" --quiet || warn "Unisys download failed"
            if [ -f "${DATA_DIR}/unisys.zip" ]; then
                unzip -q "${DATA_DIR}/unisys.zip" -d "${DATA_DIR}/" 2>/dev/null || true
            fi
            UNISYS_CSV=$(find "${DATA_DIR}" -name "*.csv" \
                | grep -i "unisys\|weather\|climate" | head -1)
            [ -n "${UNISYS_CSV}" ] && UNISYS_PATH="${UNISYS_CSV}"
        fi
    fi
else
    log "${BOLD}[STEP 1] Skipping download (--skip-download)${NC}"
fi

# Auto-discover files in DATA_DIR if paths still empty
[ -z "${TAXI_PATH}" ]   && TAXI_PATH=$(find "${DATA_DIR}"   -name "yellow_tripdata*.csv"                | head -1)
[ -z "${METRO_PATH}" ]  && METRO_PATH=$(find "${DATA_DIR}"  -name "Metro_Interstate*.csv"               | head -1)
[ -z "${UBER_PATH}" ]   && UBER_PATH=$(find "${DATA_DIR}"   -name "uber-raw-data*.csv"                  | head -1)
[ -z "${UNISYS_PATH}" ] && UNISYS_PATH=$(find "${DATA_DIR}" -name "*.csv" | grep -i "weather\|unisys"  | head -1)

log ""
log "  Detected datasets:"
log "  NYC Taxi  : ${TAXI_PATH:-'(none — will use synthetic)'}"
log "  Metro I-94: ${METRO_PATH:-'(none — will use synthetic)'}"
log "  Uber      : ${UBER_PATH:-'(none — will use synthetic)'}"
log "  Unisys    : ${UNISYS_PATH:-'(none — will use synthetic)'}"
log ""

# ══════════════════════════════════════════════════════════════════════════════
#  STEP 2 — Convert and merge datasets
# ══════════════════════════════════════════════════════════════════════════════

log "${BOLD}[STEP 2] Converting datasets to unified schema${NC}"

CONVERT_CMD="python3 /opt/data/convert_kaggle.py \
    --out ${DATA_DIR}/transport_raw.csv \
    --min-rows ${MIN_ROWS}"

[ -n "${TAXI_PATH}" ]   && CONVERT_CMD="${CONVERT_CMD} --taxi   ${TAXI_PATH}"
[ -n "${METRO_PATH}" ]  && CONVERT_CMD="${CONVERT_CMD} --metro  ${METRO_PATH}"
[ -n "${UBER_PATH}" ]   && CONVERT_CMD="${CONVERT_CMD} --uber   ${UBER_PATH}"
[ -n "${UNISYS_PATH}" ] && CONVERT_CMD="${CONVERT_CMD} --unisys ${UNISYS_PATH}"

eval ${CONVERT_CMD}

TOTAL_ROWS=$(wc -l < "${DATA_DIR}/transport_raw.csv")
TOTAL_ROWS=$((TOTAL_ROWS - 1))  # subtract header
ok "Conversion complete: ${TOTAL_ROWS} rows → ${DATA_DIR}/transport_raw.csv"

# ══════════════════════════════════════════════════════════════════════════════
#  STEP 3 — Data profiling
# ══════════════════════════════════════════════════════════════════════════════

log ""
log "${BOLD}[STEP 3] Data quality profiling${NC}"
python3 /opt/data/data_profiler.py \
    --input   "${DATA_DIR}/transport_raw.csv" \
    --out-dir "${RESULTS_DIR}"

ok "Profile written to ${RESULTS_DIR}/data_profile.txt"
ok "Charts written to  ${RESULTS_DIR}/data_profile.png"

if [ "${PROFILE_ONLY}" = true ]; then
    log ""
    warn "--profile-only flag set. Stopping before pipeline."
    log "  Run /opt/scripts/run_pipeline.sh to continue."
    exit 0
fi

# ══════════════════════════════════════════════════════════════════════════════
#  STEP 4 — Upload to HDFS and run pipeline
# ══════════════════════════════════════════════════════════════════════════════

log ""
log "${BOLD}[STEP 4] Loading into HDFS and running MapReduce pipeline${NC}"
/opt/scripts/run_pipeline.sh

log ""
ok "Full ingestion pipeline complete!"
log "  Results in ${RESULTS_DIR}/"
ls -lh "${RESULTS_DIR}/" | tail -15
