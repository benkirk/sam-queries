# ncar-hpc-deploy

Runs the HPC-host scheduled jobs (job_history ingest, SAM charge summaries,
status collectors) from a **blessed container image** instead of live git
checkouts and conda envs. It uses the published `samuel` image, which already
carries the whole repo, `sam-admin`, `jobhist-sync` and the collectors.
Apptainer runs it on casper and derecho (`module load apptainer`).

The container stays out of sight: `bin/sam-admin`, `bin/sam-search` and
`bin/jobhist-sync` are symlinks to `libexec/wrap.sh`, which dispatches on its
own name. `bin/ncar-hpc-deploy` is the scheduler-facing CLI.

## Lanes

| lane | tracks | writes | cron |
|---|---|---|---|
| `prod` | `:main` | prod SAM, job_history, samuel status | `etc/crontab.prod` |
| `dev` | `:staging` | `sam_dev`, samuel-dev status (no job_history ingest) | `etc/crontab.dev` |

Each lane is a directory under `$NCAR_HPC_DEPLOY_ROOT/lanes/` (by default
this directory; `lanes/` is git-ignored):

```
lanes/<lane>/
  env                 0644, read-only roles for every user and job (etc/env.example)
  env.sam-admin       0640 csgteam (+ setfacl per group): the SAM writer (etc/env.sam-admin.example)
  env.accounting-*    symlinks to env.sam-admin
  env.collectors      0600: status API key, JupyterHub token (etc/env.collectors.example)
  env.quota-upload    symlink to env.collectors: the status API key quota-upload posts with
  env.jobhist-sync    0600: the job_history writer (etc/env.jobhist-sync.example)
  images/*.sif        pulled by digest; 3 kept (NCAR_HPC_DEPLOY_KEEP), always current + previous
  current previous    symlinks into images/; swapped by rename, so a running job is never left without one
  state/              locks, last-run.<job>.<host>, last-tick.<cadence>.<host>, last-digest,
                      last-update (every update run), update-history (each bless, with
                      git_sha=), disk stamps, extract/<image>/ (host-side files cached
                      from the image), spool/<host>/, quota-reconcile/ (reports),
                      quota/desc1_usage.json (Destor's lfs snapshot), quota-upload/ (sent marks)
  logs/<job>/<host>-YYYY-MM-DD.log   one per job; logs/tick/ holds one line per tick,
                                     logs/update/<lane>-DATE.log each update run;
                                     pruned after NCAR_HPC_DEPLOY_LOG_DAYS (90)
```

A tool or job gets `env`, then `env.<tool>` when the user running it can read
that file; the overlay wins on a duplicate key (`libexec/lane.sh::nhd_exec`). The
database grant is the boundary, and the file mode decides who reads which grant,
so any HPC user can run `bin/sam-search` read-only. `sam-admin` and
`jobhist-sync` (`NHD_GATED_TOOLS` in `lane.sh`) refuse to start when their overlay exists but
is unreadable, naming its group. Without an overlay the lane is single-audience
(dev: one 0600 `env`). `NHD_DEBUG=1` prints the layers loaded, never values.
The merged copy goes to a 0600 temp file under `$TMPDIR`, removed when the run
ends. Grants and rollout: `docs/plans/implemented/HPC_LANE_ENV_LAYERING.md`.

## Commands

```bash
ncar-hpc-deploy tick --lane prod hourly                      # what cron calls
ncar-hpc-deploy tick --lane dev daily --list                 # steps for this host and lane
ncar-hpc-deploy run --lane prod accounting-comp --last 2d   # one job: lock + log + exit code
ncar-hpc-deploy run --lane dev collectors --dry-run
ncar-hpc-deploy update --lane prod --smoke-hosts derecho.hpc.ucar.edu
ncar-hpc-deploy status --lane prod
ncar-hpc-deploy rollback --lane prod                         # swap current and previous
ncar-hpc-deploy promote --lane prod lanes/prod/images/X.sif  # manual bless
NCAR_HPC_DEPLOY_LANE=dev bin/sam-search project SCSG0001     # tools through the wrapper
```

`update` resolves the tag's digest anonymously from GHCR and returns if it is
unchanged. Otherwise it pulls to `lanes/<lane>/images/`, points `candidate` at
it, and runs `smoke/smoke.sh` inside it, locally and then on each
`--smoke-hosts` host over ssh. Only a pass moves `current`; `previous` keeps the
image that was current (a `--force` re-smoke of an unchanged digest leaves it
alone). A failure leaves `current` alone, writes
`lanes/<lane>/state/last-update.FAILED`, and exits 2 so cron mails.

The smoke gate is read-only. It checks imports, entry points and
`etc/schedule` (every row names a shipped job), runs a SAM query, and dry-runs `accounting-comp`, `jobhist-sync` and `collectors` against
the lane's real databases and PBS hosts. The `jobhist-sync` step runs only in
a lane with `env.jobhist-sync`. `NCAR_HPC_DEPLOY_SMOKE_STEPS` overrides the
list. Each step runs in its own container, so the job's env overlay applies.

## Cadences

Cron fires a **cadence**, not a job: one line per (cadence, host), calling
`tick --lane L CADENCE`. What each cadence runs is `etc/schedule`, one row per
step (`cadence hosts lanes job [args]`), in file order. The schedule ships in
the image and is read from `current`, so adding a step is a code change that
the `schedule` smoke check gates like any other. A new cadence (say `monthly`)
takes schedule rows plus one cron line per host.

| cadence | prod steps | dev steps |
|---|---|---|
| `rapid` (*/5) | collectors, `jobhist-sync rapid` | collectors |
| `hourly` | `accounting-comp --last 2d` | same |
| `daily` (01:07) | `jobhist-sync daily`, `accounting-comp --last 7d`, `accounting-disk`, `quota-reconcile`, `quota-upload` | the last four |
| `weekly` (Sat) | `jobhist-sync weekly` | none |

- A failed step does not stop the tick. The tick exits with the worst step's
  code, and each failed step prints one stderr line, so cron sends one mail per
  tick listing every failure.
- Each step keeps its own job lock, log and `last-run`. A step whose job lock is
  held (the same job under another cadence) is skipped in `rapid` and `hourly`
  and waited for elsewhere (`NCAR_HPC_DEPLOY_STEP_WAIT`, 1800 s). So daily
  `jobhist-sync` is never dropped because a rapid run held the lock.
- The tick has its own lock, so an overrun skips the next tick of that cadence.
- A cadence with no rows for this host and lane exits 1 with a stderr line: a
  cron line that runs nothing is a misconfiguration.
- `update` stays a separate cron line, because it replaces the image the ticks
  run in.

## Jobs

`jobs/<job>.sh` runs **inside** the image, so a swap moves code and job logic
together. The host side (`libexec/`) only chooses the image, the binds
(`/glade`, plus whichever PBS accounting directory and the `/gpfs/csfs1` and
`/lustre/desc1` mounts exist on this host) and the env.

| job | replaces |
|---|---|
| `jobhist-sync rapid\|daily\|weekly` | hpc-usage-queries `job_history/cron_scripts/*.sh` |
| `accounting-comp [args]` | `scripts/cron/accounting/jobs/run_ncar_accounting.sh` |
| `accounting-disk [args]` | `scripts/cron/accounting/disk/Makefile` |
| `quota-reconcile [--dry-run]` (host `lfs quota` snapshot, then container reconcile) | `reconcile-cs` in that Makefile (now Campaign_Store and Destor) |
| `quota-upload [--dry-run]` | none: posts the reconcile reports to SAMuel |
| `collectors [args]` (host scrape, then container parse) | `collectors/cron_scripts/run_ncar_collectors.sh` |

Two jobs carry their own time limit, inside the container (`timeout`, exit 124),
so a stalled server cannot hold the `rapid` tick lock: collectors 1 min each,
`jobhist-sync` 2 min in `rapid` and 30 min in `daily` and `weekly`. The
accounting jobs and `quota-reconcile` have none. The limit sits in the job, not
in `run_job`: killing the host side releases the lock but leaves the container
running.

The collectors job has a host half. The container can't ssh between hosts
(host-based auth needs setuid `ssh-keysign`) or run the PBS client, so
`prejob_collectors` first has the image print each collector's manifest, and
`collectors/bin/run-manifest.sh` (bash only, extracted from that same image
and cached under `lanes/<lane>/state/extract/`) runs it into
`state/spool/<host>/<system>/`. The container then parses that spool with
`--spool`. Each host collects only itself: casper does `casper` and
`jupyterhub`, derecho does `derecho`. Nothing on the host side reads the git
checkout except `libexec/` itself.

To try a change before its image exists, set `NCAR_HPC_DEPLOY_SRC=<checkout>`.
This binds that checkout's `containers/ncar-hpc-deploy` and `collectors` over
the image's copies (testing only).

## Watching a lane

Everything a watcher needs is a file under `lanes/<lane>/`, readable by any
account in the group; nothing needs the CLI. `status` is read-only (it creates
no directories and says `not installed` for a lane without `lanes/<lane>/state/`), but the
watch reads the files directly, from a laptop, over one ssh hop:
`scripts/lib/nhd_lane_summary.sh LANE` prints one record per stamp with ages in
seconds, and `scripts/cirrus_watch.sh` turns that into its `hosts:` line (the
`watch-prod` skill says how to read it). The signals, in the order to trust
them: `state/last-tick.<cadence>.<host>` (mtime is the heartbeat; `exit=`
is the worst step), `state/last-run.<job>.<host>`, the closing lines of
`logs/<job>/<host>-DATE.log` (the job's own last word, for example
`All fallbacks failed`; a collectors run also logs `prejob <system>: manifest Ns, scrape
Ns (slowest <key> Ns)`, and each spool keeps `<key>.sec` per scraped command),
`state/last-update` (`<ts> unchanged|blessed|failed
<digest>`; before it exists only `update.lock`'s mtime says an update ran),
`lanes/<lane>/state/last-update.FAILED`, a leftover `candidate` link, and any `state/*.lock`
older than `NCAR_HPC_DEPLOY_STALE_MIN` whose stamp is older still (lock files persist
after release; a stamp newer than the lock means the holder finished). The other channel
is csgteam's cron mail: stale locks, lock timeouts on `cron`, and every non-zero step.

## Install

1. As csgteam, update the checkout at `/glade/u/apps/opt/sam-queries` (the
   `NHD=` path in both crontabs) and write the lane's env layers
   (§ Lanes, modes as listed). Do not set `NCAR_HPC_DEPLOY_SRC`.
   **After every pull, also run `make bytecode` there as csgteam.** The same checkout is the
   users' conda install, and they cannot write `src/__pycache__`. Until csgteam recompiles,
   every module a pull changed is compiled again on every user run. Its install-root `.env`
   (0644) holds the readers from `lanes/prod/env` in python-dotenv syntax, so change the two
   together (`docs/plans/implemented/HPC_LANE_ENV_LAYERING.md` § 6).
2. `bin/ncar-hpc-deploy update --lane <lane> --smoke-hosts derecho.hpc.ucar.edu`
3. Merge `etc/crontab.<lane>` into csgteam's crontab on `cron`. For prod, remove
   each host-checkout entry it replaces in the same edit; dev replaces none.

Ordering: a lane's image must carry this directory. Until the change that adds
it has reached the lane's tag and CI has published that image, `update` fails
its `jobs-shipped` smoke step, and only `NCAR_HPC_DEPLOY_SRC=<checkout>` can
run the jobs. Dev (`:staging`) therefore goes live one promotion before prod.

Gotchas:
- `--cleanenv` means only the lane env and what `nhd_exec` names reach the
  job: `NCAR_HOST`, `TZ` (default `America/Denver`), the `NHD_*` paths and
  `MPLCONFIGDIR`. The image's own clock is UTC.
- `--env-file` expands `$NAME` even inside single quotes, so a password with a
  `$` is written `\$`. Each layer sets final names: a `${VAR}` alias resolves when
  its own line is read, before a later layer can change `VAR`.
- `jobhist-sync` only checks the schema; a sync or `--dry-run` against a
  schema that is behind exits 2 with "run `jobhist-sync --init-db`". Run that
  once per schema change as the DB owner (`postgres`), outside the lanes.
- A skipped run is normal for an overrun and is only logged; a lock held longer
  than `NCAR_HPC_DEPLOY_STALE_MIN` (60) minutes is reported on stderr every
  tick, so a hung job mails rather than silently starving its successors.
- Locks are POSIX (`fcntl`) locks taken by `libexec/lock.py`, which then execs
  the locked command. `flock` is node-local on GPFS, and `ssh casper` lands on
  any login node, so a flock on `lanes/` would not exclude a run on another node.
  A locked command must not open and close its own lock file in-process:
  closing any descriptor on it releases the lock.
- The crontabs also flock each line on the `cron` host. A firing waits just under
  its interval for the previous ssh, then mails, so a hung remote run is reported
  even though it never reaches the lane's stale-lock check.
- `accounting-disk` stamps a usage file once `sam-admin` has consumed it, even
  on exit 2. Exit 2 means an unexpected gap (no project, no account or an unknown
  user) or a file `sam-admin` could not read or refused, such as an unknown column
  count; it still mails once and the log names the cause. Known-unowned
  filesets, unlinked directories and system accounts are reported and exit 0.
  Reloading the same file would repeat the same rows; to rerun one, delete
  `lanes/<lane>/state/disk-<key>.stamp`.
- `quota-reconcile` runs right after `accounting-disk` and is report-only. It reconciles
  SAM's disk allocations against Campaign_Store's `cs_usage.json`, the newest
  `acct.glade` file and Destor's live quotas. Each source writes
  `state/quota-reconcile/<resource>.<key>.<date>.json` plus a `.latest.json` link, and
  the log shows each category count with its change since the previous report.
  - Destor's quotas come from `lfs quota -q -p <pid> /lustre/desc1`, which works
    unprivileged. The image has no `lfs`, so the host half (`prejob_quota_reconcile`)
    runs `libexec/lustre_quota.py` over hdig's `desc1_projects.json` first and writes
    `lanes/<lane>/state/quota/desc1_usage.json` in `cs_usage.json`'s shape. Any failed
    pid leaves the previous snapshot, and the host half never fails the job: the report's
    `snapshot_date` and the drift task's staleness guard show a stale one. The weekly
    `acct.desc1` file stays the disk ingest's usage source only.
  - A source reruns only when its file is newer than its last report: daily for the
    JSON sources, weekly for the acct file.
  - Writes are blocked three ways. The job takes no argument but `--dry-run`, JSON mode
    refuses the write flags, and with no `env.quota-reconcile` overlay it runs on the
    read-only role. Do not add that overlay.
  - `--verify-paths` is added when the filesystem mount is bound.
  - Reports are pruned after `QUOTA_REPORT_DAYS` (90). To rerun a source, delete its
    `.latest.json`.
- `quota-upload` follows and POSTs each `.latest.json` SAMuel has not received to
  `/api/v1/status/quota-reconcile`, with the status API key from `env.quota-upload` (a
  symlink to `env.collectors`). A report is marked sent in `state/quota-upload/<tag>` only
  on success, so a failed upload retries on the next run, and a report rewritten since its
  mark (a same-day rerun) is sent again, replacing SAMuel's copy. A report with no `source_key`
  (written before the upload job) is skipped, not failed, and a link whose report was
  pruned is skipped. SAMuel keeps one report per
  resource, source and snapshot date for its storage quota drift task.
- The `accounting-comp` smoke step runs the job's fallback ladder with
  `--dry-run`, and `--skip-errors` still exits 2 when rows were skipped. A bad
  data day therefore fails every candidate, but the same data is already
  failing prod's hourly job, so fix the data rather than the gate.
- The collectors spool lives under `lanes/<lane>/state/` on shared `/glade`, deliberately:
  node-local disk on a shared login node is scarce. Each derecho capture is about
  43 MB (mostly `qstat -f -F json`); two are kept, and a new one is written every
  5 minutes. Possible future change: a node-local spool, since the scrape and the
  parse always run on the same host.
