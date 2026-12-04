# Storage quota drift: detect, ticket, close the loop

**Status: in progress since 2026-11-30.** The build session's input; ticked below as
each piece lands.

## Progress

- [x] Phase 0.0 baseline: Ben refreshed local dev from prod (2026-11-30)
- [x] Phase 0.1 `01_link_directories.sql`: 224 links (182 reopen, 10 rename, 32 create) applied on prod 2026-12-01, open-ended (Ben; expiry is tracked by allocations)
- [x] Phase 0.2 `02_add_missing_allocations.sql`: 5 allocations at the current quota applied on prod 2026-12-01 (UCNN0051 as a record at its original dates); UNYU0008 left for HSG to remove, NSAP0003 Quasar deferred
- [x] Phase 0.3 `03_accept_old_drift.sql`: 6 accepted to the quota, 13 never-used allocations ended 2026-11-30, P48500028's hap link reopened (applied on prod 2026-12-01); 11 left for Ben's manual HSG ticket
- [x] PR B: report storage and upload endpoint, #983 (the item lifecycle column is `status`:
  pending, filed, resolved; items also carry `shape` and `prior_ticket_key`)
- [x] PR A: lane and CLI (live Destor, facility, upload), #984
- [x] PR C: the task, in shadow (`SAM_TASKS_STORAGE_FACILITIES=UNIV,WNA` ships here, so the
  shadow detail is what arming would file; PR D flips the lever and sets the request type)
- [x] PR D: arm production, #993 (RC "General help" 31, label `sam-storage-quota`; prod's `accounting-disk` passes `--reconcile-directories`)
- [x] PR F: the actions API for HSG, in two PRs, F0 (one drift read, #989) then F (#991,
  follow-up #996); plan: `docs/plans/STORAGE_QUOTA_API_HANDOFF.md`
- [x] PR E: `sam-admin storage drift` (`--report FILE` reads one report without the status DB)
- [x] The queue, #998: a digest is filed with Component NUSD like every RC request, then set to
  HSG by one edit (`JIRA_STORAGE_QUOTA_COMPONENTS`); the other three kinds belong to NUSD
- [x] The update comment, #1006: a partial match also lists what is still open on the ticket
  (armed soak, 2026-12-02/03: HSG read a matched-only comment as done and closed RC-41142 with
  4 of 11 items open; they were asked again on RC-41165)
- [ ] The close timing rule: a closed ticket's rows hold, posting nothing, until a report read
  after its `closed_at` (`unseen_closes` in `src/sam/queries/storage_drift.py`); then a match
  resolves `matched` and a difference `ticket_closed`, asked again. RC-41165 closed 11:21 on
  2026-12-04, judged at 11:30 on the 11:05 read, so its 5 fixed items were re-filed as RC-41183.
  After it ships: the watcher confirms the next close between :05 and :30 files nothing
- [ ] After #998 reaches prod: read the next digest's Jira history for a Component change by
  `rc-sam-bot` (its right to edit Component is inferred from its label edit on RC-41142)

## Fix later (another branch)

- [ ] 2026-12-04, `day_ticket()` in `src/scheduling/tasks/storage_quota_tickets.py`: one digest
  per resource per day opens a new ticket while an earlier day's is still open (armed soak:
  RC-41142, RC-41157 and RC-41165 within three days)
- [x] (sweep 40, #999) 2026-12-01, `src/webapp/utils/config_inspect.py` and `configuration_card.html`: the Admin
  Configuration card reads the webapp's environment, so the task-filed kinds (`storage_quota`,
  `xras_request`) show the webapp defaults (type 20, `sam-account-request`), and a kind's
  components are shown nowhere

## Working agreements

- Branch each PR from `origin/staging`; PRs target `staging`; one PR per item above.
- **Review at every PR**: once a PR is open, message the peer session `SAMuel-reviewer`
  (SendMessage) asking it to run its `pr-review` skill on that PR number. Wait for its
  findings; Ben picks what lands; land picks as one commit per finding.
- Phase 0 scripts stay untracked in `utils/one_off/storage_drift/`. Ben runs everything
  that touches prod, GLADE (the lane checkout pull) or `make clone`: stop and prompt him.
- Read `.claude/rules/notify-and-tasks.md`, `cli.md`, `testing.md`, `webapp-api.md` and
  `orm.md` before the PR that touches their area; name them in any subagent brief.
- The laptop `.env` arms live Jira: set `TICKET_PROVIDER=dry-run` before any local smoke
  of a filing path.
- Comment budget (CLAUDE.md §12), American spelling, no skip-ci tokens in any commit
  or PR text.

## Context

Campaign_Store and Destor quotas are set by hand by HSG, so they drift from SAM's
allocations. A report-only lane job (`quota-reconcile`, #840) already compares the two
daily on Casper, but nobody reads its reports, nothing tells HSG, and it has no facility
filter. This sprint clears the standing backlog, then turns the daily report into a
steady rhythm of digest tickets to HSG for recent allocation changes, with SAM tracking
each item until the quota matches.

Production today (Campaign_Store, 2026-11-30 report): 500 matched, 13 quota mismatches,
41 allocations with no quota (39 UNIV, 1 WNA), 130 quotas past allocation end (92 past
90 days, 7,366 TiB), 5 quotas with no allocation, 199 unlinked directories, 8 filesets
with no project. Destor: 13 matched, 0 mismatches, WYOM0275 has a quota and no allocation.

## Decisions (Ben, 2026-11-30)

- The lane uploads its report to SAMuel; a k8s scheduled task files the tickets.
- One digest ticket per day per resource, not one per project. The task runs hourly in
  business hours (HSG's quota file refreshes hourly) and comments later same-day items onto
  the day's ticket (Ben, 2026-11-30, revising "one per run" with a daily run).
- Ticket only "quota differs" and "allocation has no quota", and only for recent changes
  (90 days). Older drift is a SAM-side review list. Expired quotas are reported only,
  split by the 90-day access policy; cleanup tickets are a later phase.
- The tooling covers every facility; what runs automated is a lever. Production starts
  with UNIV and WNA because their projects are flat. CSL and the labs allocate over
  project trees (one allocation, several filesets across child projects), which makes
  the ask to HSG harder to state; whether those are ever ticketed automatically is open.
- Destor's quota source is live `lfs quota`, first-class and daily. The weekly
  `acct.desc1` file stays the usage source for the disk ingest only; the lane stops
  reconciling Destor quotas from it.

## The rules

| Report category | Condition | State | What happens |
|---|---|---|---|
| quota_mismatch, allocation_without_quota | amount held ≤ 90 days | `ticket` | joins the next digest |
| same | amount held > 90 days | `review` | never ticketed; fix in SAM |
| quota_after_expiry | ≤ 90 days past end | `in_grace` | expected, counted |
| quota_after_expiry | > 90 days past end | `past_grace` | counted; later phase |
| everything else | | reported | Phase 0 |

- **Amount held since**: the date the account's active amount took its current value,
  looking back through same-amount renewals and date-only extensions (a renewal is a new
  allocation row, so the item key is the account, not the allocation).
- **Item key**: `(resource, account_id, target TiB)`. A changed target supersedes the item.
- **Shape**, carried on every item for every facility: `single` (one project, one
  fileset), `multi_fileset`, or `subtree` (the allocation covers filesets of descendant
  projects, as the reconcile's roll-up already computes). Inheriting (shared) allocations
  stay skipped, reconciled through their master. A `subtree` item states the subtree
  total against the sum of its filesets' limits and lists each fileset; it names no
  per-fileset target, because the split is the lab's to decide.
- **Automation scope** is one lever, `SAM_TASKS_STORAGE_FACILITIES` (empty = all). An
  item outside it is still derived, listed and counted; it is only never filed.
- **Grace**: reuse `ACCESS_GRACE_PERIOD` (`src/sam/queries/directory_access.py`),
  recomputed from `last_end_date` at read time.
- **Sources the task trusts**: Campaign_Store `glade-json` (`cs_usage.json`, lists empty
  filesets); Destor `desc1-json` (`desc1_usage.json`, live `lfs quota`). Both refresh
  daily. The weekly `acct.glade` report stays report-only.

## Phase 0: clear the backlog in SAM (one-off SQL, first deliverable)

Claude writes the scripts; Ben applies them to prod. They live untracked in
`utils/one_off/storage_drift/` and follow `scripts/repair/reconcile_fy27_renew_gap.sql`:

- STEP 0 pre-check with expected row counts, `START TRANSACTION`, the writes, a verify
  step, an explicit `COMMIT`, and a documented UNDO.
- Rows are addressed by natural key (projcode + path, projcode + resource), never by ids
  from the local snapshot, and every write is idempotent (rerun = 0 rows).
- Generated from the latest prod report, rehearsed on local 3306, then handed over. After
  applying, Ben confirms the persisted rows (the piped-file rollback trap).

0. **Baseline**: Ben refreshes the local dev database from prod (`make clone`) so the
   scripts are generated and rehearsed against current data (the local snapshot is from
   2026-11-03 and lacks 14 of today's findings). The rehearsal's row counts then become
   the STEP 0 expectations Ben sees on prod.
1. **Unlinked directories** (`01_link_directories.sql`, from the report's
   `unlinked_directory` items): `project_directory` reopen (`end_date = NULL`), rename
   (exact-case `directory_name`, then reopen) and create (insert with `start_date` = now).
   Campaign_Store 177 / 10 / 12; Destor 1 / 0 / 6. Same three actions as
   `_reconcile_directories` (`src/cli/accounting/disk_ingest.py`).
2. **Quota with no SAM allocation** (`02_add_missing_allocations.sql`): UCSD0083,
   UWAS0183, UCNN0051, UNYU0008, WYOM0270 (Campaign_Store), WYOM0275 (Destor), NSAP0003
   (Quasar ingest gap). Ben marks each add-in-SAM or ask-HSG-to-remove. An add writes the
   account if missing, lead and admin `account_user` rows (membership invariant), the
   allocation at the quota's size, and its `NEW` transaction; the verify step checks
   replay == amount and the lead/admin rows.
3. **Old drift** (`03_accept_old_drift.sql`): Claude first produces a worksheet of the
   `review` lines (mismatch or no quota, amount held > 90 days; all facilities) from the
   prod report. Ben marks each: accept the quota, end the allocation, or leave for a
   manual HSG ticket. Accept = `allocation.amount` plus an `ADJUSTMENT` row carrying the
   delta; end = `end_date` plus a zero-amount `ADJUSTMENT`. Each is tagged
   `[REMEDIATION <date>]`, with replay == amount verified. A master with inheriting
   children is excluded from the SQL (the cascade is `update_allocation`'s) and goes
   through `--update-accounting-system --project` once PR A lands.
4. **Filesets with no project** (`cesm_cmip`, `work`, `hap`, `cesm_community`, `ATEC`,
   `glens`, `flash_test`, `jamtest`): once Ben names an owner, a `project_directory`
   insert in script 01's style. Not UNIV/WNA; not blocking.

Steps 1 and 2 land before PR D so the first digest is not padded with SAM-side gaps.

## PR B: store reports (status DB + endpoint)

- `src/system_status/models/quota.py`: `QuotaReport` (resource, source_key, `timestamp`,
  snapshot_date, counts, body as Text with a MySQL `MEDIUMTEXT` variant; unique on
  resource + source_key + report date) and `QuotaDriftItem` (resource, account_id,
  projcode, facility, category, sam_tib, quota_tib, target_tib, state, ticket_key,
  first_seen, filed_at, last_seen, resolved_at, resolution). No status-side id goes into
  any SAM key.
- `migrations/system_status/versions/0008_quota_report.py`; export both models in
  `src/system_status/models/__init__.py`; add `QuotaReport` (only) to `SNAPSHOT_TABLES`
  in `src/system_status/retention.py`.
- `POST /api/v1/status/quota-reconcile` in `src/webapp/api/v1/status.py`, same
  `@api_key_required(Permission.MANAGE_SYSTEM_STATUS)` as the collectors; upsert plus a
  `latest_report(resource, source_key)` query in `src/system_status/queries/`.
- Tests: `tests/api/test_status_endpoints.py`, `tests/unit/tasks/test_task_cleanup_status.py`;
  `tests/integration/test_alembic_migrations.py` covers parity.

## PR A: lane and CLI (live Destor, facility, upload)

- **Destor quotas from live `lfs quota`, first-class.** `lfs quota -q -p <pid>
  /lustre/desc1` works unprivileged on Casper and Derecho, and
  `/glade/u/hdig/gladequota/desc1_projects.json` maps pid to path.
  - *Snapshot file.* `lfs` is not in the image, so a host half `prejob_quota_reconcile`
    in `containers/ncar-hpc-deploy/libexec/ncar-hpc-deploy` (pattern: `prejob_collectors`)
    runs a new `libexec/lustre_quota.py` (Python 3.6-compatible, as `lock.py`). It writes
    `$NHD_STATE/quota/desc1_usage.json` atomically, in `cs_usage.json`'s shape: `date`,
    `paths.desc1.{pid: path}`, `usage.FILESET.{pid: {limit, usage, files}}` in KiB. So
    Destor has the same kind of artifact Campaign_Store has, readable by any tool.
  - *Failure.* The host half never returns nonzero (a Lustre hiccup must not block the
    Campaign_Store report); it leaves the previous snapshot, and the reconcile's
    snapshot-age check plus the task's 3-day staleness guard report it.
  - *Reader.* New `src/cli/accounting/quota_readers/lustre.py` (`LustreQuotaReader`,
    sibling of `GpfsQuotaReader`: tolerate a `*` over-quota mark, limit 0 = no quota,
    `mount_root='/lustre/desc1'`), registered as Destor's JSON reader in
    `get_quota_reader`. `sam-admin accounting --reconcile-quotas desc1_usage.json
    --resource Destor` then works anywhere, including a laptop with a copied file. The
    test asserting that a Destor JSON raises `NotImplementedError` flips.
  - *Lane.* In `jobs/quota-reconcile.sh` the MAP row `desc1 Destor acct` becomes
    `desc1-json Destor json` reading the snapshot, daily. `AcctQuotaReader` stays
    registered for Destor (a by-hand cross-check), but the lane no longer runs it.
- **Report fields** in `src/cli/accounting/quota_reconcile.py`, additive only (jobhist
  envelope lockstep): `facility` per item (`Project.facility_name`), `account_id`,
  `generated_at`, `source_key`. New `--facility` and `--project` filters (repeatable) in
  `src/cli/cmds/admin.py`, applied to the report and to both write flags.
- **Upload.** New `jobs/quota-upload.sh` and `etc/schedule` row after `quota-reconcile`:
  POSTs each `.latest.json` not yet uploaded, using `SAMAPIClient.post_status`
  (`collectors/lib/api_client.py`). Its env overlay links `env.collectors`;
  `quota-reconcile` itself stays credential-free and read-only. A failed upload leaves
  the on-disk report and retries next tick.
- Tests: `tests/unit/models/test_reconcile_quotas.py`, `tests/unit/gates/test_nhd_env_layers.py`;
  README section in `containers/ncar-hpc-deploy/README.md`.

## PR C: the task, in shadow

- `src/sam/queries/storage_drift.py`: the one derivation, facility-blind. From a stored
  report plus live SAM it yields items for every facility with facility, shape,
  amount-held-since, and state per the rules table. Re-checks each candidate (allocation
  still active, amount unchanged since the report). The facility lever is applied by the
  task at filing time only, so the task `detail` and the CLI listing always show the
  lab and CSL picture too.
- `src/scheduling/tasks/storage_quota_tickets.py`, hourly at :30 08:30-17:30 weekdays Mountain
  (Ben, 2026-11-30: one digest a day per resource, later runs comment new items onto it),
  `needs=('sam','status')`. Modeled on `xras_request_tickets.py`. Per resource:
  1. Take the latest report from the trusted source; a report older than 3 days fails the run.
  2. Filter by `SAM_TASKS_STORAGE_FACILITIES` (empty = all).
  3. `ticket` items not on an open ticket form one digest. Each line: project, facility,
     every fileset path with its current limit, requested total, change date and
     transaction comment, allocation end, lead.
  4. Write item rows `pending` on their own session, file through `file_once`
     (`src/sam/integration/tickets/filing.py`), then stamp the key. Handle
     `SAM-SQ-<resource_id>-<YYYYMMDD>`, dedup key `storage_quota:<resource_id>:<date>:open`,
     `LinkTarget('storage_quota_digest', resource_id, 'task:storage_quota_tickets')`.
  5. Later runs: one internal comment per ticket listing items that now match, and
     "all items complete, may close" when none remain (ledger-keyed, as the XRAS task's
     `comment()` closure). HSG closes. An item whose ticket closed unresolved rejoins the
     next digest, naming the old key, judged on the first report read after the close. A quiet run files nothing.
- Guards before any write: `STORAGE_QUOTA_TICKETS_ENABLED` off or `--dry-run` = shadow
  (reports what it would file, writes nothing); armed without
  `JIRA_STORAGE_QUOTA_REQUEST_TYPE_ID` raises (the fallback is "Add a user"); more than
  `SAM_TASKS_STORAGE_TICKET_MAX_ITEMS` (60) in one digest raises.
- New ticket kind `storage_quota` in `KINDS` (`src/sam/integration/tickets/base.py`);
  notify kind `storage_quota_ticket` in `src/sam/notify/kinds.py` with a text template,
  a `samples.py` entry and regenerated golden renders.
- Helm: name the task in the `values.yaml` Live/Disabled block and `docs/README-k8s.md`
  (three places); lever off in both values files; dev keeps `TICKET_PROVIDER=dry-run`.
- Gates: `tests/unit/gates/test_helm_jira_levers.py` becomes an allowlist of two ticket
  writers and pins the new lever off; `helm/tests/test-cronjob-render.sh`;
  `test_notify_templates.py`; `test_task_ledger.py` (lease > 840 s); a new
  `tests/unit/tasks/test_task_storage_quota_tickets.py` with the values grep.
  Update `.claude/rules/notify-and-tasks.md`.

## PR D: arm production

`helm/values.yaml`: `STORAGE_QUOTA_TICKETS_ENABLED=1`, `JIRA_STORAGE_QUOTA_*`,
`SAM_TASKS_STORAGE_FACILITIES=UNIV,WNA`. Files on RC "General help" (request type 31, where
HSG took the Fall CHAP filesets as RC-41124), label `sam-storage-quota`. The first armed digest
is 9 UNIV items (2026-12-01: 6 creates, 3 adjusts; HSG's 2026-11-30 work cleared the rest of
the 28 first counted). Disarming is the lever back to `"0"` plus the three gates that pin
it (`test_helm_jira_levers.py`, the task test, `test-cronjob-render.sh`).

Also `containers/ncar-hpc-deploy/etc/schedule`: prod's `accounting-disk` passes
`--reconcile-directories`. It runs Quasar, Campaign_Store and Destor, each on its next
weekly usage file; Phase 0.1 came from the quota reports and linked no Quasar path.

## PR E: visibility

`sam-admin storage drift [--resource R --facility F --state S]` (a verb group,
`src/cli/storage/`) over `storage_drift.py`: the `review` list for Phase 0 step 4, open
items with their ticket keys, and the grace split. A web table under Admin follows only
if the CLI listing proves insufficient.

## PR F: the actions API (built: #989, #991, #996)

Planned in `docs/plans/STORAGE_QUOTA_API_HANDOFF.md` (F0, then F); this section is the brief.

After the rollout has soaked a day: a key-authenticated JSON endpoint returning what the
ticket generator would file, so HSG can eventually poll for work instead of reading tickets.
- One derivation: built over `storage_drift.derive` and the task's grouping, so the API,
  the digest and `sam-admin storage drift` cannot disagree. Actions: `create`, `adjust`,
  `split` (the digest's three sections), plus `expire`: a quota past its allocation's end
  beyond the 90-day access window (`past_grace`), when the data may be hidden.
- Per resource, with the report's date and age, so a stale report is visible to the caller.
- Open: the facility scope (the task's lever, or a query parameter), whether `review` items
  appear, whether an action carries its open ticket key, and the API key and Permission
  HSG would hold (an RBAC grant, as for the collectors).

## Evidence and traps (measured 2026-11-30; re-verify, do not trust)

- **Prod reports**: `/glade/u/apps/opt/sam-queries/containers/ncar-hpc-deploy/lanes/prod/
  state/quota-reconcile/<Resource>.<key>.latest.json`, world-readable; one
  `ssh -o BatchMode=yes casper.hpc.ucar.edu cat ...` rides Ben's ssh masters. The dev
  lane has the same tree. Envelope and categories: `src/cli/accounting/quota_reconcile.py:320`.
- **Campaign_Store mismatches** (SAM vs quota TiB): UNIV UALB0058 10/5, UMIC0104 15/5,
  UPRI0021 29/25, UTAM0017 681/510; NCAR NCIS0001 6656/1750, NRAL0002 16823/15752,
  NRAL0017 150/250, NCGD0006, NMMM0003, NMMM0048; CISL SSSG0001 5000/273, P43713000;
  CSL CESM0002 18492/21756. Most lab rows changed at the FY27 renewals (2026-09-21..23).
- **`lfs quota -q -p 10099117 /lustre/desc1`** prints
  `  /lustre/desc1      40       0 10737418240       -      10       0 104857600       -`
  (used KiB, soft, limit KiB, grace, files, soft, file limit, grace), then a line
  `pid 10099117 is using default file quota setting`. `desc1_projects.json` is
  `{"paths":{"desc1":{"<pid>":"/lustre/desc1/p/<projcode>",...}},"groups":{...}}`, 15
  entries; three are not projects (`gdex`, `espat/s2s`, `scratch/digital-earths-hackathon`).
- **Filing**: `LinkTarget.entity_id` is an INT and `entity_type` VARCHAR(32); Jira's
  `find` matches the handle only when it ends in digits; `find_jql` uses the one global
  `JIRA_PROJECT_KEY`. Ticket closure is free: the hourly `refresh_ticket_status`
  (`src/sam/integration/tickets/learn.py`) re-reads every open `external_ticket`. On dev,
  dry-run tickets never close.
- **Status DB**: plain `Text` is 64 KB on MySQL (the local default driver) and a report
  is about 420 KB; retention deletes on a column named `timestamp`.
- **Lane**: `cmd_job` skips the container job when the prejob returns nonzero. The
  status-API credentials live in `env.collectors`, layered only for the collectors job;
  the README forbids an `env.quota-reconcile` overlay, hence the separate upload job.
  Lane changes reach GLADE only when Ben pulls the checkout there.
- **Regens**: a new route needs `ROUTE_MAP_REGEN=1`; a new notify template needs
  `NOTIFY_RENDER_REGEN=1`; the task's lease must exceed the CronJob's 840 s deadline.
- **Tasks**: prod `tasks.env` already carries `TICKET_PROVIDER=jira-servicedesk` and
  `JIRA_WRITE_ENABLED=1`, so the default-off `STORAGE_QUOTA_TICKETS_ENABLED` is the only
  thing keeping the new task in shadow. Pin it with the gate in the same PR.

## Needed from Ben before PR D (answered: RC "General help", Component HSG; #993, #998)

- Where HSG wants these: the RC desk request type and labels, or a different Jira
  project. A non-RC project needs a per-kind project key for find-before-create.
- A read of two or three shadow runs on prod (the task `detail`) to confirm the digest
  content and size.

## Verification

- Unit and gate suites per PR (`pytest tests/unit/models/test_reconcile_quotas.py
  tests/unit/tasks tests/unit/gates tests/api/test_status_endpoints.py`), then the full suite.
- PR A: run `lustre_quota.py` by hand on Casper and check three projects against
  `lfs quota` (WYOM0275 = 10 TiB limit, 40 KiB used); `quota-reconcile.sh --dry-run` on
  the dev lane; compare the live Destor report with the last acct one (expect the same
  13 matched, plus empty projects the acct file cannot see). Make the snapshot
  unwritable once to prove the Campaign_Store report still runs.
- PR B: POST today's three real prod reports (saved in the session scratchpad) to the
  local dev server and read them back.
- PR C: `sam-admin tasks --run storage_quota_tickets --force --dry-run` locally and on
  samuel-dev, then a real dev run with `TICKET_PROVIDER=dry-run` (mints `DRY-` keys);
  rerun to prove no second digest; edit one allocation to prove supersede and "now
  matches" comments. On the laptop, override `TICKET_PROVIDER=dry-run` first: the
  laptop `.env` arms live Jira.
- PR D: watch the first filing (`notification_log` channel `ticket`), the
  `external_ticket` row, and the next day's task detail for zero new items.
