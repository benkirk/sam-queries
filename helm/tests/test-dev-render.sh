#!/usr/bin/env bash
# Render assertions for the samuel-dev overlay (values.yaml + values-dev.yaml).
#
# Asserts, per manifest (-s), that dev is:
#   1. authenticated (production config, OIDC, no auth bypass)
#   2. mute (mail off or redirected; Jira off) and on XRAS's demo instance
#      (both XRAS levers on, dispatch live, the key from the dev OpenBao path;
#      never the production base URL or key path)
#   3. on its own data (sam_dev / system_status_dev on BOTH manifests, its own
#      OpenBao paths, its own API key)
#   4. disjoint from prod (no shared object name, label, host or TLS secret)
# then proves each check can fail by re-rendering with one prod value at a time.
#
# Usage:
#   bash helm/tests/test-dev-render.sh
#
# Exit codes:
#   0  all assertions passed
#   1  one or more assertions failed (specific failure logged to stderr)
#
# Requires: helm v3+ in PATH.

set -euo pipefail

# shellcheck source=lib/assert.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/assert.sh"

DEV_HOST="samuel-dev.k8s.ucar.edu"
DEV_URL="https://${DEV_HOST}"
OVERLAY="$CHART_DIR/values-dev.yaml"

prod_hash=$(grep -E '^[[:space:]]+API_KEYS_COLLECTOR:' "$CHART_DIR/values.yaml" | sed 's/.*: *//' | tr -d '"')
[[ -n "$prod_hash" ]] || { red "FATAL: could not read API_KEYS_COLLECTOR out of values.yaml"; exit 1; }

# env_value <manifest> <NAME>: the literal `value:` of one env entry ("" if absent).
env_value() {
  awk -v k="$2" '$1=="-" && $2=="name:" && $3==k { getline; if ($1=="value:") { gsub(/"/, "", $2); print $2 }; exit }' <<<"$1"
}
# env_names <manifest> <regex>: sorted env names matching the regex.
env_names() {
  grep -E "^[[:space:]]+- name: ${2}" <<<"$1" | sed -E 's/.*name: //' | sort -u
}
# env_value_names <manifest> <regex>: like env_names, literal `value:` entries only.
env_value_names() {
  awk -v re="^${2}" '$1=="-" && $2=="name:" && $3 ~ re { n=$3; getline; if ($1=="value:") print n }' <<<"$1" | sort -u
}
# objects <manifest>: one "Kind name" per rendered object.
objects() {
  awk '/^kind:/ { kind=$2 } /^  name:/ && kind { print kind, $2; kind="" }' <<<"$1" | sort
}
same_on_both() {   # <deploy> <cron> <NAME> <expected|"">: present on both with one value
  local d c
  d=$(env_value "$1" "$3"); c=$(env_value "$2" "$3")
  [[ -n "$d" && "$d" == "$c" ]] || { red "FAIL: $3 must render identically on both manifests (deploy='$d' cron='$c')"; return 1; }
  [[ -z "$4" || "$d" == "$4" ]] || { red "FAIL: $3 must be '$4' on dev, got '$d'"; return 1; }
}

# Every assertion below is a plain command under `set -e`, so the first failure
# ends the calling (sub)shell non-zero. Do not wrap a call in `if`/`!`/`||`:
# that context switches errexit off for the whole body.
check_dev() {
  local whole deploy cron netpol prod
  whole=$(render dev "$@")
  deploy=$(render dev -s templates/deployment.yaml "$@")
  cron=$(render dev -s templates/cronjob-tasks.yaml "$@")
  netpol=$(render dev -s templates/redis-networkpolicy.yaml "$@")
  prod=$(render prod)

  # --- 1. authenticated ------------------------------------------------------
  [[ "$(env_value "$deploy" FLASK_CONFIG)" == "production" ]] || { red "FAIL: FLASK_CONFIG must be production (the auth interlock)"; return 1; }
  [[ "$(env_value "$deploy" AUTH_PROVIDER)" == "oidc" ]] || { red "FAIL: AUTH_PROVIDER must be oidc"; return 1; }
  [[ "$(env_value "$deploy" DISABLE_AUTH)" == "0" ]] || { red "FAIL: DISABLE_AUTH must be 0 on a routable host"; return 1; }
  # The anonymous account-creation form is live on dev (its test bed) and dark in prod.
  [[ "$(env_value "$deploy" ACCOUNT_REGISTRATION_ENABLED)" == "1" ]] || { red "FAIL: ACCOUNT_REGISTRATION_ENABLED must be 1 on dev"; return 1; }
  # The invitation workflows (tab, invite links, event pages) are live on dev as in prod.
  [[ "$(env_value "$deploy" ACCOUNT_INVITATIONS_ENABLED)" == "1" ]] || { red "FAIL: ACCOUNT_INVITATIONS_ENABLED must be 1 on dev"; return 1; }
  # The /dev/gallery component gallery is live on dev and dark in prod.
  [[ "$(env_value "$deploy" COMPONENT_GALLERY_ENABLED)" == "1" ]] || { red "FAIL: COMPONENT_GALLERY_ENABLED must be 1 on dev"; return 1; }
  # The signed-in preview of /register runs under a low site-wide POST ceiling.
  grep -A1 'name: RATELIMIT_REGISTER_GLOBAL' <<<"$deploy" | grep -q 'value: "5 per hour; 20 per day"' \
    || { red "FAIL: dev must pin RATELIMIT_REGISTER_GLOBAL low for the registration preview"; return 1; }
  assert_not_contains "$deploy" "name: OIDC_REDIRECT_URI" "OIDC_REDIRECT_URI must stay unset so the callback follows the request host"
  assert_not_contains "$whole" "auth/oidc/callback" "no hard-coded OIDC callback URL"

  # --- 2. mute ---------------------------------------------------------------
  local m
  for m in "$deploy" "$cron"; do
    if [[ "$(env_value "$m" NOTIFY_ENABLED)" != "0" && -z "$(env_value "$m" NOTIFY_REDIRECT_TO)" ]]; then
      red "FAIL: mail must be off (NOTIFY_ENABLED=0) or redirected (NOTIFY_REDIRECT_TO) on both manifests"; return 1
    fi
  done
  assert_not_contains "$whole" "sam.hpc.ucar.edu" "dev must not mail links to the production host"
  # XRAS: the invariant is the target, not the levers. Dev runs both directions
  # live against XRAS's demo instance; production XRAS is never a legal target.
  local xras_base
  xras_base=$(env_value "$deploy" XRAS_API_BASE)
  same_on_both "$deploy" "$cron" XRAS_API_BASE ""
  [[ -n "$xras_base" && "$xras_base" != "$(env_value "$prod" XRAS_API_BASE)" ]] || { red "FAIL: dev must not point at production XRAS (XRAS_API_BASE='$xras_base')"; return 1; }
  grep -q 'api.xras.org' <<<"$xras_base" && { red "FAIL: dev XRAS_API_BASE must not name api.xras.org"; return 1; }
  local admin_url
  admin_url=$(env_value "$deploy" XRAS_ADMIN_URL)
  [[ -n "$admin_url" ]] || { red "FAIL: dev must set XRAS_ADMIN_URL (unset, the code defaults to admin-ncar)"; return 1; }
  grep -q 'admin-ncar' <<<"$admin_url" && { red "FAIL: dev XRAS_ADMIN_URL must not name admin-ncar (operator links land on the demo)"; return 1; }
  same_on_both "$deploy" "$cron" XRAS_OUTGOING_ENABLED "1"
  [[ "$(env_value "$deploy" XRAS_WRITE_ENABLED)" == "1" ]] || { red "FAIL: XRAS_WRITE_ENABLED must be 1 on dev (the demo instance is the write test bed)"; return 1; }
  [[ "$(env_value "$deploy" XRAS_RENAME_ENABLED)" == "1" ]] || { red "FAIL: XRAS_RENAME_ENABLED must be 1 on dev (the after-reply rename's test bed)"; return 1; }
  [[ "$(env_value "$deploy" XRAS_AUTO_ACTIVATE)" == "1" ]] || { red "FAIL: XRAS_AUTO_ACTIVATE must be 1 on dev (phase B's test bed)"; return 1; }
  [[ "$(env_value "$deploy" XRAS_SUBMIT_ENABLED)" == "1" ]] || { red "FAIL: XRAS_SUBMIT_ENABLED must be 1 on dev (My Requests files to the demo)"; return 1; }
  [[ -z "$(env_value "$cron" XRAS_SUBMIT_ENABLED)" ]] || { red "FAIL: the dev CronJob must never carry XRAS_SUBMIT_ENABLED (webapp only)"; return 1; }
  [[ "$(env_value "$deploy" XRAS_SUBMIT_ANONYMOUS_ENABLED)" == "1" ]] || { red "FAIL: XRAS_SUBMIT_ANONYMOUS_ENABLED must be 1 on dev (a visitor's New files to the demo)"; return 1; }
  [[ "$(env_value "$cron" XRAS_SUBMIT_ANONYMOUS_ENABLED)" == "1" ]] || { red "FAIL: dev tasks must carry XRAS_SUBMIT_ANONYMOUS_ENABLED=1 (the reconcile's placeholder merge)"; return 1; }
  [[ "$(env_value "$deploy" ACCOUNT_REGISTRATION_LOGIN_REQUIRED)" == "0" ]] || { red "FAIL: dev opens /register to visitors (ACCOUNT_REGISTRATION_LOGIN_REQUIRED=0)"; return 1; }
  [[ "$(env_value "$deploy" ALLOCATION_REQUEST_LOGIN_REQUIRED)" == "0" ]] || { red "FAIL: dev opens /request to visitors (ALLOCATION_REQUEST_LOGIN_REQUIRED=0)"; return 1; }
  # xras_rename's lever reaches the task pod through dev's tasks.env alone.
  [[ "$(env_value "$cron" XRAS_WRITE_ENABLED)" == "1" ]] || { red "FAIL: dev tasks must carry XRAS_WRITE_ENABLED=1 (xras_rename's test bed)"; return 1; }
  [[ "$(env_value "$deploy" XRAS_ACTIONS_CAPTURE_ONLY)" == "0" ]] || { red "FAIL: XRAS_ACTIONS_CAPTURE_ONLY must be 0 on dev (demo posts dispatch)"; return 1; }
  assert_contains "$deploy" "name: XRAS_API_KEY" "webapp holds the dev XRAS key"
  assert_contains "$cron"   "name: XRAS_API_KEY" "the sweep holds the dev XRAS key"
  assert_contains "$whole" "key: csg/xras-dev-api-key" "the XRAS key comes from the dev OpenBao path"
  assert_not_contains "$whole" "key: csg/xras-api-key" "dev must never sync the production XRAS key path"
  same_on_both "$deploy" "$cron" JIRA_ENABLED "0"
  [[ "$(env_value "$deploy" JIRA_WRITE_ENABLED)" == "0" ]] || { red "FAIL: JIRA_WRITE_ENABLED must be 0 on dev"; return 1; }
  [[ -z "$(env_value "$deploy" TICKET_PROVIDER)" ]] || { red "FAIL: dev must file no API ticket (TICKET_PROVIDER empty)"; return 1; }
  # xras_request_tickets files end to end on dev through dry-run alone: no Jira write lever.
  [[ "$(env_value "$cron" TICKET_PROVIDER)" == "dry-run" ]] || { red "FAIL: dev tasks must file through TICKET_PROVIDER=dry-run"; return 1; }
  [[ "$(env_value "$cron" JIRA_WRITE_ENABLED)" == "0" ]] || { red "FAIL: dev tasks must override prod's JIRA_WRITE_ENABLED to 0"; return 1; }
  [[ -z "$(env_value "$cron" SAM_TASKS_XRAS_TICKETS_SINCE)" ]] || { red "FAIL: dev tasks carry no ticket floor"; return 1; }
  [[ -z "$(env_value "$deploy" SAM_TASKS_XRAS_TICKETS_SINCE)" ]] || { red "FAIL: dev's 422 reads no ticket floor"; return 1; }
  same_on_both "$deploy" "$cron" XRAS_REQUEST_TICKETS_ENABLED "1"
  same_on_both "$deploy" "$cron" SAM_TASKS_STORAGE_FACILITIES ""
  assert_not_contains "$whole" "name: JIRA_TOKEN" "dev must not hold the Jira token"
  assert_not_contains "$whole" "jira-credentials" "dev must not sync the Jira token from OpenBao"

  # --- 3. its own data -------------------------------------------------------
  local dev_hash
  dev_hash=$(env_value "$deploy" API_KEYS_COLLECTOR)
  [[ -n "$dev_hash" ]] || { red "FAIL: dev needs its own API_KEYS_COLLECTOR"; return 1; }
  [[ "$dev_hash" != "$prod_hash" ]] || { red "FAIL: dev must not accept the production collector key"; return 1; }
  same_on_both "$deploy" "$cron" SAM_API_BASE "$DEV_URL"

  local switch
  same_on_both "$deploy" "$cron" SAM_TASKS_DISABLED ""
  switch=$(env_value "$cron" SAM_TASKS_DISABLED)
  local t
  for t in expiration_notices xras_notices; do
    grep -q "$t" <<<"$switch" || { red "FAIL: $t (mails PIs) must be in SAM_TASKS_DISABLED on dev"; return 1; }
  done
  # The sweep and XRAS_OUTGOING_ENABLED (pinned to 1 above) are one decision.
  grep -q xras_sweep <<<"$switch" && { red "FAIL: xras_sweep must run while XRAS_OUTGOING_ENABLED is on"; return 1; }

  # Load-test target: the three traffic tiers are raised, the login tier is not.
  [[ -n "$(env_value "$deploy" RATELIMIT_M2M)" ]] || { red "FAIL: dev must raise RATELIMIT_M2M (load-test target)"; return 1; }
  [[ "$(env_value "$deploy" RATELIMIT_AUTHED)" == "$(env_value "$deploy" RATELIMIT_M2M)" ]] || { red "FAIL: RATELIMIT_AUTHED and RATELIMIT_M2M must be raised together"; return 1; }
  assert_not_contains "$deploy" "name: RATELIMIT_AUTH_LOGIN" "the login tier stays at the prod default on dev"

  assert_contains "$deploy" "replicas: 1" "dev runs one replica"
  assert_not_contains "$whole" "kind: PodDisruptionBudget" "a PDB with minAvailable 1 on 1 replica blocks node drains"

  local k
  for k in SAM_DB_DRIVER SAM_DB_SERVER SAM_DB_PORT SAM_DB_NAME SAM_DB_REQUIRE_SSL STATUS_DB_DRIVER STATUS_DB_SERVER STATUS_DB_NAME; do
    same_on_both "$deploy" "$cron" "$k" ""
  done
  same_on_both "$deploy" "$cron" SAM_DB_NAME "sam_dev"
  same_on_both "$deploy" "$cron" SAM_DB_DRIVER "postgresql"
  same_on_both "$deploy" "$cron" STATUS_DB_NAME "system_status_dev"
  # Set-equality catches a future key the CronJob's exclusion list swallows.
  local d_keys c_keys
  d_keys=$(env_names "$deploy" '(SAM_DB|STATUS_DB)_'); c_keys=$(env_names "$cron" '(SAM_DB|STATUS_DB)_')
  [[ "$d_keys" == "$c_keys" ]] || { red "FAIL: SAM_DB_*/STATUS_DB_* differ between manifests:"; diff <(echo "$d_keys") <(echo "$c_keys") >&2 || true; return 1; }

  assert_contains "$deploy" "name: samuel-dev-sam-db-credentials" "webapp reads the dev SAM credentials Secret"
  assert_contains "$cron"   "name: samuel-dev-sam-db-credentials" "tasks read the dev SAM credentials Secret"
  assert_contains "$whole" "key: csg/sam-dev-pg"   "SAM credentials come from csg/sam-dev-pg"
  assert_contains "$whole" "key: csg/sam-dev-oidc" "OIDC credentials come from csg/sam-dev-oidc"
  assert_contains "$whole" "key: csg/jh-api-token" "the JupyterHub token is inherited from prod by decision"
  assert_contains "$whole" "key: csg/sam-turnstile" "the Turnstile widget is shared with prod by decision (one widget, three hostnames)"
  assert_contains "$deploy" "name: samuel-dev-human-check-credentials" "webapp reads the human-check keys Secret"
  [[ "$(env_value "$deploy" HUMAN_CHECK_PROVIDER)" == "turnstile" ]] || { red "FAIL: dev must run the real human check"; return 1; }
  assert_not_contains "$whole" "csg/sam-writeuser" "dev must never sync the production SAM write credential"
  assert_not_contains "$whole" "csg/sam-oidc"      "dev must never sync the production OIDC registration"

  assert_contains "$deploy" "redis://samuel-dev-redis." "webapp uses the dev Redis"
  assert_contains "$cron"   "redis://samuel-dev-redis." "tasks use the dev Redis"
  assert_contains "$netpol" "name: samuel-dev-redis-allow-webapp" "dev Redis has its own NetworkPolicy"
  assert_contains "$netpol" "app: samuel-dev-tasks" "the dev task pods reach the dev Redis"
  grep -qE '^[[:space:]]+app: samuel-dev$' <<<"$netpol" || { red "FAIL: the dev webapp pods reach the dev Redis"; return 1; }

  # Deployment, CronJob and the log archiver: one pinned image, three consumers.
  local refs
  refs=$(grep -E '^[[:space:]]+image: ghcr\.io/.*/samuel:' <<<"$whole" | sed 's/^ *//' | sort | uniq -c | awk '{print $1}')
  [[ "$refs" == "3" ]] || { red "FAIL: expected 3 refs to one samuel image in the dev render, got: $refs"; return 1; }
  if grep -qE '^[[:space:]]*image:' "$OVERLAY"; then
    red "FAIL: values-dev.yaml must not carry an image: line (CI pins values.yaml only)"; return 1
  fi

  # --- 3b. the log archiver: on, read-only, and the one pod holding an API token
  local logs
  logs=$(render dev -s templates/log-archiver.yaml "$@")
  [[ "$(objects "$logs" | tr '\n' ',')" == "Role samuel-dev-logs,RoleBinding samuel-dev-logs,ServiceAccount samuel-dev-logs,StatefulSet samuel-dev-logs," ]] \
    || { red "FAIL: dev must render the archiver's four objects, got: $(objects "$logs" | tr '\n' ',')"; return 1; }
  local rules
  rules=$(awk '/^rules:/ { on=1; next } /^---/ { on=0 } on && NF { gsub(/^ +/, ""); print }' <<<"$logs")
  [[ "$rules" == $'- apiGroups: [""]\nresources: ["pods"]\nverbs: ["get", "list"]\n- apiGroups: [""]\nresources: ["pods/log"]\nverbs: ["get"]' ]] \
    || { red "FAIL: the archiver's Role must grant get,list on pods and get on pods/log, nothing else:"; red "$rules"; return 1; }
  [[ $(grep -c 'automountServiceAccountToken: true' <<<"$whole") -eq 1 ]] || { red "FAIL: exactly one pod may mount a service-account token"; return 1; }
  assert_contains "$logs" "automountServiceAccountToken: true" "the archiver is the pod that mounts the token"
  assert_contains "$logs" 'value: "samuel-dev,samuel-dev-tasks"' "the archiver follows the dev webapp and task pods"
  assert_contains "$logs" "storageClassName: ceph-kubepv" "the archive volume names its storage class"
  assert_contains "$logs" "whenDeleted: Retain" "removing the StatefulSet must keep the archive"
  assert_contains "$logs" "type: OnDelete" "a pin roll must not restart the archiver (it loses the old pod's last lines)"
  assert_contains "$logs" "rollingUpdate: null" "OnDelete must clear the server-defaulted rollingUpdate, or every sync is rejected"
  assert_not_contains "$logs" "secretKeyRef" "the archiver holds no secret"
  assert_not_contains "$deploy$cron$netpol" "samuel-dev-logs" "the webapp, tasks and Redis policy never name the archiver"

  # --- 4. disjoint from prod -------------------------------------------------
  local shared
  shared=$(comm -12 <(objects "$prod") <(objects "$whole"))
  [[ -z "$shared" ]] || { red "FAIL: dev and prod render the same object(s):"; red "$shared"; return 1; }
  local bad
  bad=$(objects "$whole" | awk '$2 !~ /^samuel-dev/' || true)
  [[ -z "$bad" ]] || { red "FAIL: every dev object must be named samuel-dev*:"; red "$bad"; return 1; }
  shared=$(comm -12 <(grep -E '^\s+app: ' <<<"$prod" | sort -u) <(grep -E '^\s+app: ' <<<"$whole" | sort -u))
  [[ -z "$shared" ]] || { red "FAIL: dev and prod share an app label: $shared"; return 1; }
  grep -qE '^[[:space:]]+group: samuel$' <<<"$whole" && { red "FAIL: dev must not carry group: samuel"; return 1; }
  local hosts
  hosts=$(grep -E '^\s+- host: ' <<<"$whole" | sed -E 's/.*host: //' | tr -d '"' | sort -u)
  [[ "$hosts" == "$DEV_HOST" ]] || { red "FAIL: dev ingress hosts must be exactly $DEV_HOST, got: $hosts"; return 1; }
  shared=$(comm -12 <(grep -E '^\s+- host: ' <<<"$prod" | sort -u) <(grep -E '^\s+- host: ' <<<"$whole" | sort -u))
  [[ -z "$shared" ]] || { red "FAIL: dev and prod share an ingress host: $shared"; return 1; }
  shared=$(comm -12 <(grep -E 'secretName: ' <<<"$prod" | sort -u) <(grep -E 'secretName: ' <<<"$whole" | sort -u))
  [[ -z "$shared" ]] || { red "FAIL: dev and prod share a TLS secret: $shared"; return 1; }

  # --- 5. the ingress controller: one Ingress each, Traefik or the nginx stopgap
  # (docs/plans/implemented/TRAEFIK_INGRESS.md, docs/plans/implemented/INGRESS_NGINX_STOPGAP.md);
  # the nginx render keeps the stopgap tested while both envs are on Traefik.
  for env_render in "dev:$whole" "prod:$prod" "prod-nginx:$(render prod --set webapp.ingress.className=nginx-external)"; do
    local env="${env_render%%:*}" rendered="${env_render#*:}" class
    [[ $(grep -c '^kind: Ingress$' <<<"$rendered") -eq 1 ]] || { red "FAIL: $env renders exactly one Ingress (the cutover bridge is gone)"; return 1; }
    class=$(grep -E '^\s+ingressClassName: ' <<<"$rendered" | sed -E 's/.*: //')
    case "$class" in
      traefik-external)
        grep -q 'nginx.ingress.kubernetes.io/' <<<"$rendered" && { red "FAIL: $env on Traefik must carry no nginx.ingress.kubernetes.io/ annotation"; return 1; }
        grep -qE 'router.entrypoints: "websecure"$' <<<"$rendered" || { red "FAIL: $env must bind the router to websecure (no plaintext on :80)"; return 1; }
        ;;
      nginx-external)
        grep -q 'traefik.ingress.kubernetes.io/' <<<"$rendered" && { red "FAIL: $env on nginx must carry no traefik annotation"; return 1; }
        grep -qE 'nginx.ingress.kubernetes.io/proxy-body-size: "16m"$' <<<"$rendered" || { red "FAIL: $env on nginx must lift the 1m body cap to the app's 16m"; return 1; }
        ;;
      *) red "FAIL: $env ingressClassName must be traefik-external or nginx-external, got: $class"; return 1 ;;
    esac
  done
  return 0
}

# --- the positive path -------------------------------------------------------
check_dev

# --- prod proxy: the forward loop stays a no-op for prod ---------------------
prod_cron=$(render prod -s templates/cronjob-tasks.yaml)
prod_keys=$(env_value_names "$prod_cron" '(SAM_DB|STATUS_DB)_' | tr '\n' ' ')
[[ "$prod_keys" == "SAM_DB_DRIVER SAM_DB_REQUIRE_SSL SAM_DB_SERVER STATUS_DB_DRIVER STATUS_DB_SERVER " ]] || {
  red "FAIL: the prod CronJob must carry exactly the five original DB keys, got: $prod_keys"; exit 1; }
[[ "$(env_value "$prod_cron" XRAS_WRITE_ENABLED)" == "1" ]] || {
  red "FAIL: the prod CronJob must carry XRAS_WRITE_ENABLED=1 from tasks.env (xras_rename is armed)"; exit 1; }
prod_deploy=$(render prod -s templates/deployment.yaml)
[[ "$(env_value "$prod_deploy" XRAS_RENAME_ENABLED)" == "1" ]] || {
  red "FAIL: prod must ship the after-reply rename on (XRAS_RENAME_ENABLED=1)"; exit 1; }
[[ "$(env_value "$prod_deploy" XRAS_SUBMIT_ENABLED)" == "1" ]] || {
  red "FAIL: prod files requests from My Requests (XRAS_SUBMIT_ENABLED=1)"; exit 1; }
[[ "$(env_value "$prod_deploy" XRAS_SUBMIT_ACTION_TYPES)" == "all" ]] || {
  red "FAIL: prod files every request type (XRAS_SUBMIT_ACTION_TYPES=all)"; exit 1; }
[[ -z "$(env_value "$prod_cron" XRAS_SUBMIT_ENABLED)" ]] || {
  red "FAIL: the prod CronJob must never carry XRAS_SUBMIT_ENABLED (webapp only)"; exit 1; }
[[ "$(env_value "$prod_deploy" XRAS_SUBMIT_ANONYMOUS_ENABLED)" == "1" ]] || {
  red "FAIL: prod serves the visitor's New at /request (XRAS_SUBMIT_ANONYMOUS_ENABLED=1)"; exit 1; }
[[ "$(env_value "$prod_cron" XRAS_SUBMIT_ANONYMOUS_ENABLED)" == "1" ]] || {
  red "FAIL: prod tasks must carry XRAS_SUBMIT_ANONYMOUS_ENABLED=1 (the reconcile's placeholder merge)"; exit 1; }
[[ "$(env_value "$prod_deploy" ACCOUNT_REGISTRATION_LOGIN_REQUIRED)" != "0" ]] || {
  red "FAIL: prod keeps registration login-gated until Ben opens it (ACCOUNT_REGISTRATION_LOGIN_REQUIRED)"; exit 1; }
[[ "$(env_value "$prod_deploy" ALLOCATION_REQUEST_LOGIN_REQUIRED)" == "0" ]] || {
  red "FAIL: prod serves /request to signed-out visitors (ALLOCATION_REQUEST_LOGIN_REQUIRED=0)"; exit 1; }
[[ "$(env_value "$prod_deploy" HUMAN_CHECK_PROVIDER)" == "turnstile" ]] || {
  red "FAIL: a public /request needs the human check (HUMAN_CHECK_PROVIDER=turnstile)"; exit 1; }
[[ -z "$(env_value_names "$prod_deploy" 'RATELIMIT_(AUTHED|M2M|ANON|AUTH_LOGIN)')" ]] || {
  red "FAIL: prod must not carry a RATELIMIT_ tier override (only the dev overlay raises them)"; exit 1; }
[[ "$(env_value "$prod_deploy" ACCOUNT_REGISTRATION_ENABLED)" == "0" ]] || {
  red "FAIL: the anonymous account-creation form must ship dark in prod (ACCOUNT_REGISTRATION_ENABLED=0)"; exit 1; }
[[ "$(env_value "$prod_deploy" ACCOUNT_INVITATIONS_ENABLED)" == "1" ]] || {
  red "FAIL: prod serves the invitation workflows and event pages (ACCOUNT_INVITATIONS_ENABLED=1)"; exit 1; }
[[ "$(env_value "$prod_deploy" NOTIFY_ACCOUNT_TICKET_TO)" == "help@ucar.edu" ]] || {
  red "FAIL: prod files NUSD's ticket into Jira-by-email (NOTIFY_ACCOUNT_TICKET_TO=help@ucar.edu)"; exit 1; }
[[ -z "$(env_value "$(render dev -s templates/deployment.yaml)" NOTIFY_ACCOUNT_TICKET_TO)" ]] || {
  red "FAIL: dev must never file a Jira ticket (NOTIFY_ACCOUNT_TICKET_TO empty)"; exit 1; }
[[ "$(env_value "$prod_deploy" XRAS_AUTO_ACTIVATE)" == "1" ]] || {
  red "FAIL: prod activates a New on post (XRAS_AUTO_ACTIVATE=1, armed after the dev smoke)"; exit 1; }
[[ "$(env_value "$prod_deploy" XRAS_REQUEST_TICKETS_ENABLED)" == "1" ]] || {
  red "FAIL: prod's 422 names the ticket the armed task files (XRAS_REQUEST_TICKETS_ENABLED=1)"; exit 1; }
[[ "$(env_value "$prod_cron" XRAS_REQUEST_TICKETS_ENABLED)" == "1" ]] || {
  red "FAIL: the 422's promise and the task's lever move together (prod tasks.env)"; exit 1; }
notices_floor=$(env_value "$prod_deploy" SAM_TASKS_XRAS_NOTICES_SINCE)
[[ -n "$notices_floor" && "$notices_floor" == "$(env_value "$prod_cron" SAM_TASKS_XRAS_NOTICES_SINCE)" ]] || {
  red "FAIL: the New's notice and xras_notices must read one cutover floor (SAM_TASKS_XRAS_NOTICES_SINCE)"; exit 1; }
storage_fac=$(env_value "$prod_deploy" SAM_TASKS_STORAGE_FACILITIES)
[[ -n "$storage_fac" && "$storage_fac" == "$(env_value "$prod_cron" SAM_TASKS_STORAGE_FACILITIES)" ]] || {
  red "FAIL: the storage actions API and the ticket task must read one facility lever"; exit 1; }
prod_floor=$(env_value "$prod_deploy" SAM_TASKS_XRAS_TICKETS_SINCE)
[[ -n "$prod_floor" && "$prod_floor" == "$(env_value "$prod_cron" SAM_TASKS_XRAS_TICKETS_SINCE)" ]] || {
  red "FAIL: the 422 and the task must read one floor (SAM_TASKS_XRAS_TICKETS_SINCE in both envs)"; exit 1; }
[[ "$(env_value "$prod_deploy" COMPONENT_GALLERY_ENABLED)" == "0" ]] || {
  red "FAIL: the component gallery must ship dark in prod (COMPONENT_GALLERY_ENABLED=0)"; exit 1; }
[[ "$(env_value "$prod_deploy" HUMAN_CHECK_PROVIDER)" == "turnstile" ]] || {
  red "FAIL: prod must run the Turnstile human check (HUMAN_CHECK_PROVIDER=turnstile)"; exit 1; }
assert_contains "$prod_deploy" "name: HUMAN_CHECK_SECRET_KEY" "prod injects the human-check secret key"
assert_contains "$(render prod -s templates/external_secret.yaml)" "key: csg/sam-turnstile" "prod syncs csg/sam-turnstile"
# The log archiver ships off in prod (Ben's later one-line change) and on local k8s.
prod_whole=$(render prod)
for kind in StatefulSet ServiceAccount Role RoleBinding; do
  assert_not_contains "$prod_whole" "kind: $kind" "prod must not render the log archiver ($kind)"
done
assert_not_contains "$prod_whole" "automountServiceAccountToken: true" "no prod pod mounts a service-account token"
assert_not_contains "$(render local)" "kind: StatefulSet" "local k8s does not render the log archiver"
local_whole=$(render local)
assert_not_contains "$local_whole" "human-check-credentials" "local k8s has no OpenBao: no human-check Secret"
assert_contains "$local_whole" "ingressClassName: nginx" "local k8s uses the plain nginx ingress class"
assert_not_contains "$local_whole" "ingressClassName: nginx-nginx" "the class is one string, not a composed prefix"
assert_not_contains "$local_whole" "router.entrypoints" "local ingress-nginx carries no traefik annotation"
[[ "$(env_value "$(render local -s templates/deployment.yaml)" HUMAN_CHECK_PROVIDER)" == "none" ]] || {
  red "FAIL: local k8s must run with HUMAN_CHECK_PROVIDER=none"; exit 1; }

# --- the negative loop: each prod value must be refused ----------------------
# `set +e` around a `( set -e; ... )` subshell keeps errexit live inside it;
# an `if ( ... )` would switch errexit off for the whole body.
expect_reject() {
  set +e
  ( set -e; check_dev "$@" ) >/dev/null 2>&1
  local rc=$?
  set -e
  [[ $rc -ne 0 ]] || { red "FAIL: the dev checks accepted: $*"; exit 1; }
}
expect_reject --set webapp.env.DISABLE_AUTH=1
expect_reject --set webapp.env.ACCOUNT_REGISTRATION_ENABLED=0
expect_reject --set webapp.env.ACCOUNT_INVITATIONS_ENABLED=0
expect_reject --set webapp.env.COMPONENT_GALLERY_ENABLED=0
expect_reject --set webapp.env.HUMAN_CHECK_PROVIDER=none
expect_reject --set webapp.env.FLASK_CONFIG=development
expect_reject --set webapp.env.AUTH_PROVIDER=stub
expect_reject --set webapp.env.NOTIFY_ENABLED=1
expect_reject --set webapp.env.XRAS_API_BASE=https://api.xras.org
expect_reject --set webapp.env.XRAS_ADMIN_URL=https://admin-ncar.xras.org
expect_reject --set webapp.env.XRAS_ADMIN_URL=null
expect_reject --set-string webapp.env.XRAS_SUBMIT_ENABLED=0
expect_reject --set-string tasks.env.XRAS_SUBMIT_ENABLED=1
expect_reject --set-string webapp.env.XRAS_SUBMIT_ANONYMOUS_ENABLED=0
expect_reject --set-string tasks.env.XRAS_SUBMIT_ANONYMOUS_ENABLED=0
expect_reject --set-string webapp.env.ACCOUNT_REGISTRATION_LOGIN_REQUIRED=1
expect_reject --set webapp.xrasApiCredentials.secretPath=csg/xras-api-key
expect_reject --set webapp.xrasApiCredentials.enabled=false
expect_reject --set tasks.env.SAM_TASKS_DISABLED=expiration_notices\\,xras_notices\\,xras_sweep
expect_reject --set webapp.env.JIRA_ENABLED=1
expect_reject --set webapp.env.JIRA_WRITE_ENABLED=1
expect_reject --set webapp.env.TICKET_PROVIDER=jira-servicedesk
expect_reject --set tasks.env.TICKET_PROVIDER=jira-servicedesk
expect_reject --set tasks.env.JIRA_WRITE_ENABLED=1
expect_reject --set webapp.jiraCredentials.enabled=true
expect_reject --set webapp.env.SAM_DB_NAME=sam
expect_reject --set webapp.env.SAM_DB_NAME=null
expect_reject --set webapp.env.STATUS_DB_NAME=system_status
expect_reject --set webapp.samDbCredentials.secretPath=csg/sam-writeuser
expect_reject --set webapp.oidcCredentials.secretPath=csg/sam-oidc
expect_reject --set webapp.name=samuel
expect_reject --set webapp.group=samuel
expect_reject --set cache.name=samuel-redis
expect_reject --set tasks.name=samuel-tasks
expect_reject --set webapp.tls.secretName=incommon-cert-samuel
expect_reject --set webapp.tls.fqdn=samuel.k8s.ucar.edu
expect_reject --set tasks.env.SAM_TASKS_DISABLED=xras_notices
expect_reject --set podDisruptionBudget.enabled=true
expect_reject --set logArchiver.enabled=false
expect_reject --set logArchiver.name=samuel-logs
expect_reject --set-string "webapp.env.API_KEYS_COLLECTOR=${prod_hash}"

green "OK: samuel-dev renders authenticated, mute, on XRAS demo, on its own data, disjoint from prod ($(grep -c '^expect_reject ' "$0") rejections proven)"
