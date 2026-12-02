---
name: watch-prod
description: >-
  Watching the production SAM (samuel) release on nwc1 for anomalies on a
  recurring tick. Load before starting or resuming a prod-watch loop to run
  scripts/cirrus_watch.sh, read and classify what it reports (XRAS action_log
  rows, web/latency/cache/CronJob signals), and (re)start the Claude-side tick
  timer without spawning a duplicate — so a real regression is caught and a
  quiet hour stays one line.
---

# Watch production

An ordered procedure for keeping an eye on the public `samuel` release
(namespace `sam-queries`, cluster `nwc1`) between deploys. The mechanics live in
`scripts/cirrus_watch.sh` — a read-only *delta* tick. This skill carries the
judgment the script can't: what a line means, what to flag vs let ride, and how
to run the recurring wake without piling up duplicate timers. For samuel-dev
(`--env dev`), the `watch-dev` skill carries the differences.

Work top to bottom. Step 1 runs a tick; steps 2–6 read it; step 7 schedules the
recurring wake; step 8 is the traps.

## 1. Run a tick

```bash
scripts/cirrus_watch.sh                 # one tick; prints only what changed
scripts/cirrus_watch.sh --reset-baseline   # seed a fresh baseline, no report
```

Prerequisites: the VPN is up (the script TCP-probes the prod DB first and exits
cleanly if it can't reach it — VPN down is not a prod fault), `kubectl` targets
the `nwc1` context (pass `--context nwc1` if it isn't your current one), and a
read-only prod DB credential is available (mysql reads `~/.my.cnf`
automatically, else set `SAM_DB_USERNAME`/`SAM_DB_PASSWORD`). Exit code is
`0` quiet / `1` warn / `2` fail, so a scheduler can alert on it. State (the
last-seen XRAS id, image sha, and Redis counters) lives outside the repo under
`$XDG_STATE_HOME/sam-watch/`.

The first line after the header, `http: ready …`, is the outside-in
`/api/v1/health/ready` read over HTTPS: FAIL on non-200 or `sam` unhealthy, WARN
on `degraded` (a secondary bind down, still serving — correlate as in §2).

**Report only what changed since the last tick.** A quiet tick is one terse
line per section; escalate a *trend across ticks*, not a single outlier.

## 2. The web line

Steady state is one line. Raise it only on a real signal:

- **5xx > 0** — server errors (the script FAILs). Classify before escalating:
  a burst of `GET /api/v1/health/ready → 503` from `kube-probe` is the
  readiness probe, and since #556 it fires **only** when the `sam` bind is
  down. A csg-postgres roll or failover now shows as `readiness degraded
  (still serving)` WARNINGs in the pod log and a `degraded` `/ready` body,
  with zero 5xx (measured 2026-09-13: <1 s for a switchover, ~16 s for a
  failover — `docs/plans/implemented/CNPG_ROLL_RESILIENCE.md`). A readiness 503 whose run
  line shows `sam=…ms/1q` succeeding means that fix regressed. Correlate any
  status-DB blip with the peer repo's `cnpg_watch.sh` (a `FAILOVER: primary
  X → Y` line during a known roll is the switchover).
- **p95 > 4000ms** — latency regression.
- **4xx > 40%** of requests — heavy probing/scanning. A burst that is all
  404/405 from one anonymous scanner (WordPress, PHP, `.env` families) with
  nothing on a probe path answering 2xx is a WARN to name in one line, not
  escalate; escalate a scanner that recurs across ticks or that finds a 2xx.
  `404 top: <ip> (<n>)` names the address (20+ 404s in the window; private and
  loopback addresses are never named); a recurring one goes on known-open by IP.
  404s never reach Flask-Limiter, so no scanner is throttled: the accepted policy
  (2026-11-26).
- **`client IP collapsed`** (WARN): 20+ requests, none from a public address, so
  per-IP tiers share a bucket. Expected on an nginx fallback; on Traefik the load
  balancer stopped preserving the source: escalate. First read the internal-address
  count: one 10.x user alone in a quiet dev window is not a collapse.
- **a probe-path hit** (`/.env`, `/wp-login`, `.php`, `/actuator`, …).
- **a NEW slow (>5s) endpoint.**
- **a query-count hit** — the `queries(>=200)` warn and its `↳` lines. The
  guard sums the run line's `<db>=Xms/Nq` counts; a request over the
  threshold is an N+1 shape whatever its latency (895 statements at 2 s
  passes the slow gate). Read count against time: many cheap statements is
  an N+1 (an eager-load fix, e.g. the Project Directories card, #547), a few
  slow ones is a heavy query (a different lever). Known N+1-shaped routes are
  listed with their PR once fixed; re-flag one only if it comes back. The
  status collector's `POST /api/v1/status/<system>` is exempt by default
  (`WATCH_QUERY_GUARD_IGNORE`): it writes one row per queue/node/job per
  snapshot, ~1.2–1.5k statements on the status DB in ~0.2 s — a write
  fan-out by design, not a read N+1.

**Who took the hit.** The run line's `who=` token names the actor:
`who=apikey:<name>` is a machine poller (SSG, XRAS, the collectors),
`who=user:<username>` a human session; no token means unauthenticated. The
`↳ split` line carries it when every slow hit shared one actor. Weight a slow
endpoint by who paid for it — a 6 s fstree call from the SSG poller is the
known profile, the same call from a human is a user-facing stall — and read
`who=` before calling a 4xx spike an anonymous scanner.

**Known-slow — do NOT re-flag:** `directory_access` ~6.9s, `fstree/Casper`
~3s DB plus an app-side tail that amplifies under load (measured; the old "~1.7s"
was optimistic). Both were investigated (the fstree tail is DB-bound and accepted while it
holds about 4 s cold; `directory_access` has no prod figure since #492's rewrite):
`docs/plans/implemented/FSTREE_LATENCY_INVESTIGATION.md`. So don't re-diagnose from scratch;
flag only a *material, sustained* worsening (running >5s across several
consecutive ticks, not one spike). The script prints this reminder under the slow
line for exactly this reason.

Also flag a **pod restart** or an **image-sha change** (a deploy) — the script
warns on both, comparing the sha to the last tick.

**The `load:` line + `split` (attribution).** Each tick prints a
`load:` line — `dbload:` (`threads_running` / `conns` / `slow_q` Δ from the
read-only `hpc-reader` `SHOW GLOBAL STATUS`) and `podcpu:` (`kubectl top`,
sum/max millicores across the webapp pods). On a slow (>5s) window the script also
prints a `↳ split` from the per-request tokens the app logs (`cpu=`, one
`<db>=Xms/Nq` per database TOUCHED — `sam` / `status` / `jobhistory` / `fsscans`
— and `pool=` when non-zero): `total ~= cpu (compute/GIL) + Σ per-DB query wait
+ pool (connection checkout) + rest (GIL/pool-not-attributed)`. The split names
the dominant database. Read it:

- **a named DB dominates** (e.g. `jobhistory≈99%`, `sam≈97%`) → that database is
  the cost. The lever is on that store: `jobhistory` / `fsscans` are the plugin
  CNPG databases, `sam` is the primary application DB, `status` is system_status
  — not "Postgres" generically.
- **large `cpu` share** → app compute — matplotlib render / Python aggregation
  (the GIL-bound path); fix is warming / render-trim.
- **large `pool` share** → connection-checkout wait (a `/health/ready` stall
  reads like this) → the pool/sizing lever.
- **`rest` dominates** → the request was *waiting* (GIL contention or pool
  checkout not otherwise attributed), not computing → the sizing lever
  (workers/pool/HPA).

⚠️ The `↳ split` tokens are **per-request accurate**; `dbload:`/`podcpu:` are
**point-in-time snapshots at tick time** and may not coincide with the slow
request's moment — trust the `split` for attribution, treat the snapshots as
ambient context. (`cpu` and the per-DB figures overlap slightly — result-parsing
CPU counts in both — so the split is approximate.)

## 3. The XRAS action_log line

`xras: quiet (still #N)` is the normal case. On new rows the script prints the
table and flags any non-2xx. Classify each non-200 by its `err`/`status`:

| Signature | Classification |
|---|---|
| a mnemonic-code error | tie-break / data — an org→mnemonic ambiguity |
| "no current institution/organization" | upstream affiliation gap (George's area) |
| "Cannot find contract" | the sweep makes NSF contracts (#924), so: non-NSF, a sweep refusal, or a post ahead of the sweep (§4) |
| "Username … is missing" (`-user-<hex>` placeholder) | accounts-needed / unreconciled identity |
| a `rechecked` row | would-succeed now — **"ready for XRAS re-push"** |

Processed (2xx) rows → one line. Keep the "known-open, don't re-flag" list
(unresolved XRAS rows, a stale Job, a scanner already named) in
`$XDG_STATE_HOME/sam-watch/known-open` (one item per line, `#` comments; dev's is
`known-open-dev`). The tick prints it back under its header, so edit the file as
items come and go. Never write the list into a timer's prompt: the prompt outlives
the item, and a deleted Job stayed "do not re-flag" for the life of one timer.
The `ldapsync:` line is the LDAP sync daemon's calls since its 2026-11-02 repoint; any
5xx FAILs. Read it with `watch-tomcat` §4.
The `tickets:` line: open `external_ticket` rows and the oldest read (60-80m is normal); a WARN (over 180m) means the hourly refresh is stopping, and `account_requests_reconcile`'s message says why.

## 4. The daily full sweep is expected

`xras_sweep` (a task, not a CronJob) runs `active` hourly plus quarter-hourly 08:15–17:45 MT
weekdays, and one `full` pass at **10:07 UTC (04:00 MDT)**: ~35–100s EXPECTED, flag only a fail
or no return to `active`. History: `sam-admin --format json tasks --history --task xras_sweep`.
`detail.contracts`: `created`, `planned[].pi_is_user` (false = new contact), `refused`; `error`
FAILs. `detail.index_merge`: every request `changed` each pass = `line_digest` churn (flag);
steady `deferred` = `LIGHT_MERGE_MAX` binds. `manual` + `runner_id webapp:<user>` = Sweep now.

## 5. The samuel-tasks CronJob — report, never touch

The `tasks:` line reports the dispatcher's liveness: `suspend`,
`lastScheduleTime` age (stale past ~25 min — one 15-min wake plus slack — means it has stopped waking), and failed
Job count. On a wedged state the script FAILs/WARNs and **prints** the manual
remedy — it never runs it:

```bash
kubectl -n sam-queries create job --from=cronjob/samuel-tasks samuel-tasks-manual
```

Re-triggering is a human decision (Ben owns deploy mechanics). It is *safe*
where it matters — the `task_run` ledger's UNIQUE `(task_name, occurrence_key)`
dedups a duplicate dispatch to a no-op — but **deleting a running mail task**
(`expiration_notices`, `xras_notices`) is UNSAFE: killing it mid-send lets the
next dispatch reclaim the lease and double-mail every PI. So: report it, hand it
off, don't automate it.

## 5a. The logs line: the log archive

`logs: off` means the archiver is not deployed in this env (`logArchiver.enabled`, dev
first): not a finding. Deployed, it reads `logs: 412 files 38.2MB  vol 2% of 4.9GB  newest
12s ago  oldest 2026-11-26  growth +5.1 MB/day` (`docs/plans/implemented/DURABLE_LOGS.md`).

- **growth above 50 MB/day** (WARN; about 5.5 is normal): a verbose logger. The WARN names
  the largest live file, which is that pod. Report it; **never delete archive files from the
  watch**. A roll gzips the old pods' files, so the next tick reads low or negative.
- **volume** WARNs at 60% full and FAILs at 85%; at 90% the archiver prunes oldest-first, so
  an `oldest:` date that jumps forward is retention shrinking.
- **`not answering`, or `newest` over 15 min old on prod** (WARN): the archiver is down or not
  copying and the loss window is open (a pod deleted meanwhile is gone). Hand it to Ben.

## 6. The hosts line: the HPC lanes on GLADE

`hosts:` reads the `ncar-hpc-deploy` lane that feeds this env (prod tracks `:main`,
dev `:staging`; `containers/ncar-hpc-deploy/README.md` § Watching a lane) over one
ssh hop to casper or derecho. The tree is on shared `/glade`, so one hop reads both
hosts. ssh is optional: `hosts: OFFLINE` means no host answered (`BatchMode`, so a
Duo prompt cannot hang the tick), not a fault. `--no-hosts` skips the hop.

```
hosts: lane=prod current=samuel-main-<digest12> (git <sha>)  update 5h ago (unchanged)  via casper
  casper:  rapid 2m exit=0 (collectors=0,jobhist-sync=0) | hourly 25m exit=0 (accounting-comp=0) | daily 22h exit=0 (…)
  spool: casper/casper 2m · casper/jupyterhub 2m · derecho/derecho 2m
  retries(1h): casper=1 derecho=2 jupyterhub=0
```

- **rapid** fires every 5 min on both hosts: older than 12 min is a FAIL (cron on
  `cron` not reaching the host, or a stuck tick lock). hourly > 70 min, daily
  > 26 h, weekly > 8 d are WARNs. A host with no rapid record at all is a WARN.
- **exit≠0 on a run** is a WARN with the job's own last line (`reason=`), e.g.
  `All fallbacks failed` after `Skip: User '<u>' (no uid) not found in SAM`:
  a data gap in SAM, not a deploy fault. Hand the user list to the accounts team.
- **update** is the image swap: `unchanged` daily on prod (06:32) and hourly on
  dev (:47) is the quiet case; `failed` FAILs and names the smoke step; the git
  sha maps to the `cirrus`/`cirrus-dev` pin like `pods: sha=`. A leftover
  `candidate` without a bless is a WARN.
- **a lock older than 60 min with no completion stamp since** FAILs: a hung job (lock
  files persist; a stamp newer than the lock means it finished). csgteam's cron mail agrees.
- **retries(1h)**: collector connect retries, shown when non-zero, 2+ WARNs. A retry exits 0, so it is
  the early sign of a flaky ingress (1-4/h per host for 36 h before the 2026-11-21 outage).
- **Never run a deploy subcommand or clear a lock from the watch.** Same rule as
  the CronJob: report it, hand it to Ben, `ncar-hpc-deploy` is csgteam's.

## 7. Scheduling the recurring wake ("restart only if necessary")

The tick repeats on a **Claude-side timer** (a scheduled cron, or a `/loop`),
NOT a cluster CronJob — the remote cron is hands-off (step 5). Cadence ~30 min.

**Before starting a watch timer, check one isn't already running, and only
(re)start if none is live** — never spawn a duplicate:

1. `CronList` (or check `/tasks`) for an existing watch cron/loop.
2. If one is already scheduled and healthy, leave it — do nothing.
3. If none exists (or it died), start one: a `CronCreate` cron at ~30-min
   cadence (or `/loop` in dynamic mode) whose prompt runs `scripts/cirrus_watch.sh`
   and reports only the deltas per steps 2–6.

When samuel-dev is watched too, the **same** timer runs both ticks
(`scripts/cirrus_watch.sh --context nwc1` then `--env dev`) and reports one line
each; a second timer for dev is a duplicate, not a pair. The known-open list
belongs in the state-directory file (step 3), not in the prompt. Legacy SAM rides the
same timer too: `scripts/tomcat_watch.sh` after the dev tick (`watch-tomcat` skill).

A dropped VPN makes a tick a clean no-op (step 1), so the timer survives an
overnight VPN outage without alarms.

## 8. Traps

- **VPN preflight is load-bearing.** A fully-down VPN blackholes DNS/SYN and the
  mysql/kubectl connect timeouts don't cover it (a bare run once took ~1000s).
  The script probes TCP first and exits 0 with `OFFLINE:` — that is not a prod
  fault.
- **`kubectl logs -l <sel>` defaults to `--tail=10` per pod.** The script passes
  `--tail=-1`; without it the web section silently undercounts to ~10 lines/pod.
- **The Redis eviction delta is the real cache signal**, not the memory percent.
  With `allkeys-lru`, `evicted` rising between ticks means live entries are being
  dropped — raise `cache.maxmemoryMB`. A missing INFO field (db1 is absent when
  the ratelimit DB is empty) must not abort the run.
- **The prod DB is the production MySQL VM itself — there is no read replica.**
  The tick reads it through the read-only `hpc-reader` credential; the XRAS read
  is a `SELECT`; never add a write path here. Because it is the live server,
  `dbload: slow_q(Δ)` counts every client of it (backups, other tools, the
  webapp's write user) — a delta with no slow samuel request in the window
  points away from SAM.
- **State lives outside the repo.** Don't commit a state file; `--reset-baseline`
  re-seeds it after a long gap so historical rows aren't reported as new.
