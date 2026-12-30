#!/bin/bash
# cirrus_watch.sh — recurring READ-ONLY watch tick for the sam-queries release
# on nwc1: prod ('samuel', the default) or dev ('samuel-dev', --env dev).
# Reports only what CHANGED since the previous run, diffing against a small
# state file, so it can be run every ~30 min from a scheduler.
#
# What it looks at, in one pass:
#   - /api/v1/health/ready over HTTPS — the outside-in check, and the only
#     live signal when kubectl RBAC is missing in the namespace
#   - XRAS xras_action_log — new rows since the last tick (classify per the
#     watch-prod skill), read from the prod DB (skipped when the env has no
#     DB host: the read is MySQL-only and dev SAM is Postgres; dev's rows are
#     read with psql)
#   - help-desk tickets — how long ago the oldest open external_ticket row
#     was last read (same DB read; a stopped refresh is otherwise silent)
#   - web traffic — gunicorn 2xx/3xx/4xx/5xx, latency percentiles, slow (>5s)
#     requests, query-count hits (an N+1 shape, whatever its latency),
#     probe-path hits, from the webapp pod logs
#   - pods — image sha / restart counts / phase; flags a deploy since last tick
#   - redis — memory %, hit rate, and the load-bearing evicted-keys delta
#   - the tasks CronJob — suspended? heartbeat stale? failed Jobs? (report
#     only — this script NEVER touches the remote CronJob)
#   - the log archive — size, fullness, growth per day and newest write, when
#     the archiver is deployed (helm logArchiver.enabled); `logs: off` otherwise
#
# Read-only. Never modifies cluster or DB state. Exit: 0 quiet / 1 warn / 2 fail.
#
# Usage:
#   scripts/cirrus_watch.sh [options]
#
# Options:
#       --env       ENV  Which release: prod | dev          (default: $SAM_ENV or prod)
#   -n, --namespace NS   Namespace the release lives in    (default: per --env,
#                        sam-queries | sam-queries-dev)
#   -r, --release   REL  Helm release name                 (default: per --env)
#       --context   CTX  kubectl context to target         (default: current)
#       --window    DUR  Web-log lookback window           (default: 35m)
#       --query-guard N  Statements per request that flag an N+1 (default: 200;
#                        WATCH_QUERY_GUARD_IGNORE exempts write fan-outs)
#       --db-host   HOST Prod DB host for the XRAS read     (default: per --env;
#                        WATCH_DB_HOST overrides, "" skips the DB reads)
#       --state     FILE State file path                    (default: XDG state dir,
#                        one file per env). A sibling known-open[-ENV] file,
#                        one item per line (# comments), is printed back each
#                        tick so the "do not re-flag" list lives here, not in
#                        a timer's prompt
#       --reset-baseline Forget prior state; seed a fresh baseline this run
#   --no-hosts           skip the hosts: line (the ssh hop to GLADE); WATCH_HOSTS=0 does the same
#       --no-color       Disable ANSI color
#   -v, --verbose        Extra detail
#   -h, --help           Show this help
#
# Credentials: ~/.my.cnf, else WATCH_DB_* or PROD_SAM_DB_* (env, then the repo's
# .env), else SAM_DB_*; build_mysql in lib/cirrus_common.sh. First-time setup:
# scripts/cirrus_access_check.sh and docs/CIRRUS_ACCESS.md. The prod DB
# is the production MySQL VM (no replica exists); use the read-only hpc-reader
# credential and never add a write here. kubectl must target the nwc1 context
# (pass --context nwc1 if it is not your current context).

set -euo pipefail

_LIBDIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib"
# shellcheck source=lib/cirrus_common.sh
source "${_LIBDIR}/cirrus_common.sh"

# --- defaults (overridable via flags/env) -----------------------------------
WINDOW="${WATCH_WINDOW:-35m}"
QUERY_GUARD="${WATCH_QUERY_GUARD:-200}"
# Routes whose count is a write fan-out by design, not a read N+1: the status
# ingest adds one row per queue/node/job per snapshot (~1.2-1.5k statements on
# the status DB in ~0.2 s). Extended regex on "METHOD /path".
QUERY_GUARD_IGNORE="${WATCH_QUERY_GUARD_IGNORE:-^POST /api/v1/status/}"
# Log-archive guards. A newest write older than STALE_S warns on prod; growth
# above MB_DAY (about 10x the measured 5.5 MB a day) warns and names the largest
# live file; the volume warns at WARN_PCT full and fails at FAIL_PCT.
LOGS_STALE_S="${WATCH_LOGS_STALE_S:-900}"
LOGS_MB_DAY="${WATCH_LOGS_MB_DAY:-50}"
LOGS_WARN_PCT="${WATCH_LOGS_WARN_PCT:-60}"
LOGS_FAIL_PCT="${WATCH_LOGS_FAIL_PCT:-85}"
DBPORT=3306
DBHOST_FLAG=""
STATE_FLAG=""
RESET_BASELINE=0
HOSTS_ENABLED="${WATCH_HOSTS:-1}"

while [[ $# -gt 0 ]]; do
    if handle_common_arg "$@"; then shift "$_CONSUMED"; continue; fi
    case "$1" in
        --window)         WINDOW="$2"; shift 2;;
        --query-guard)    QUERY_GUARD="$2"; shift 2;;
        --db-host)        DBHOST_FLAG="$2"; shift 2;;
        --state)          STATE_FLAG="$2"; shift 2;;
        --reset-baseline) RESET_BASELINE=1; shift;;
        --no-hosts)       HOSTS_ENABLED=0; shift;;
        *) echo "Unknown option: $1" >&2; exit 2;;
    esac
done

# Resolved after parsing so --env is in effect. `${WATCH_DB_HOST-...}` (no
# colon) lets an explicitly empty WATCH_DB_HOST mean "no DB reads".
DBHOST="${DBHOST_FLAG:-${WATCH_DB_HOST-$DEFAULT_WATCH_DB_HOST}}"
STATE_DEFAULT="${XDG_STATE_HOME:-$HOME/.local/state}/sam-watch/state"
[[ "$SAM_ENV" != "prod" ]] && STATE_DEFAULT="${STATE_DEFAULT}-${SAM_ENV}"
STATE="${STATE_FLAG:-${WATCH_STATE:-$STATE_DEFAULT}}"

setup_colors
build_kctl

# --- load prior state -------------------------------------------------------
# Each field is carried forward independently so a partial-unreachable tick
# (e.g. kubectl down but DB up) never zeroes the others.
LASTID=0; LASTSHA=""; LASTEVICTED=""; LASTHITS=""; LASTMISSES=""; LASTSLOWQ=""; LASTNHDDIGEST=""
LASTLOGBYTES=""; LASTLOGTS=""
mkdir -p "$(dirname -- "$STATE")"
# First run (no state) or an explicit reset seeds a baseline silently rather
# than reporting every historical row as "new".
BASELINE=0
if [[ "$RESET_BASELINE" -eq 1 || ! -f "$STATE" ]]; then
    BASELINE=1
else
    # shellcheck disable=SC1090
    source "$STATE"
fi

ENV_TAG=""; [[ "$SAM_ENV" != "prod" ]] && ENV_TAG="  [$SAM_ENV: $WEBAPP_NAME]"
echo "=== tick $(date -u '+%Y-%m-%d %H:%M:%SZ')  (web window ${WINDOW})${ENV_TAG} ==="

# Known-open items (a stale Job, a scanner already named, ...) are edited in
# this file as they come and go, never baked into a timer prompt that outlives them.
KNOWN_OPEN="$(dirname -- "$STATE")/known-open"; [[ "$SAM_ENV" != "prod" ]] && KNOWN_OPEN+="-${SAM_ENV}"
if [[ -f "$KNOWN_OPEN" ]]; then
    KNOWN_ITEMS=$(grep -vE '^\s*(#|$)' "$KNOWN_OPEN" || true)
    if [[ -n "$KNOWN_ITEMS" ]]; then
        echo "known-open ($(wc -l <<<"$KNOWN_ITEMS" | tr -d ' ') item(s), do not re-flag; edit $KNOWN_OPEN):"
        sed 's/^/  - /' <<<"$KNOWN_ITEMS"
    fi
fi

# --- 0. connectivity preflight ----------------------------------------------
# A fully-down VPN blackholes DNS/SYN and the mysql/kubectl connect timeouts do
# not cover that (a bare run took ~1000s). Fast TCP probe first; skip internal
# reads cleanly if prod's internal net is unreachable (VPN down is not a prod
# fault, so this is a clean exit 0, not a fail). An env with no DB host probes
# VPN_PROBE, never its own ingress (cirrus_common.sh says why).
if [[ -n "$DBHOST" ]]; then PROBE_HOST="$DBHOST"; PROBE_PORT="$DBPORT"; else PROBE_HOST="${VPN_PROBE%:*}"; PROBE_PORT="${VPN_PROBE##*:}"; fi
if ! python3 -c "import socket; socket.setdefaulttimeout(4); socket.create_connection(('$PROBE_HOST',$PROBE_PORT),4).close()" 2>/dev/null; then
    echo "OFFLINE: $PROBE_HOST:$PROBE_PORT unreachable in 4s (VPN down?) — skipping internal reads this tick."
    exit 0
fi

# --- 0b. outside-in health + kubectl RBAC -----------------------------------
HTTP_OUT=$(curl -s -m 10 -w '\n%{http_code} %{time_total}' "https://${INGRESS_HOST}${HEALTH_PATH}" 2>/dev/null || true)
read -r HTTP_CODE HTTP_T <<<"${HTTP_OUT##*$'\n'}"
HTTP_BODY="${HTTP_OUT%$'\n'*}"
HTTP_STATUS=$(jq -r '.status // "?"' <<<"$HTTP_BODY" 2>/dev/null || echo "?")
HTTP_SAM=$(jq -r '.checks.sam.status // "?"' <<<"$HTTP_BODY" 2>/dev/null || echo "?")
HTTP_CHECKS=$(jq -r '[.checks // {} | to_entries[] | "\(.key)=\(.value.status)"] | join(" ")' <<<"$HTTP_BODY" 2>/dev/null || true)
echo "http: ready ${HTTP_CODE:-000} in $(awk -v t="${HTTP_T:-0}" 'BEGIN{printf "%.0f", t*1000}')ms  status=$HTTP_STATUS  $HTTP_CHECKS"
if [[ "$HTTP_CODE" != "200" || "$HTTP_SAM" != "healthy" ]]; then
    fail "https://${INGRESS_HOST}${HEALTH_PATH} is not serving (http=${HTTP_CODE:-000}, sam=$HTTP_SAM)"
elif [[ "$HTTP_STATUS" != "healthy" ]]; then
    warn "readiness $HTTP_STATUS (still serving) — a secondary bind is down"
fi

# One probe instead of four "unreachable" warns. Missing RBAC is expected on dev
# while access is pending; on prod it is a fault.
K8S_OK=1
if [[ "$("${KCTL_NS[@]}" --request-timeout=10s auth can-i list pods 2>/dev/null || true)" != "yes" ]]; then
    K8S_OK=0
    if [[ "$SAM_ENV" == "prod" ]]; then
        warn "k8s: no RBAC in $NAMESPACE — web/pods/cache/tasks skipped"
    else
        echo "k8s: no RBAC in $NAMESPACE — web/pods/cache/tasks skipped"
    fi
fi

# --- 1. XRAS action_log (delta on LASTID) -----------------------------------
# Client and credential order: build_mysql in lib/cirrus_common.sh.
build_mysql "$DBHOST"
q() { [[ -n "$DBHOST" && ${#MYSQL[@]} -gt 0 ]] || return 1; "${MYSQL[@]}" sam -N -e "$1" 2>/dev/null; }

MAXID=""
if [[ -z "$DBHOST" ]]; then
    echo "xras: skipped (no DB host for env $SAM_ENV)"
elif [[ ${#MYSQL[@]} -eq 0 ]]; then
    warn "xras: no mysql client (brew install mysql-client) — DB reads skipped; scripts/cirrus_access_check.sh lists what else is missing"
elif MAXID=$(q "SELECT COALESCE(MAX(xras_action_log_id),0) FROM xras_action_log;" || true); [[ -z "$MAXID" ]]; then
    warn "xras: DB read failed (credential: ${MYSQL_CRED_SOURCE:-none}) — run scripts/cirrus_access_check.sh"
elif [[ "$BASELINE" -eq 1 || "${LASTID:-0}" -eq 0 ]]; then
    # LASTID 0 with a state file = a tick whose DB read failed; seed, never replay history.
    echo "xras: baseline seeded at #$MAXID"
elif [[ "$MAXID" -gt "$LASTID" ]]; then
    echo "xras: $((MAXID-LASTID)) new row(s)  #$((LASTID+1))..#$MAXID (classify per watch-prod skill)"
    "${MYSQL[@]}" sam --table -e "
        SELECT xras_action_log_id AS id, DATE_FORMAT(received_time,'%m-%d %H:%i') AS recv,
               action_type AS action, service, request_number AS reqno,
               projcode_result AS projcode, status, http_status AS http,
               source_action_id AS recheck_of,
               LEFT(COALESCE(error_messages,''),80) AS err
        FROM xras_action_log WHERE xras_action_log_id > $LASTID
        ORDER BY xras_action_log_id;" 2>/dev/null
    # A new row is normal processing; only a non-2xx answer to XRAS is worth a flag.
    # An operator's Re-check (recheck_of set) answered nobody.
    NONOK=$(q "SELECT COUNT(*) FROM xras_action_log WHERE xras_action_log_id > $LASTID AND source_action_id IS NULL AND (http_status IS NULL OR http_status NOT IN (200,201));" || true)
    [[ "${NONOK:-0}" -gt 0 ]] && warn "xras: $NONOK of $((MAXID-LASTID)) new row(s) non-2xx — classify per the watch-prod skill"
else
    echo "xras: quiet (still #$MAXID)"
fi

# --- 1b. help-desk ticket refresh (staleness) -------------------------------
# The reconcile task re-reads every open external_ticket row about hourly and
# stamps it, a refused one included, so an old oldest stamp means the pass is
# stopping. One 403 did that for four weeks under green runs (#1001).
# synced_at is the app's naive-Mountain slot clock, hence TZ on the subtraction.
TICKET_STALE_MIN="${WATCH_TICKET_STALE_MIN:-180}"
if [[ -n "$MAXID" ]]; then
    TK=$(q "SELECT (SELECT COUNT(*) FROM external_ticket WHERE closed_at IS NULL), ticket_key,
                   DATE_FORMAT(synced_at,'%Y-%m-%dT%H:%i:%s')
            FROM external_ticket WHERE closed_at IS NULL AND synced_at IS NOT NULL
            ORDER BY synced_at, external_ticket_id LIMIT 1;" || true)
    read -r TK_OPEN TK_KEY TK_READ <<<"${TK:-}"
    if [[ -z "${TK_READ:-}" ]]; then
        echo "tickets: none open"
    else
        TK_AGE=$(TZ=America/Denver python3 -c 'import sys, datetime as d
print(int((d.datetime.now() - d.datetime.fromisoformat(sys.argv[1])).total_seconds() // 60))' "$TK_READ" 2>/dev/null || echo '?')
        echo "tickets: $TK_OPEN open, oldest read ${TK_AGE}m ago ($TK_KEY)"
        [[ "$TK_AGE" != '?' && "$TK_AGE" -gt "$TICKET_STALE_MIN" ]] && warn "tickets: $TK_KEY last read ${TK_AGE}m ago (limit ${TICKET_STALE_MIN}m) — the hourly refresh is stopping; read account_requests_reconcile's message"
    fi
fi

# --- 2. general web traffic (rolling ${WINDOW} snapshot) --------------------
# NOTE: kubectl logs -l <selector> defaults to --tail=10 PER POD — MUST pass
# --tail=-1 or the web section undercounts to ~10 lines/pod.
# An empty read with exit 0 is a quiet pod (dev idles for hours), not an
# unreachable one; only a non-zero kubectl exit is the fault.
LOGS_RC=0
LOGS=$("${KCTL_NS[@]}" --request-timeout=15s logs -l "app=${WEBAPP_NAME}" \
       --since="$WINDOW" --tail=-1 --all-containers=true --timestamps=false 2>/dev/null) || LOGS_RC=$?
if [[ "$K8S_OK" -eq 0 ]]; then
    :
elif [[ "$LOGS_RC" -ne 0 ]]; then
    warn "web: kubectl logs unreachable (VPN/RBAC?)"
elif [[ -z "$LOGS" ]]; then
    echo "web: 0 req  (no pod log lines in ${WINDOW})"
else
    # Aggregates from gunicorn access lines (they carry the quoted request field;
    # app-logger lines do not).
    printf '%s\n' "$LOGS" | awk -F'"' '
        $2 ~ /^(GET|POST|PUT|DELETE|HEAD|PATCH|OPTIONS) / {
            split($2,r," "); path=r[2]; sub(/\?.*/,"",path);
            split($3,s," "); status=s[1]; size=s[2]+0;
            total++; code[substr(status,1,1)]++; bytes+=size;
            if (path ~ /^\/static\//) staticn++; else nonstatic++;
            if (path !~ /^\/static\// && path ~ /\/\.env|\/\.git|\/wp-login|\/wp-admin|\/phpmyadmin|\.php([?\/]|$)|\/actuator|\/xmlrpc/) probe++;
        }
        END{
            printf "web: %d req  2xx=%d 3xx=%d 4xx=%d 5xx=%d  static=%.1f:1  %.1f MB\n",
                total, code["2"], code["3"], code["4"], code["5"],
                (nonstatic>0?staticn/nonstatic:0), bytes/1048576;
        }'
    # Anomaly gates -> verdict counters (parse the same access lines once more).
    # The client is column 1 (%(h)s after ProxyFix, what the limiter keys on). It
    # precedes every visitor-controlled field: a quote in a User-Agent shifts the
    # awk fields after it. Private addresses are never named.
    WEB_STATS=$(printf '%s\n' "$LOGS" | awk -F'"' '
        $2 ~ /^(GET|POST|PUT|DELETE|HEAD|PATCH|OPTIONS) / {
            split($2,r," "); path=r[2]; sub(/\?.*/,"",path);
            split($3,s," "); status=s[1];
            total++; code[substr(status,1,1)]++;
            if (path !~ /^\/static\// && path ~ /\/\.env|\/\.git|\/wp-login|\/wp-admin|\/phpmyadmin|\.php([?\/]|$)|\/actuator|\/xmlrpc/) probe++;
            split($1,a," "); ip=a[1];
            if (ip ~ /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|::1|fe80|f[cd])/) { if (!(ip in priv)) { priv[ip]=1; npriv++ }; next }
            if (!(ip in pub)) { pub[ip]=1; npub++ }
            if (status=="404") n404[ip]++;
        }
        END{ top=""; tn=0; for (i in n404) if (n404[i]>tn) { tn=n404[i]; top=i }
             printf "%d %d %d %d %d %d %d %s", total, code["5"], (total>0?100*code["4"]/total:0), probe, npub, npriv, tn, (top==""?"-":top) }')
    read -r WEB_TOTAL WEB_5XX WEB_P4 WEB_PROBE WEB_NPUB WEB_NPRIV WEB_TOP404_N WEB_TOP404_IP <<<"$WEB_STATS" || true
    [[ "${WEB_5XX:-0}"  -gt 0 ]]  && fail "5xx=$WEB_5XX server error(s) this window"
    [[ "${WEB_P4:-0}"   -gt 40 ]] && warn "4xx=${WEB_P4}% of requests (heavy probing/scanning)"
    [[ "${WEB_PROBE:-0}" -gt 0 ]] && warn "$WEB_PROBE probe-path hit(s)"
    [[ "${WEB_TOP404_N:-0}" -ge 20 ]] && echo "  404 top: ${WEB_TOP404_IP} (${WEB_TOP404_N})"
    if [[ "${WEB_TOTAL:-0}" -ge 20 && "${WEB_NPUB:-0}" -eq 0 ]]; then
        warn "client IP collapsed: no public client address in $WEB_TOTAL requests, ${WEB_NPRIV:-0} internal address(es) (per-IP limits share a bucket)"
    fi

    # Non-static latency percentiles (ms) via sort — macOS awk has no asort.
    printf '%s\n' "$LOGS" | awk -F'"' '
        $2 ~ /^(GET|POST|PUT) / { split($2,r," "); if(r[2] ~ /^\/static\//) next;
            if(match($7,/[0-9]+µs/)) print (substr($7,RSTART,RLENGTH-2)+0)/1000.0; }' \
        | sort -n | awk '{a[NR]=$1}
            END{ if(NR){ p50=a[int(NR*.5)?int(NR*.5):1]; p95=a[int(NR*.95)?int(NR*.95):1];
                         p99=a[int(NR*.99)?int(NR*.99):1];
                         printf "  lat ms: p50=%.0f p95=%.0f p99=%.0f max=%.0f (n=%d)\n",p50,p95,p99,a[NR],NR;
                         if(p95>4000) exit 42; } }' || {
        [[ "$?" -eq 42 ]] && warn "p95 latency > 4000ms (latency regression?)"; }

    # Slow-request WARNINGs (>5s, app threshold).
    SLOW=$(printf '%s\n' "$LOGS" | grep -F 'Slow request:' || true)
    NSLOW=$(printf '%s' "$SLOW" | grep -c . || true)
    if [[ "${NSLOW:-0}" -gt 0 ]]; then
        TOP=$(printf '%s\n' "$SLOW" | sed -E 's/.*Slow request: //' | awk '{$1=$1;print $3,$4}' \
              | sort | uniq -c | sort -rn | head -1 | sed 's/^ *//')
        echo "  slow(>5s): $NSLOW  top: $TOP"
        note "known-slow (investigated — docs/plans/implemented/FSTREE_LATENCY_INVESTIGATION.md): directory_access ~6.9s, fstree/Casper ~3s DB + app tail under load"
        # Per-endpoint split from the app's per-DB tokens. The line carries
        # cpu=, one <db>=Xms/Nq per database TOUCHED (sam/status/jobhistory/
        # fsscans), and pool= when non-zero; total ~= cpu + Σdb + pool + rest
        # (GIL/pool-not-attributed). We name the dominant DB rather than the
        # backend platform. A token whose value is not <float>ms (none in the
        # current format) is skipped. Tab-keyed so a decoded space in the path
        # ("Casper GPU") stays one key.
        SPLIT=$(printf '%s\n' "$SLOW" \
            | sed -n -E 's/.*Slow request: ([0-9.]+) ms  (.*)  \((.*)\).*/\1\t\2\t\3/p' \
            | awk -F'\t' '
                { key=$2; cnt[key]++; T[key]+=$1+0;
                  n=split($3, toks, " ");
                  for(i=1;i<=n;i++){ eq=index(toks[i],"=");
                    if(eq==0) continue;
                    name=substr(toks[i],1,eq-1); val=substr(toks[i],eq+1);
                    if(name=="who"){ if(!(key in WHO)) WHO[key]=val; else if(WHO[key]!=val) WHO[key]="mixed"; continue; }
                    s=index(val,"/"); if(s>0) val=substr(val,1,s-1);
                    if(val !~ /ms$/) continue;
                    sub(/ms$/,"",val); v=val+0;
                    if(name=="cpu") CPU[key]+=v;
                    else if(name=="pool") POOL[key]+=v;
                    else { DBSUM[key]+=v; DB[key SUBSEP name]+=v; seen[key SUBSEP name]=name; } } }
                END{ for(k in cnt){ n=cnt[k]; tt=T[k]/n;
                       best=""; bestv=-1;
                       for(kk in seen){ split(kk,pp,SUBSEP);
                         if(pp[1]==k && DB[kk]>bestv){ bestv=DB[kk]; best=seen[kk]; } }
                       cpu=CPU[k]/n; pool=POOL[k]/n; dbs=DBSUM[k]/n;
                       rest=tt-cpu-dbs-pool; if(rest<0) rest=0;
                       line=sprintf("  ↳ %s: total≈%.0fms — cpu≈%.0f%%", k, tt, tt>0?100*cpu/tt:0);
                       if(best!="") line=line sprintf(", %s≈%.0f%%", best, tt>0?100*(bestv/n)/tt:0);
                       if(pool>0) line=line sprintf(", pool≈%.0f%%", tt>0?100*pool/tt:0);
                       line=line sprintf(", rest≈%.0f%% (%dx", tt>0?100*rest/tt:0, n);
                       if(k in WHO && WHO[k]!="mixed") line=line sprintf(", who=%s", WHO[k]);
                       line=line ")";
                       printf "%.0f\t%s\n", tt, line; } }' \
            | sort -rn | head -4 | cut -f2-)
        [[ -n "$SPLIT" ]] && printf '%s\n' "$SPLIT"
    fi
    # Read-model gate verdicts (the rm= token). Report-only: a live count is
    # expected inside the hourly too-old window; a trend is what matters.
    RM=$(printf '%s\n' "$LOGS" | { grep -oE 'rm=[a-z-]+(:[a-z0-9-]+)?' || true; } | awk -F'[=:]' '
        { if($2=="served") s++; else if($2=="patched"){p++; t+=$3+0} else if($2=="patched-hit") h++; else if($2=="live"){l++; r[$3]++} }
        END{ if(s+p+h+l){ line=sprintf("  read-model: served=%d patched=%d (trees=%d) cached=%d live=%d", s,p,t,h,l);
             for(k in r) line=line sprintf(" %s=%d", k, r[k]); print line } }')
    [[ -n "$RM" ]] && printf '%s\n' "$RM"
    # Query-count guard: sum of the /Nq tokens per run line. An N+1 shape is
    # a count, not a latency -- 895 statements answered in 2 s passes the slow
    # gate. Warns like a new slow endpoint; the lines name route, worst count,
    # its wall time, hits, and the actor when every hit shared one.
    QG=$(printf '%s\n' "$LOGS" \
        | { grep -F 'webapp.run — ' | grep -F ' → ' | grep -vF 'Slow request' || true; } \
        | sed -n -E 's/.*webapp\.run — ([A-Z]+ [^ ?]+)[^ ]* → [0-9]+ +\(([0-9.]+) ms (.*)\).*/\1\t\2\t\3/p' \
        | awk -F'\t' -v thr="$QUERY_GUARD" -v ign="$QUERY_GUARD_IGNORE" '
            { if(ign!="" && $1 ~ ign) next;
              n=split($3,toks," "); q=0; who="";
              for(i=1;i<=n;i++){
                if(toks[i] ~ /^who=/){ who=substr(toks[i],5); continue }
                s=index(toks[i],"/"); if(s==0) continue;
                v=substr(toks[i],s+1); if(v !~ /q$/) continue;
                sub(/q$/,"",v); q+=v+0 }
              if(q<thr+0) next;
              key=$1; hits[key]++;
              if(q>maxq[key]){ maxq[key]=q; ms[key]=$2 }
              if(!(key in W)) W[key]=who; else if(W[key]!=who) W[key]="mixed" }
            END{ for(k in hits){
                   line=sprintf("  ↳ %s: max %dq (%.0fms) %dx", k, maxq[k], ms[k], hits[k]);
                   if(W[k]!="" && W[k]!="mixed") line=line " who=" W[k];
                   printf "%d\t%s\n", maxq[k], line } }' \
        | sort -rn | head -4 | cut -f2-)
    if [[ -n "$QG" ]]; then
        warn "queries(>=${QUERY_GUARD}): N+1-shaped request(s) this window"
        printf '%s\n' "$QG"
    fi
fi

# --- 2a. the LDAP sync daemon (sam-app's syncd, on prod since 2026-11-02) ---
# A 5xx FAILs: the daemon drops a refused record until its next full reload. A 401
# is LWP's first-call handshake, one per daemon restart. Directory lines are report-only.
if [[ "$K8S_OK" -ne 0 && "$LOGS_RC" -eq 0 && "$SAM_ENV" == "prod" ]]; then
    LS=$(printf '%s\n' "$LOGS" | awk '
        / webapp\.run — [A-Z]+ \/api\/protected\/admin\/ldapsync\// {
            # The first 3-digit field is the status: BWK awk compares "→" equal to "—".
            for(i=1;i<=NF;i++) if($i ~ /^[1-5][0-9][0-9]$/){ st=$i; ms=$(i+1); break }
            sub(/^\(/,"",ms); op=$0; sub(/.*\/ldapsync\//,"",op); sub(/[ ?\/].*/,"",op)
            n++; c[st]++; ops[op]++; if(ms+0>mx) mx=ms+0 }
        /ldapsync: directory check / { chk++; if($0 !~ /sam=drift=0/) drift++ }
        /ldapsync: directory apply / { if($0 ~ / by=/) op++; else app++ }
        END{
            if(!n && !chk){ print "ldapsync: quiet"; exit }
            line=sprintf("ldapsync: %d call(s)", n)
            for(k in c) line=line sprintf(" %s=%d", k, c[k])
            line=line sprintf(" max=%.0fms ·", mx)
            for(k in ops) line=line sprintf(" %s %d", k, ops[k])
            line=line sprintf(" · directory check %d (drift %d)", chk, drift)
            if(app) line=line sprintf(" apply %d", app)
            if(op) line=line sprintf(" · operator sync %d", op)
            print line; printf "5XX=%d\n", c["500"]+c["502"]+c["503"]+c["504"] }')
    printf '%s\n' "$LS" | grep -v '^5XX='
    LS5=$(printf '%s\n' "$LS" | sed -n 's/^5XX=//p')
    [[ "${LS5:-0}" -gt 0 ]] && fail "ldapsync: ${LS5} 5xx to the sync daemon (it drops those records)"
fi

# --- 2b. load context (DB tier + app-pod CPU) -------------------------------
# The discriminator for a slow expensive endpoint: DB-bound vs app queueing.
# Fail-soft: a missing metric prints n/a, never aborts the tick.
CUR_SLOWQ=$(q "SHOW GLOBAL STATUS WHERE Variable_name='Slow_queries'" | awk '{print $2}' || true)
TR=$(q "SHOW GLOBAL STATUS WHERE Variable_name='Threads_running'" | awk '{print $2}' || true)
TC=$(q "SHOW GLOBAL STATUS WHERE Variable_name='Threads_connected'" | awk '{print $2}' || true)
if [[ -z "$DBHOST" ]]; then
    DBLOAD="dbload: skipped (no DB host)"
elif [[ -n "$TR" ]]; then
    SQD="n/a"
    [[ -n "$CUR_SLOWQ" && -n "$LASTSLOWQ" ]] && SQD=$((CUR_SLOWQ-LASTSLOWQ))
    DBLOAD="dbload: threads_running=$TR conns=$TC slow_q(Δ)=$SQD"
else
    DBLOAD="dbload: n/a"
fi
PODCPU=$("${KCTL_NS[@]}" --request-timeout=10s top pods -l "app=${WEBAPP_NAME}" --no-headers 2>/dev/null \
         | awk '{c=$2; sub(/m$/,"",c); s+=c+0; if(c+0>mx)mx=c+0}
                END{ if(NR) printf "podcpu: sum=%dm max=%dm (%d pods)", s, mx, NR; else print "podcpu: n/a" }' || true)
[[ -z "$PODCPU" ]] && PODCPU="podcpu: n/a"
echo "  $DBLOAD | $PODCPU"

# --- 3. pod health ----------------------------------------------------------
PODS=$("${KCTL_NS[@]}" --request-timeout=10s get pods -l "app=${WEBAPP_NAME}" \
  -o jsonpath='{range .items[*]}{.metadata.name}={.status.phase}/r{.status.containerStatuses[0].restartCount}/{.spec.containers[0].image}{"\n"}{end}' 2>/dev/null || true)
SHA=""
if [[ "$K8S_OK" -eq 0 ]]; then
    :
elif [[ -z "$PODS" ]]; then
    warn "pods: kubectl unreachable (VPN/RBAC?)"
else
    SHA=$(echo "$PODS" | grep -oE 'sha-[0-9a-f]+' | sort -u | tr '\n' ' ' | sed 's/ $//' || true)
    NONRUNNING=$(echo "$PODS" | grep -vE '=Running/' || true)
    RESTARTS=$(echo "$PODS" | grep -oE '/r[0-9]+/' | grep -vE '/r0/' || true)
    echo "pods: sha=$SHA  ($(echo "$PODS" | grep -c . | tr -d ' ') pods)"
    [[ -n "$NONRUNNING" ]] && fail "pod(s) NOT RUNNING: $NONRUNNING"
    [[ -n "$RESTARTS" ]]   && warn "pod restart count != 0"
    [[ -n "$LASTSHA" && "$SHA" != "$LASTSHA" ]] && warn "image changed: $LASTSHA -> $SHA (deploy since last tick)"
fi

# --- 3b. redis cache sizing (read-only INFO) --------------------------------
# The load-bearing signal is evicted_keys RISING between ticks: with allkeys-lru
# that means live entries are being dropped -> raise cache.maxmemoryMB.
CUR_EVICTED=""; CUR_HITS=""; CUR_MISSES=""
RPOD=$("${KCTL_NS[@]}" --request-timeout=10s get pods -l "app=${REDIS_NAME}" -o name 2>/dev/null | head -1 || true)
if [[ "$K8S_OK" -eq 0 ]]; then
    :
elif [[ -z "$RPOD" ]]; then
    warn "cache: redis pod not found (VPN/RBAC?)"
else
    RINFO=$("${KCTL_NS[@]}" --request-timeout=15s exec "$RPOD" -- redis-cli INFO 2>/dev/null || true)
    if [[ -z "$RINFO" ]]; then
        warn "cache: redis unreachable"
    else
        # `|| true` on each extraction: a missing INFO field (e.g. db1 is absent
        # when the ratelimit DB is empty) fails grep, and pipefail+set -e would
        # otherwise abort the whole run on that one absent key.
        rf() { printf '%s\n' "$RINFO" | grep -m1 "^$1:" | cut -d: -f2 | tr -d '\r' || true; }
        used=$(rf used_memory); peak=$(rf used_memory_peak); maxm=$(rf maxmemory)
        CUR_EVICTED=$(rf evicted_keys); CUR_HITS=$(rf keyspace_hits); CUR_MISSES=$(rf keyspace_misses)
        db0=$(printf '%s\n' "$RINFO" | grep -m1 '^db0:' | sed -E 's/.*keys=([0-9]+).*/\1/' || true); db0=${db0:-0}
        db1=$(printf '%s\n' "$RINFO" | grep -m1 '^db1:' | sed -E 's/.*keys=([0-9]+).*/\1/' || true); db1=${db1:-0}
        ev_delta=$(( CUR_EVICTED - ${LASTEVICTED:-$CUR_EVICTED} ))
        dh=$(( CUR_HITS - ${LASTHITS:-$CUR_HITS} )); dm=$(( CUR_MISSES - ${LASTMISSES:-$CUR_MISSES} ))
        awk -v u="$used" -v pk="$peak" -v mx="$maxm" -v h="$CUR_HITS" -v ms="$CUR_MISSES" \
            -v dh="$dh" -v dm="$dm" -v evd="$ev_delta" -v evc="$CUR_EVICTED" \
            -v d0="$db0" -v d1="$db1" 'BEGIN{
          mb=1048576;
          pct=(mx>0)?100*u/mx:0; cum=(h+ms>0)?100*h/(h+ms):0;
          inter=(dh+dm>0)?sprintf("%.0f%%",100*dh/(dh+dm)):"n/a";
          printf "cache: mem %.0fM/%.0fM (%.0f%%, peak %.0fM)  hit %.1f%% (Δ %s)  keys db0=%d db1=%d  evicted %d (Δ%d)\n",
                 u/mb, mx/mb, pct, pk/mb, cum, inter, d0, d1, evc, evd;
        }'
        [[ "${ev_delta:-0}" -gt 0 ]] && warn "$ev_delta keys evicted since last tick — cache pressure (allkeys-lru); consider raising cache.maxmemoryMB"
    fi
fi

# --- 4. tasks CronJob (read-only report — never touch it) --------------------
# The dispatcher wakes 4x an hour and the ledger records occurrences, not wake-ups,
# so "is it alive?" is answerable only from the CronJob object + its Jobs. We
# REPORT problems here; remediation (kubectl create job --from=cronjob/...) is a
# human decision (Ben owns deploy mechanics), never automated by this watch.
# A failed or timed-out read is "unreadable", never "not found" or last=never.
CJ_RC=0
[[ "$K8S_OK" -eq 0 ]] || CJ_JSON=$("${KCTL_NS[@]}" --request-timeout=10s get cronjob "$TASKS_NAME" -o json 2>&1) || CJ_RC=$?
if [[ "$K8S_OK" -eq 0 ]]; then
    :
elif [[ "$CJ_RC" -ne 0 ]] && grep -q NotFound <<<"$CJ_JSON"; then
    echo "tasks: CronJob '$TASKS_NAME' not found (helm tasks.enabled=false?)"
elif [[ "$CJ_RC" -ne 0 ]] || ! CJ_SUSPEND=$(jq -er '.spec.suspend // false | tostring' <<<"$CJ_JSON" 2>/dev/null); then
    warn "tasks: CronJob '$TASKS_NAME' unreadable (kubectl timeout/error) — dispatcher state unknown"
else
    CJ_LAST=$(jq -r '.status.lastScheduleTime // ""' <<<"$CJ_JSON")
    N_FAILED='?'
    if JOBS_JSON=$("${KCTL_NS[@]}" --request-timeout=10s get jobs -l "$TASKS_SELECTOR" -o json 2>/dev/null); then
        N_FAILED=$(jq '[.items[] | select((.status.failed // 0) > 0)] | length' <<<"$JOBS_JSON" 2>/dev/null || echo '?')
    fi
    AGE_S=""; [[ -n "$CJ_LAST" ]] && AGE_S=$(seconds_since "$CJ_LAST" 2>/dev/null || echo "")
    if [[ -n "$AGE_S" ]]; then LAST_STR="$((AGE_S/60))m ago"; else LAST_STR="never"; fi
    echo "tasks: suspend=$CJ_SUSPEND  last=$LAST_STR  failedJobs=$N_FAILED"
    if [[ "$CJ_SUSPEND" == "true" ]]; then
        fail "$TASKS_NAME CronJob is SUSPENDED — nothing is being dispatched"
    elif [[ -n "$AGE_S" && "$AGE_S" -gt "$TASKS_MAX_SILENCE_S" ]]; then
        fail "dispatcher silent $((AGE_S/60))m (>$((TASKS_MAX_SILENCE_S/60))m) — it has stopped waking"
    fi
    [[ "$N_FAILED" != '?' && "$N_FAILED" -gt 0 ]] && warn "$N_FAILED retained $TASKS_NAME Job(s) failed — inspect: kubectl -n $NAMESPACE logs job/<name>"
    if [[ "$CJ_SUSPEND" == "true" || ( -n "$AGE_S" && "$AGE_S" -gt "$TASKS_MAX_SILENCE_S" ) ]]; then
        note "manual remedy (human decision, NOT run here): kubectl -n $NAMESPACE create job --from=cronjob/$TASKS_NAME ${TASKS_NAME}-manual"
    fi
fi

fmt_age() { local s=$1; if (( s < 60 )); then echo "${s}s"; elif (( s < 3600 )); then echo "$((s/60))m"; elif (( s < 86400 )); then echo "$((s/3600))h"; else echo "$((s/86400))d"; fi; }

# --- 4a. the log archive (read-only: one exec into the archiver pod) ---------
# The size guard is the point: a verbose logger must not fill the volume
# unnoticed. Growth is bytes on disk, so the tick after a roll reads low (the old
# pods' files were just gzipped). Never delete archive files from here.
CUR_LOGBYTES=""; CUR_LOGTS=""
LA_RC=0
[[ "$K8S_OK" -eq 0 ]] || LA_ERR=$("${KCTL_NS[@]}" --request-timeout=10s get statefulset "$LOGS_NAME" -o name 2>&1 >/dev/null) || LA_RC=$?
if [[ "$K8S_OK" -eq 0 ]]; then
    :
elif [[ "$LA_RC" -ne 0 ]] && grep -q NotFound <<<"$LA_ERR"; then
    echo "logs: off"
elif [[ "$LA_RC" -ne 0 ]]; then
    warn "logs: StatefulSet '$LOGS_NAME' unreadable (kubectl timeout/error) — archive state unknown"
elif ! LA_JSON=$("${KCTL_NS[@]}" --request-timeout=20s exec "${LOGS_NAME}-0" -- python -m logarchive status --json 2>/dev/null) \
     || ! LA=$(jq -er '[.bytes, .files, .volume_bytes, .volume_free, (.newest_write_age // -1 | floor),
                        (.heartbeat_age // -1 | floor), (.oldest // "-"), (.largest_live.name // "-"),
                        (.largest_live.bytes // 0)] | map(tostring) | join(" ")' <<<"$LA_JSON" 2>/dev/null); then
    warn "logs: archiver pod '${LOGS_NAME}-0' is not answering — nothing is being archived, and a pod deleted meanwhile is lost"
else
    read -r LA_BYTES LA_FILES LA_VOL LA_FREE LA_NEW LA_BEAT LA_OLDEST LA_BIG LA_BIGB <<<"$LA"
    LA_NOW=$(date +%s)
    LA_PCT=$(( LA_VOL > 0 ? 100 * (LA_VOL - LA_FREE) / LA_VOL : 0 ))
    LA_NEWSTR="none"; [[ "$LA_NEW" -ge 0 ]] && LA_NEWSTR="$(fmt_age "$LA_NEW") ago"
    # A rate over less than 10 minutes is noise (one burst projects to a flood), so
    # an ad-hoc tick close behind another keeps the older baseline.
    LA_RATE=""; LA_GROWTH="n/a"
    if [[ -z "$LASTLOGBYTES" || -z "$LASTLOGTS" ]]; then
        CUR_LOGBYTES="$LA_BYTES"; CUR_LOGTS="$LA_NOW"
    elif (( LA_NOW - LASTLOGTS >= 600 )); then
        CUR_LOGBYTES="$LA_BYTES"; CUR_LOGTS="$LA_NOW"
        LA_RATE=$(awk -v b="$LA_BYTES" -v lb="$LASTLOGBYTES" -v dt="$((LA_NOW - LASTLOGTS))" 'BEGIN{printf "%+.1f", (b-lb)/dt*86400/1048576}')
        LA_GROWTH="${LA_RATE} MB/day"
    fi
    echo "logs: ${LA_FILES} files $(human_bytes "$LA_BYTES")  vol ${LA_PCT}% of $(human_bytes "$LA_VOL")  newest ${LA_NEWSTR}  oldest ${LA_OLDEST}  growth ${LA_GROWTH}"
    # The StatefulSet is OnDelete, so after a roll the archiver keeps its old image.
    LA_IMG=$("${KCTL_NS[@]}" --request-timeout=10s get pod "${LOGS_NAME}-0" -o jsonpath='{.spec.containers[0].image}' 2>/dev/null | grep -oE 'sha-[0-9a-f]+' || true)
    if [[ -n "$LA_IMG" && -n "$SHA" && "$LA_IMG" != "$SHA" ]]; then
        info "logs: archiver runs ${LA_IMG}, webapp ${SHA}; a logarchive change waits for its pod to be deleted"
    fi
    if [[ "$LA_BEAT" -lt 0 || "$LA_BEAT" -gt 120 ]]; then
        warn "logs: archiver loop stalled (heartbeat $([[ "$LA_BEAT" -lt 0 ]] && echo never || fmt_age "$LA_BEAT")); its liveness probe restarts it"
    elif [[ "$SAM_ENV" == "prod" && ( "$LA_NEW" -lt 0 || "$LA_NEW" -gt "$LOGS_STALE_S" ) ]]; then
        warn "logs: newest archived line is ${LA_NEWSTR} (> $((LOGS_STALE_S/60))m) — the archiver is running but not copying"
    fi
    if [[ -n "$LA_RATE" ]] && awk -v r="$LA_RATE" -v m="$LOGS_MB_DAY" 'BEGIN{exit !(r>m)}'; then
        warn "logs: growing ${LA_RATE} MB/day (> ${LOGS_MB_DAY}) — a verbose logger? largest live file: ${LA_BIG} ($(human_bytes "$LA_BIGB"))"
    fi
    if   [[ "$LA_PCT" -ge "$LOGS_FAIL_PCT" ]]; then fail "logs: volume ${LA_PCT}% full (>= ${LOGS_FAIL_PCT}%) — the archiver prunes oldest-first at 90%, shortening retention (oldest ${LA_OLDEST})"
    elif [[ "$LA_PCT" -ge "$LOGS_WARN_PCT" ]]; then warn "logs: volume ${LA_PCT}% full (>= ${LOGS_WARN_PCT}%)"
    fi
fi

# --- 4b. HPC lanes: ncar-hpc-deploy on GLADE, read-only over ssh ------------
# The lane tree is on shared /glade, so one hop to whichever host answers reads
# both hosts' stamps (scripts/lib/nhd_lane_summary.sh). No ssh = OFFLINE for this
# line only. This never runs a deploy subcommand and never touches a lock.
NHD_DIGEST=""
if [[ "$HOSTS_ENABLED" -eq 1 ]]; then
    NHD_OUT=""; NHD_VIA=""
    for h in $NHD_HOSTS; do
        if NHD_OUT=$(ssh -o BatchMode=yes -o ConnectTimeout=8 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 \
                -o LogLevel=error "$h" NHD_LANES="$NHD_LANES" bash -s -- "$NHD_LANE" \
                < "${_LIBDIR}/nhd_lane_summary.sh" 2>/dev/null) && [[ "$NHD_OUT" == lane=* ]]; then
            NHD_VIA="$h"; break
        fi
    done
    if [[ -z "$NHD_VIA" ]]; then
        echo "hosts: OFFLINE (no ssh to ${NHD_HOSTS// //}; lane ${NHD_LANE} not read this tick)"
    elif [[ "$NHD_OUT" == *" installed=0 "* ]]; then
        echo "hosts: ${NHD_LANE} lane not installed on GLADE (no state dir; read via ${NHD_VIA})"
    else
        NHD_DIGEST=$(sed -n 's/^image .* digest=\([^ ]*\).*/\1/p' <<<"$NHD_OUT")
        NHD_CUR=$(sed -n 's/^image current=\([^ ]*\).*/\1/p' <<<"$NHD_OUT")
        NHD_GIT=$(sed -n 's/^image .* git_sha=\([^ ]*\).*/\1/p' <<<"$NHD_OUT")
        NHD_CAND=$(sed -n 's/^image .* candidate=\([01]\).*/\1/p' <<<"$NHD_OUT")
        upd=$(grep '^update ' <<<"$NHD_OUT" | tail -1)
        upd_age=$(sed -n 's/^update age=\([0-9]*\).*/\1/p' <<<"$upd")
        upd_out=$(sed -n 's/^update .* outcome=\([^ ]*\).*/\1/p' <<<"$upd")
        upd_detail=$(sed -n 's/^update .* detail=\(.*\)$/\1/p' <<<"$upd")
        upd_str="update never"; [[ -n "$upd_age" ]] && upd_str="update $(fmt_age "$upd_age") ago (${upd_out:-unknown})"
        echo "hosts: lane=${NHD_LANE} current=${NHD_CUR:-?} (git ${NHD_GIT:-?})  ${upd_str}  via ${NHD_VIA}"
        # one line per host: rapid | hourly | daily | weekly, in that order
        awk '
            function fa(s){ if(s<60)return s"s"; if(s<3600)return int(s/60)"m"; if(s<86400)return int(s/3600)"h"; return int(s/86400)"d" }
            $1=="tick" { sub("age=","",$4); sub("steps=","",$7); hosts[$3]=1
                         rec[$3,$2]=sprintf("%s %s %s (%s)", $2, fa($4+0), $5, $7) }
            END { n=split("rapid hourly daily weekly",o," ")
                  for (h in hosts) { line=""; for(i=1;i<=n;i++) if ((h,o[i]) in rec) line=line (line?" | ":"") rec[h,o[i]]
                                     printf "  %-8s %s\n", h":", line } }' <<<"$NHD_OUT" | sort
        sp=$(awk '$1=="spool" { sub("age=","",$4); s=$4+0; a=(s<60)?s"s":((s<3600)?int(s/60)"m":int(s/3600)"h"); printf "%s%s/%s %s", (n++?" · ":""), $2, $3, a }' <<<"$NHD_OUT")
        [[ -n "$sp" ]] && echo "  spool: $sp"
        # Retries hide an ingress dropping connections behind exit 0 (nhd_lane_summary.sh).
        rt=$(awk '$1=="retries" { sub("n=","",$3); t+=$3; s=s (s?" ":"") $2"="$3 } END { if (t) print t, s }' <<<"$NHD_OUT")
        if [[ -n "$rt" ]]; then
            echo "  retries(1h): ${rt#* }"
            (( ${rt%% *} >= 2 )) && warn "collectors retried ${rt%% *} connect(s) to ${INGRESS_HOST} in the last hour: the ingress path is dropping connections (exit 0 hides it)"
        fi
        # verdicts
        rapid_ages=" "   # " host=age host=age " (macOS ships bash 3.2: no associative arrays)
        while read -r kind a b c d e f g; do
            case "$kind" in
                tick)
                    age=${c#age=}
                    case "$a" in
                        rapid)  rapid_ages+="${b}=${age} "; (( age > 720 ))    && fail "rapid tick on $b is $(fmt_age "$age") old (>12m): cron on 'cron' is not reaching $b, or its tick lock is stuck";;
                        hourly) (( age > 4200 ))   && warn "hourly tick on $b is $(fmt_age "$age") old (>70m)";;
                        daily)  (( age > 93600 ))  && warn "daily tick on $b is $(fmt_age "$age") old (>26h)";;
                        weekly) (( age > 691200 )) && warn "weekly tick on $b is $(fmt_age "$age") old (>8d)";;
                    esac;;
                run)
                    [[ "$d" == "exit=0" ]] && continue
                    reason="${f#reason=}"; [[ "$f" == reason=* ]] && reason="${reason} ${g}" || reason=""
                    warn "$a ${d} on $b ($(fmt_age "${c#age=}") ago)${reason:+: ${reason% }}";;
                lock) fail "lock $a held $(fmt_age "${b#age=}") (>60m, no stamp since): a hung job; csgteam's cron mail says so too; never clear it from here";;
            esac
        done <<<"$NHD_OUT"
        rapid_age_of() { local t; t="${rapid_ages#* ${1}=}"; [[ "$t" != "$rapid_ages" ]] && echo "${t%% *}"; }
        while read -r kind h sys a _; do
            [[ "$kind" == spool ]] || continue
            age=${a#age=}; ra=$(rapid_age_of "$h")
            [[ -n "$ra" && "$ra" -lt 720 && "$age" -gt 600 ]] \
                && fail "spool $h/$sys is $(fmt_age "$age") old while rapid ticks run: the collector refuses stale data (exit 2)"
        done <<<"$NHD_OUT"
        for h in $NHD_HOSTS; do
            [[ -n "$(rapid_age_of "$h")" ]] || warn "no rapid tick recorded for $h on the ${NHD_LANE} lane"
        done
        [[ "$upd_out" == failed ]] && fail "last update FAILED (${upd_detail:-no detail}); current left in place. Remedy is csgteam's: ncar-hpc-deploy update --lane ${NHD_LANE} after fixing the cause"
        [[ "$NHD_CAND" == 1 && "$upd_out" != failed ]] && warn "a candidate image is linked without a bless (smoke in progress, or a failed update that left no stamp)"
        if [[ "$BASELINE" -eq 0 && -n "$NHD_DIGEST" && -n "$LASTNHDDIGEST" && "$NHD_DIGEST" != "$LASTNHDDIGEST" ]]; then
            info "lane image changed: ${LASTNHDDIGEST:7:12} -> ${NHD_DIGEST:7:12} (git ${NHD_GIT:-?}); map it like pods: sha="
        fi
    fi
fi

# --- 5. persist state -------------------------------------------------------
NEW_LASTID="$MAXID"; [[ -z "$NEW_LASTID" || "$NEW_LASTID" == 0 ]] && NEW_LASTID="$LASTID"
{
    echo "LASTID=$NEW_LASTID"
    echo "LASTSHA=\"${SHA:-$LASTSHA}\""
    echo "LASTEVICTED=${CUR_EVICTED:-$LASTEVICTED}"
    echo "LASTHITS=${CUR_HITS:-$LASTHITS}"
    echo "LASTMISSES=${CUR_MISSES:-$LASTMISSES}"
    echo "LASTSLOWQ=${CUR_SLOWQ:-$LASTSLOWQ}"
    echo "LASTNHDDIGEST=\"${NHD_DIGEST:-$LASTNHDDIGEST}\""
    echo "LASTLOGBYTES=${CUR_LOGBYTES:-$LASTLOGBYTES}"
    echo "LASTLOGTS=${CUR_LOGTS:-$LASTLOGTS}"
} > "$STATE"

# --- verdict (compact; exit 0 quiet / 1 warn / 2 fail) ----------------------
if [[ $FAIL_COUNT -gt 0 || $WARN_COUNT -gt 0 ]]; then
    echo "  (${WARN_COUNT} warn, ${FAIL_COUNT} fail this tick)"
fi
if   [[ $FAIL_COUNT -gt 0 ]]; then exit 2
elif [[ $WARN_COUNT -gt 0 ]]; then exit 1
else exit 0
fi
