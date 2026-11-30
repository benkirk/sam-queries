#!/bin/bash
# PBS accounting logs -> job_history DB (hpc-usage-queries jobhist-sync).
# Usage: jobhist-sync.sh rapid|daily|weekly [extra jobhist-sync args, e.g. --dry-run]
case "${NCAR_HOST}" in
    casper)  log_path=/ssg/pbs/casper/accounting ;;
    derecho) log_path=/ncar/pbs/accounting ;;
    *) echo "ERROR: unhandled NCAR_HOST=${NCAR_HOST}" >&2; exit 2 ;;
esac
mode="${1:-rapid}"; shift
case "${mode}" in
    rapid)  sync_args=(--verbose --today --incremental) limit=2m ;;
    daily)  sync_args=(--last 2d --upsert) limit=30m ;;
    weekly) sync_args=(--last 14d --upsert) limit=30m ;;
    *) echo "ERROR: mode must be rapid|daily|weekly, not '${mode}'" >&2; exit 2 ;;
esac
[[ -d "${log_path}" ]] || { echo "ERROR: ${log_path} not visible in the container" >&2; exit 2; }
# A stalled DB primary hangs inserts with no error (2026-11-30), and a hung rapid run holds the
# tick lock, skipping every collector run. Normal: rapid 2-4 s, weekly under 1 min. Timeout: exit 124.
TIMEFORMAT='(%3R seconds elapsed)'
time timeout --kill-after=30s "${limit}" jobhist-sync -m "${NCAR_HOST}" -l "${log_path}" "${sync_args[@]}" "$@"
