#!/bin/bash
# POST each quota-reconcile <R>.<key>.latest.json report SAMuel has not yet received to
# STATUS_API_URL/api/v1/status/quota-reconcile, where the storage drift task reads it.
# Credentials: env.quota-upload, a symlink to env.collectors; quota-reconcile stays
# credential-free. A report is marked sent only on a 2xx, so a failure retries next run.
# Usage: quota-upload.sh [--dry-run]
OUT="${NHD_STATE:-.}/quota-reconcile"
SENT="${NHD_STATE:-.}/quota-upload"
dry=0
for a in "$@"; do
    case "${a}" in
        --dry-run) dry=1 ;;
        *) echo "ERROR: quota-upload takes only --dry-run; refusing '${a}'" >&2; exit 2 ;;
    esac
done
(( dry )) || [[ -n "${STATUS_API_URL}" && -n "${STATUS_API_KEY}" ]] \
    || { echo "ERROR: STATUS_API_URL/STATUS_API_KEY unset (lanes/<lane>/env.quota-upload)" >&2; exit 2; }
mkdir -p "${SENT}" || exit 2

rc=0
for latest in "${OUT}"/*.latest.json; do
    [[ -e "${latest}" ]] || { echo "no reports in ${OUT}"; break; }
    tag=$(basename "${latest}" .latest.json)
    report=$(readlink "${latest}")
    if [[ "$(cat "${SENT}/${tag}" 2>/dev/null)" == "${report}" ]]; then
        echo "${tag}: ${report} already uploaded"; continue
    fi
    if (( dry )); then
        echo "${tag}: would upload ${report}"; continue
    fi
    if timeout 2m python3 - "${latest}" <<'PY'
import json, os, sys
sys.path.insert(0, '/code/collectors/lib')
from api_client import SAMAPIClient
report = json.load(open(sys.argv[1]))
client = SAMAPIClient(os.environ['STATUS_API_URL'], os.environ.get('STATUS_API_USER', 'collector'),
                      os.environ['STATUS_API_KEY'], timeout=120)
r = client.post_status('quota-reconcile', report)
print('quota_report_id=%s created=%s' % (r.get('quota_report_id'), r.get('created')))
PY
    then
        echo "${report}" > "${SENT}/${tag}"; echo "${tag}: uploaded ${report}"
    else
        rc=2; echo "${tag}: upload of ${report} failed; retried next run"
    fi
done
exit ${rc}
