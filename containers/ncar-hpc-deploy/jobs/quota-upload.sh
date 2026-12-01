#!/bin/bash
# POST each quota-reconcile <R>.<key>.latest.json report SAMuel has not yet received to
# STATUS_API_URL/api/v1/status/quota-reconcile, where the storage drift task reads it.
# Credentials: env.quota-upload, a symlink to env.collectors; quota-reconcile stays
# credential-free. A report is marked sent only on a 2xx, so a failure retries next run;
# one rewritten since its mark (a same-day rerun) is sent again and replaces SAMuel's copy.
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
shopt -s nullglob
reports=("${OUT}"/*.latest.json)
(( ${#reports[@]} )) || echo "no reports in ${OUT}"
for latest in "${reports[@]}"; do
    tag=$(basename "${latest}" .latest.json)
    report=$(readlink "${latest}")
    [[ -e "${latest}" ]] || { echo "${tag}: ${report} is gone (pruned); skipping"; continue; }
    # The mark names the report sent; a rerun rewrites the same dated file, so newer = re-send.
    if [[ "$(cat "${SENT}/${tag}" 2>/dev/null)" == "${report}" && ! "${latest}" -nt "${SENT}/${tag}" ]]; then
        echo "${tag}: ${report} already uploaded"; continue
    fi
    if (( dry )); then
        echo "${tag}: would upload ${report}"; continue
    fi
    timeout 2m python3 - "${latest}" <<'PY'
import json, os, sys
sys.path.insert(0, '/code/collectors/lib')
from api_client import SAMAPIClient
report = json.load(open(sys.argv[1]))
if not report.get('source_key'):
    sys.exit(3)                     # written before the upload job; SAMuel would refuse it
client = SAMAPIClient(os.environ['STATUS_API_URL'], os.environ.get('STATUS_API_USER', 'collector'),
                      os.environ['STATUS_API_KEY'], timeout=120)
r = client.post_status('quota-reconcile', report)
print('quota_report_id=%s created=%s' % (r.get('quota_report_id'), r.get('created')))
PY
    s=$?
    if (( s == 0 )); then
        echo "${report}" > "${SENT}/${tag}"; echo "${tag}: uploaded ${report}"
    elif (( s == 3 )); then
        echo "${tag}: ${report} predates the upload job (no source_key); not sent"
    else
        rc=2; echo "${tag}: upload of ${report} failed; retried next run"
    fi
done
exit ${rc}
