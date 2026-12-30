#!/bin/bash
# cirrus_access_check.sh — does this machine have what the cirrus scripts need?
# Checks each prerequisite of cirrus_watch.sh / cirrus_healthcheck.sh for prod
# (default) or dev and prints PASS / WARN / FAIL with the fix. Run it once on a
# new machine, and whenever a watch tick says something is unreachable.
#
# Read-only: TCP probes, HTTPS GETs, SELECTs, `kubectl auth can-i`, `ssh true`.
# A kubectl call may open a browser for the OIDC login; that is expected.
# Setup steps: docs/CIRRUS_ACCESS.md. Exit: 0 / 1 warn / 2 fail.
#
# Usage:
#   scripts/cirrus_access_check.sh [--env prod|dev] [--context CTX] [--no-hosts] [--no-color]

set -uo pipefail

_LIBDIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib"
# shellcheck source=lib/cirrus_common.sh
source "${_LIBDIR}/cirrus_common.sh"

CHECK_HOSTS="${WATCH_HOSTS:-1}"
while [[ $# -gt 0 ]]; do
    if handle_common_arg "$@"; then shift "$_CONSUMED"; continue; fi
    case "$1" in
        --no-hosts) CHECK_HOSTS=0; shift;;
        *) echo "Unknown option: $1" >&2; exit 2;;
    esac
done
setup_colors
build_kctl
DOC='docs/CIRRUS_ACCESS.md'
DBHOST="${WATCH_DB_HOST-$DEFAULT_WATCH_DB_HOST}"

say "${BOLD}cirrus access check — env ${SAM_ENV} (namespace ${NAMESPACE})${NC}"

section "Tools"
for c in kubectl curl python3 gh ssh; do
    if command -v "$c" >/dev/null 2>&1; then pass "$c"; else fail "$c not found in PATH"; fi
done
if command -v kubectl-oidc_login >/dev/null 2>&1; then pass "kubectl oidc-login plugin"
else warn "kubectl oidc-login plugin missing (brew install int128/kubelogin/kubelogin); nwc1 signs in with OIDC"; fi
if [[ -n "$DBHOST" ]]; then
    if MYSQL_BIN=$(find_mysql); then pass "mysql client ($MYSQL_BIN)"
    else fail "no mysql client: brew install mysql-client (the scripts find Homebrew's copy without PATH changes)"; fi
fi

section "Network"
VPN_HOST="${DBHOST:-${VPN_PROBE%:*}}"; VPN_PORT=3306; [[ -z "$DBHOST" ]] && VPN_PORT="${VPN_PROBE##*:}"
if python3 -c "import socket; socket.create_connection(('$VPN_HOST',$VPN_PORT),4).close()" 2>/dev/null; then
    pass "VPN: $VPN_HOST:$VPN_PORT reachable"; VPN_UP=1
else
    fail "VPN: $VPN_HOST:$VPN_PORT unreachable in 4s; connect the UCAR VPN"; VPN_UP=0
fi
for h in "${INGRESS_HOSTS[@]}"; do
    code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "https://${h}${HEALTH_PATH}" || true)
    if [[ "$code" == 200 ]]; then pass "https://${h}${HEALTH_PATH} 200"
    else fail "https://${h}${HEALTH_PATH} answered ${code:-nothing} (a release problem, not access)"; fi
done

section "Production database (read-only)"
if [[ -z "$DBHOST" ]]; then
    info "env $SAM_ENV has no MySQL DB host; the watch makes no DB read here"
elif [[ "$VPN_UP" -eq 0 ]]; then
    warn "skipped: VPN down"
else
    build_mysql "$DBHOST"
    if [[ ${#MYSQL[@]} -eq 0 ]]; then
        fail "skipped: no mysql client"
    elif [[ -z "$MYSQL_CRED_SOURCE" ]]; then
        fail "no credential: add ~/.my.cnf for hpc-reader, or PROD_SAM_DB_USERNAME/_PASSWORD to .env ($DOC)"
    elif ! WHO=$("${MYSQL[@]}" -N -e "SELECT CURRENT_USER()" 2>&1); then
        fail "login failed with ${MYSQL_CRED_SOURCE}: ${WHO##*ERROR}"
    else
        GRANTS=$("${MYSQL[@]}" -N -e "SHOW GRANTS" 2>/dev/null)
        # Anything past SELECT / SHOW VIEW / USAGE can change the production DB.
        WRITE=$(sed -E 's/ ON .*//; s/^GRANT //' <<<"$GRANTS" | tr ',' '\n' | sed 's/^ *//' \
                | grep -vxE 'SELECT|SHOW VIEW|USAGE' || true)
        if [[ -n "$WRITE" ]]; then
            fail "credential ${WHO} (from ${MYSQL_CRED_SOURCE}) can write: $(tr '\n' ' ' <<<"$WRITE"); the watch needs the read-only hpc-reader"
        else
            pass "logged in as ${WHO} via ${MYSQL_CRED_SOURCE}, read-only"
        fi
        if "${MYSQL[@]}" sam -N -e "SELECT 1 FROM xras_action_log LIMIT 1" >/dev/null 2>&1; then
            pass "can read sam.xras_action_log"
        else
            fail "cannot read sam.xras_action_log"
        fi
    fi
fi

section "Kubernetes (nwc1)"
CTX="${CONTEXT:-$(kubectl config current-context 2>/dev/null || true)}"
if [[ -z "$CTX" ]]; then
    fail "no kubectl context: ask the CIRRUS admins for the nwc1 kubeconfig and $NAMESPACE access ($DOC)"
elif ! kubectl config get-contexts -o name 2>/dev/null | grep -qx "$CTX"; then
    fail "context '$CTX' is not in your kubeconfig"
else
    pass "context $CTX"
    [[ "$CTX" == *nwc1* ]] || warn "context '$CTX' does not look like nwc1; pass --context nwc1"
    KC=(kubectl --context "$CTX" --request-timeout=15s)
    for what in "get pods" "get pods --subresource=log" "list cronjobs.batch" "list jobs.batch" "get deployments.apps"; do
        # shellcheck disable=SC2086
        ans=$("${KC[@]}" auth can-i $what -n "$NAMESPACE" 2>&1 | tail -1)
        if [[ "$ans" == yes ]]; then pass "can $what in $NAMESPACE"
        else fail "cannot $what in $NAMESPACE (${ans}); ask the CIRRUS admins for read access"; fi
    done
    if "${KC[@]}" top pods -n "$NAMESPACE" >/dev/null 2>&1; then pass "kubectl top (pod CPU)"
    else warn "kubectl top refused; the watch's podcpu: reads n/a"; fi
fi

section "GLADE hosts (optional)"
if [[ "$CHECK_HOSTS" == 0 ]]; then
    info "skipped (--no-hosts)"
else
    ANY=0
    for h in $NHD_HOSTS; do
        if ssh -o BatchMode=yes -o ConnectTimeout=5 "$h" true 2>/dev/null; then pass "ssh $h (non-interactive)"; ANY=1
        else info "ssh $h needs a prompt or is unreachable"; fi
    done
    [[ "$ANY" == 1 ]] || warn "no non-interactive ssh to $NHD_HOSTS; the watch prints hosts: OFFLINE ($DOC)"
fi

section "GitHub and the CIRRUS pin"
if gh auth status >/dev/null 2>&1; then pass "gh signed in"
else fail "gh is not signed in: gh auth login"; fi
PIN_BRANCH=cirrus; [[ "$SAM_ENV" == dev ]] && PIN_BRANCH=cirrus-dev
if PIN=$(gh api "repos/benkirk/sam-queries/commits/${PIN_BRANCH}" --jq '.commit.message | split("\n")[0]' 2>/dev/null); then
    pass "${PIN_BRANCH} pin: ${PIN%% \[*}"
else
    fail "cannot read the ${PIN_BRANCH} branch with gh"
fi

STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/sam-watch"
info "watch state: $STATE_DIR ($( [[ -d "$STATE_DIR" ]] && echo present || echo 'created on the first tick'))"
echo
verdict_exit
