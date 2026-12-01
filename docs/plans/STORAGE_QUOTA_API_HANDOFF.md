# Storage quota actions API: handoff

**Status: built. F0 merged (#989, a462cbc2), F merged (#991, 7cfc8fa1), follow-up #996.** Two PRs (F0, then F) under "PR F" of
`docs/plans/STORAGE_QUOTA_DRIFT.md`. Each branches from `origin/staging`, targets `staging`,
and is reviewed by `SAMuel-reviewer` (`pr-review`) as that plan's working agreements say.
Read `.claude/rules/webapp-api.md`, `notify-and-tasks.md`, `cli.md`, `testing.md` and
`orm.md` before the PR that touches their area.

## Progress

- [ ] Ben answers the questions at the end (none blocks F0; the key gates F's grant)
- [x] PR F0: one drift read (refactor, no new surface): #989, merged a462cbc2
- [x] PR F (#991, merged 7cfc8fa1): the lane sees hidden filesets (`.expired-*`) on every fileset root, the
  derivation carries it (`hidden`, `hidden_active`), `GET /api/v1/storage/actions`, and
  its `api-demo/` examples
- [x] Parent plan ticked and its "PR F" section pointed here; this file tracked by F0's first commit

## Goal

A key-authenticated JSON endpoint HSG polls for the storage work SAM wants done:

1. The digest's items (CREATE, ADJUST, SPLIT) for every resource or one, filtered by facility.
2. Expired filesets that need hiding: past the 90-day access window after the allocation's
   end, with no `<fileset>/.expired-<date>/` directory yet.
3. Expired filesets already hidden, as a separate list that is never an action.
4. Active projects whose fileset still holds a `.expired-<date>/` directory: a project
   renewed after HSG hid its data, which has to come back out (Ben, 2026-12-01).

One vocabulary everywhere: `create`, `adjust`, `split` (the digest's section names),
`expire` and `restore`.

## What HSG does at expiry (Ben, 2026-11-30)

After the 90 days, HSG moves a fileset's contents into `<fileset>/.expired-<YYYY-MM-DD>/`
(mode 770, owner `csgteam`, with an ACL) and deletes in batches later. The fileset and its
quota stay, so an expired project still shows a limit and usage. The directory's date is
the day it was hidden. The dates seen so far (2026-03-26, 2026-10-15) say HSG hides in
batches a few times a year, so the list of filesets to hide is a batch input.

## Measured on prod, 2026-12-01 05:50 MST (re-verify, do not trust)

- The task has one prod run: the Monday 17:30 slot, run at 20:52 MST, shadow, 1.5 s. The
  Tuesday 08:30 slot had not fired at the time of reading. Its detail: Campaign_Store
  `ticket` 9, all UNIV (6 create, 3 adjust, 0 split), `review` 31, `past_grace` 92
  (UNIV 75, WNA 9, NCAR 8), `in_grace` 38. Destor: no items at all.
- The 05:05 report: 92 past-grace filesets holding 5,671 TiB of limits, one fileset per
  project, under `/gpfs/csfs1/{univ 77, uwyo 7, ncar 4, cisl, collections, ral, hao}`.
- **All five filesets in Ben's hidden listing (UAHV0006, UAZN0024, UCCN0006, UCIR0047,
  UCLA0033) are in that past-grace list.** Without a hidden check the `expire` list
  overstates the work by every fileset HSG has already handled.
- The lab rows are not small or obvious: NTDD0002 is `/gpfs/csfs1/cisl/stp`, 200 TiB,
  ended 2022-09-30.
- Prod API keys: `dasg` exists with one active grant (the `api_systems_integration` role,
  which covers `disk_quota`). HSG is the likely holder.
- The derivation costs about 355 SAM statements per run (parent plan's measurement). The
  prod watch flags any web request over 200 statements as an N+1 (`cirrus_watch.sh
  --query-guard`), so the endpoint would trip it on every poll as the code stands.

## What a third consumer would copy

| Piece | Lives in | Second copy | Single home (F0) |
|---|---|---|---|
| Report gate: missing, stale, filtered | task body, lines 219-234 | `cli/storage/builders.py::resource_entry` | `storage_drift.report_status()` |
| Load the trusted report and the open item rows | task body | `StorageDriftCommand._stored` | `storage_drift.load_resource()` |
| CREATE / ADJUST / SPLIT | the Jinja template's `selectattr` lines | none | `DriftItem.action` |
| "Already on an open ticket", prior key | `plan_resource` in the task module | the CLI maps every `filed` row to its key, closed or superseded included | `plan_resource` moves to `storage_drift.py`; `ResourcePlan.tickets` |
| Facility lever | `facilities()` in the task module, `tasks.env` only | none; the webapp pod has no copy of the value | `storage_drift.automation_facilities()`; the value in both envs (F) |
| Trusted sources | `TRUSTED_SOURCES` (one home) | the CLI's `click.Choice` literal; the lane's `MAP` rows | choices read the constant; a gate pins the lane rows |
| TiB tolerance, entity type | `_TIB_TOLERANCE` in both modules; `ENTITY_TYPE` in the task | | `storage_drift.py` |

The webapp cannot import `scheduling.tasks.storage_quota_tickets` to reach `plan_resource`:
importing a task module registers the task in that process. That is the reason the pure
pieces move to `sam/queries/storage_drift.py`.

## PR F0: one drift read

No new surface, no behavior change except the three fixes named at the end. Files:
`src/sam/queries/storage_drift.py`, `src/scheduling/tasks/storage_quota_tickets.py`,
`src/system_status/queries/quota_reports.py`, `src/sam/notify/templates/storage_quota_ticket.txt`,
`src/cli/storage/*`, `src/cli/cmds/admin.py`.

- **`DriftItem.action`** (property): `create` for `allocation_without_quota`, `split` for
  shape `subtree`, `adjust` otherwise, `None` for a state other than `ticket`.
  `digest_context` adds `action` to each item and the template groups on it. `category` and
  `shape` stay in the context, so a stored template override keeps rendering. The golden
  renders must come out byte-identical with no regen.
- **`report_status(body, today) -> ReportStatus`**: `snapshot_date`, `generated_at`,
  `age_days`, `stale`, `filtered` (the facilities and projects a filtered report names),
  `paths_verified`, and `reason` (`missing`, `stale`, `filtered` or `None`). The task's two
  guards and the CLI's two warnings read it.
- **`plan_resource`, `ResourcePlan`** move here unchanged, plus `ResourcePlan.tickets`
  (`{account_id: key}` from `keep`). Callers that only want ticket state pass an empty scope.
- **`load_resource(sam_session, status_session, name, *, now, scope=frozenset()) ->
  ResourceDrift`** and `load_all(..., only=None)`: the trusted report, its status, the
  derived items (derived whenever a body exists; the caller checks `status.reason` before
  acting), the open rows, the closed tickets (`tickets_for`), and the plan. `system_status`
  imports stay inside the function, as `sam/queries/queue_access.py` does. The task, the
  CLI's stored path and the API all call it. `--report FILE` builds the same object from a
  body with an empty plan.
- **`system_status/queries/quota_reports.py`** gains `open_drift_rows(session, resource)`
  and `prior_tickets(session, resource)`.
- **`automation_facilities()`** replaces the task's `facilities()`; `FACILITIES_ENV` moves
  with it.
- **Batch the derivation.** `derive` lazy-loads account, project, lead and the facility
  chain per candidate and runs `_earlier_on_account` per candidate. Eager-load the chain in
  `_allocations_by_id` and fetch every candidate account's earlier allocations in one
  query. Target: a statement count that does not grow with the item count. Add a
  `tests/perf/test_query_counts.py` entry.

Fixes folded in:

- **F5, the prior ticket key across days.** `plan.prior` is built only in the run that
  resolves a row. When the day's ticket is closed the rows resolve and the items wait for
  the next digest, which then has no prior key. `prior_tickets()` reads it from stored
  rows: an account's most recent resolved row, when its resolution is `superseded` or
  `ticket_closed`. The plan merges that under this run's own.
- **#986, `--report` with a mismatched `--resource`** prints only the footer. Make it an
  error naming the report's resource (`EXIT_ERROR`).
- **The CLI's Ticket column** comes from `ResourcePlan.tickets`, so a closed or superseded
  ticket is not shown as open; a `pending` row shows `pending`.
- `models/quota.py` lists three resolutions; the code writes four (`cleared`). One-line fix.

Gates: a test that each `TRUSTED_SOURCES` pair appears in `jobs/quota-reconcile.sh`'s `MAP`.
The plan tests in `test_task_storage_quota_tickets.py` follow `plan_resource` to a new
`tests/unit/queries/test_storage_drift.py`.

## PR F: the probe, the endpoint and the demo

One PR, built in this order with a commit per piece: the lane probe, the derivation, the
endpoint, the demo. The lane half and the web half ship together because neither is
useful alone and nothing forces an order between their deploys (see "Three answers").
F0 stays separate: it changes the ticket task's read path, and its proof is a shadow
digest that comes out byte-identical, which only reads cleanly when nothing else changed
in the same deploy.

### The lane sees hidden filesets

The quota report cannot tell hidden from not hidden: `cs_usage.json` has limits and usage,
no listings. The lane looks, because it already runs hourly on Casper as `csgteam` with
`/gpfs/csfs1` bound and `--verify-paths` on. Recording it in SAM would need HSG to report
back. The probe uses the report's own `/gpfs/csfs1/...` paths, so the
`/glade/campaign` spelling never enters the code; the API returns the paths as HSG's own
quota file spells them.

- `src/cli/accounting/quota_readers/`: a reader attribute `expired_prefix`, `'.expired-'`
  on `GpfsQuotaReader`, `None` on the base and on `LustreQuotaReader` until HSG says how
  Destor expires. Keyed per reader from the start.
- `src/cli/accounting/path_verifier.py`: `list_prefixed(parents, prefix) ->
  {parent: [names] | None}`. Local mode is one `os.scandir` per parent; any `OSError` is
  `None`. SSH mode is one more remote loop with the same three answers.
- `src/cli/accounting/quota_reconcile.py`, step 6b: when a verifier is active and the
  reader has a prefix, probe **every fileset root the quota file lists** (about 700
  `scandir` calls an hour on Campaign_Store), not only the expired ones. An active project
  with hidden data can only be found by looking at active filesets.
  - Each `quota_after_expiry` item gains `expired_dirs`: a list, empty when the root was
    read and none found; `null` when the root could not be read.
  - A new category `hidden_while_active`: each fileset with a `.expired-*` directory whose
    owner is covered by an active allocation, its own or an ancestor's (the `covered` set
    and ancestor test step 6a already computes). The item is the fileset item plus
    `expired_dirs`, `facility`, and the covering allocation's `allocation_id`,
    `account_id` and projcode. Such a fileset also stays in `matched` or `quota_mismatch`,
    as an `unlinked_directory` item does.
  - Top-level `expiry_probe`: `{prefix, probed, unreadable}`, or `null` when no probe ran.
  - A probe error never fails the report. Every field is additive, so the upload, the
    stored body and the jobhist envelope lockstep are untouched. `counts` gains one key.
- `storage_drift.derive`: expiry items carry `hidden` (`True`, `False`, or `None` for not
  probed or unreadable), `hidden_on` (the newest date parsed from the names), `usage_tib`
  and `files`. Two states join `STATES`:
  - `hidden`: a `quota_after_expiry` item with a `.expired-*` directory, whatever its age.
  - `hidden_active`: a `hidden_while_active` item whose covering allocation is still
    active in live SAM (re-checked as the ticket items are; otherwise `changed`).
- `DriftItem.action` is `expire` only for `past_grace` with `hidden is False`, and
  `restore` for `hidden_active`.
- `sam-admin storage drift` lists `hidden_active` rows by default (they are work) and
  shows the hidden date under `--verbose`; `--state hidden` and `--state hidden_active`
  filter.

**Three answers, not two.** A glob silently skips a directory it cannot read, so "no
`.expired-*`" and "could not look" must stay distinct. `None` is never an action: an
unprobed or unreadable fileset is counted as `unverified`. That also makes deploy order
free. Until the lane image carries the probe, every expiry item is `unverified` and the
API lists no `expire` actions.

The probe arrives with the lane image swap; it changes no host file, so it needs no GLADE
checkout pull.

### The endpoint

`GET /api/v1/storage/actions[?resource=NAME][&facility=F ...]`

- New blueprint `src/webapp/api/v1/storage.py` (`api_storage`, registered in
  `src/webapp/run.py`); payload builder `storage_drift.build_actions(drifts, facilities)
  -> dict` (pure). `status.py` keeps the upload.
- **Output is a declared Marshmallow schema, the house pattern, nothing bespoke.**
  `src/sam/schemas/storage_actions.py` holds plain `marshmallow.Schema` classes nested
  with `fields.Nested`: `StorageFilesetSchema`, `StorageActionSchema`,
  `StorageHiddenSchema`, `StorageResourceSchema`, `StorageActionsSchema`, exported from
  `sam/schemas/__init__.py`. The route is `jsonify(_schema.dump(build_actions(...)))`.
  This is the derived-dict form `sam/schemas/xras_award_audit.py` and `disk_quota.py`
  use, the one `.claude/rules/webapp-api.md` requires of a new endpoint. The three-tier
  `BaseSchema` (`SQLAlchemyAutoSchema`) family does not apply: the payload is a
  derivation, not an ORM row. Keys are snake_case (no `data_key`; no legacy shape to match).
- `@login_or_token_required(Permission.VIEW_STORAGE_ACTIONS)`: a key or a session, GET only.
- `resource`: one of `TRUSTED_SOURCES`; anything else is a 400 naming the legal values.
- `facility`, repeatable, case-insensitive. **Default: the lever**
  (`SAM_TASKS_STORAGE_FACILITIES`), so a bare call returns what the digest covers.
  `facility=all` returns every facility. The response says which was applied.
- No response cache: a cached copy would serve stale ticket keys, and after F0 the read is
  cheap.
- A missing, stale or filtered report makes that resource `usable: false` with empty
  lists, the same refusal the task applies before filing. Still HTTP 200.
- `review`, `changed` and `in_grace` items are not listed. `sam-admin storage drift` is the
  view of everything.
- Every `ticket`-state item whose quota still differs is listed, on a ticket or not, with
  the key when one is open. Listing only unticketed items would empty the API the moment
  the task files.

```json
{
  "kind": "storage_actions",
  "as_of": "2026-12-01T09:31:02",
  "facilities": ["UNIV", "WNA"],
  "facility_source": "default",
  "resources": [{
    "resource": "Campaign_Store",
    "source": "glade-json",
    "snapshot_date": "2026-12-01T09:05:10",
    "generated_at": "2026-12-01T09:18:07",
    "age_days": 0,
    "usable": true,
    "reason": null,
    "expiry_probe": {"prefix": ".expired-", "probed": 709, "unreadable": 0},
    "counts": {"create": 6, "adjust": 3, "split": 0, "expire": 40, "restore": 1,
               "hidden": 44, "unverified": 0},
    "actions": [
      {"action": "adjust", "projcode": "UMIC0104", "facility": "UNIV", "lead": "cjablono",
       "target_tib": 15.0, "current_tib": 5.0,
       "filesets": [{"path": "/gpfs/csfs1/univ/umic0104", "projcode": "UMIC0104", "limit_tib": 5.0}],
       "changed": "2026-10-08", "comment": null, "allocation_end": "2027-09-30",
       "ticket": "RC-41200", "prior_ticket": null},
      {"action": "expire", "projcode": "UXYZ0001", "facility": "UNIV", "lead": null,
       "target_tib": null, "current_tib": 15.0, "usage_tib": 9.2, "files": 120344,
       "filesets": [{"path": "/gpfs/csfs1/univ/uxyz0001", "projcode": "UXYZ0001", "limit_tib": 15.0}],
       "allocation_end": "2026-05-31", "days_since_end": 184},
      {"action": "restore", "projcode": "UXYZ0002", "facility": "UNIV", "lead": "someone",
       "target_tib": 10.0, "current_tib": 10.0, "usage_tib": 6.1, "files": 80211,
       "filesets": [{"path": "/gpfs/csfs1/univ/uxyz0002", "projcode": "UXYZ0002", "limit_tib": 10.0}],
       "hidden_on": "2026-10-15", "expired_dirs": [".expired-2026-10-15"],
       "allocation_end": "2027-10-31"}
    ],
    "hidden": [
      {"projcode": "UAHV0006", "facility": "UNIV", "path": "/gpfs/csfs1/univ/uahv0006",
       "hidden_on": "2026-10-15", "expired_dirs": [".expired-2026-10-15"],
       "current_tib": 15.0, "usage_tib": 9.2, "files": 120344,
       "allocation_end": "2026-05-31", "days_since_end": 184}
    ]
  }]
}
```

The counts and the two UXYZ rows are illustrative. An `expire` or `restore` action is one
fileset. One `StorageActionSchema` serves all five actions; a field an action does not
use is `null`. The schema's field list is the wire contract: a gate pins it to
`build_actions`' keys, as the award-audit schema's test does
(`tests/unit/xras/test_xras_award_audit.py`). The natural key for a poller is
`(resource, projcode, target_tib)`, or the path for `expire` and `restore`.

**`restore` is an action** (Ben, 2026-12-01): the project has an active allocation and its
data is still inside `.expired-<date>/`, so its users cannot reach it. It follows the same
facility filter and the same `usable` refusal as the rest.

**The hidden list is included** (recommendation on Ben's negotiable item). The lane sees
it for free, it is HSG's batch-delete worklist with the space each delete would reclaim,
and it lets a reader see why a past-grace fileset is absent from `expire`. It sits outside
`actions`, so a poller that walks `actions` never treats it as work.

**Permission and key.** `Permission.VIEW_STORAGE_ACTIONS = "view_storage_actions"`. The
`view_` prefix puts it in `ALL_VIEW`, so the operator bundles read it by session. Code
defaults: `GrantDef('apikey', 'dasg', permission=P.VIEW_STORAGE_ACTIONS)`, the shape of
heuv's `POST_XRAS_NOTES` grant. Under `RBAC_SOURCE=db` (dev, prod) Ben runs
`sam-admin rbac --grant apikey:dasg --permission view_storage_actions --note ...` and
checks `sam-admin rbac --diff` for the operator roles.

**Helm.** `SAM_TASKS_STORAGE_FACILITIES` is added to `webapp.env` in `helm/values.yaml`
and `helm/values-dev.yaml`. `helm/tests/test-dev-render.sh` asserts the Deployment and the
CronJob carry one value per environment, as it does for the two XRAS floors.

**Docs.** New `docs/apis/STORAGE_ACTIONS_API.md` (request, response, the three hidden
answers, what `usable: false` means), linked from `docs/apis/SYSTEMS_INTEGRATION_APIs.md`
and naming `api-demo/systems-integration/storage_actions.*` as its runnable companion.
Update `.claude/rules/webapp-api.md` (blueprint and endpoint lists) and `cli.md` (the
`hidden` state). `ROUTE_MAP_REGEN=1` for the route snapshot.

### The demo

`api-demo/` is the standalone example tree handed to API consumers, HSG first among them:
each endpoint written twice, bash (`curl` + `jq`) and Python (standard library only, the
`get` helper in `api-demo/lib/sam_api.py`). CI runs `api-demo/run_all.sh` against a fresh
stack on every pull request (`API demo smoke` in `.github/workflows/sam-ci-docker.yaml`).

- Add `api-demo/systems-integration/storage_actions.sh` and `storage_actions.py`, beside
  `disk_quota.*`, HSG's other read. Examples, the same five in both files:
  1. Each resource's report age, `usable`, `reason` and `counts`.
  2. The actions for one resource (`?resource=Campaign_Store`): action, project, current
     and target TiB, paths, ticket.
  3. Every facility (`?facility=all`), counts only.
  4. The already-hidden list: project, path, `hidden_on`.
  5. A poller's loop: skip a resource whose `usable` is false, then walk `actions`.
- **The fresh CI stack holds no quota report**, so every resource answers
  `usable: false`, `reason: "missing"` with empty lists. The examples must pass on that:
  read lists that are always present, never index into an empty one, and print the reason.
  This is the same case a poller meets after a lane outage, so the demo shows it on purpose.
- CI's `apidemo` key is admitted under `RBAC_SOURCE=defaults`; no workflow change.
- READMEs: a row in `api-demo/systems-integration/README.md` and the endpoint in
  `api-demo/README.md`'s layout table. That family README says every script but
  `fairshare` caches for 5 minutes, ends with a refresh, returns camelCase and needs the
  `api_systems_integration` role. None of the four holds here: say so in one sentence
  (no cache, no refresh, snake_case, its own `view_storage_actions` grant).

## Order, and PR D

F0, then F. D (arming) depends on neither and neither depends on D.

- **F0 before D if the timing allows.** F0 touches the task's read path, so let it run a
  day in shadow first: the shadow `detail.digest` for one report must be byte-identical
  before and after. D then arms code that has soaked, and its tickets carry "asked before
  on" across days.
- **F and D both edit the same block of `helm/values.yaml`.** The second to merge
  rebases. If D changes the lever's value, F's render assertion makes `webapp.env` follow.
- **D changes what F returns, not how.** In shadow every `ticket` is `null`; armed, open
  items carry their key.
- **For D's text:** the first armed digest is 9 UNIV items today, not the 28 the parent
  plan's PR D section names. D's edits to `test_helm_jira_levers.py` and the task test's
  shadow assertion are unchanged by F.
- If HSG comes to work from the API alone, `STORAGE_QUOTA_TICKETS_ENABLED=0` returns the
  task to shadow. Nothing else is needed.

## Tests

- **F0**: `tests/unit/queries/test_storage_drift.py` (action, report status, loader, prior
  key across days); `tests/unit/tasks/test_task_storage_quota_tickets.py` and
  `tests/unit/cli/test_storage_cli.py` stay green, plus the mismatched `--resource` case
  and a closed ticket not shown as open; `test_notify_templates.py` with no regen; the
  perf entry; the lane `MAP` gate.
- **F, lane and derivation**: `tests/unit/models/test_reconcile_quotas.py` over a temp tree (hidden, not
  hidden, unreadable root, no verifier, an active project's hidden fileset, one covered
  by an ancestor's allocation); the verifier's local and SSH parsing; derive's `hidden`
  and `hidden_active` states (and `changed` when the allocation ended since the report);
  the `expire` and `restore` rules; the CLI rows.
- **F, endpoint**: `tests/api/test_storage_actions.py` in the shape of `tests/api/test_xras_notes.py`:
  no key 401; db mode 403 without the grant, 200 with; a session holding the permission;
  default facilities equal the lever, `facility=all`, an explicit list; unknown resource
  400; missing, stale and filtered reports give `usable: false` and empty lists; `expire`
  only when `hidden` is false; `restore` for an active project's hidden fileset;
  `unverified` counted, never listed as work; ticket and prior keys from stored rows; the
  schema gate (every `build_actions` key declared, at each nesting level); route-map
  regen; the RBAC defaults gate.
- **F, demo**: `api-demo/run_all.sh systems-integration` against the local stack twice:
  once with no stored report (CI's case) and once after posting a real report.
  `shellcheck` on the new script (`api-demo/.shellcheckrc`).
- Each PR: `pytest tests/unit tests/api -q`, then the full suite; `make perf` for F0.

## Traps

- A stale report read as fresh would have HSG redo finished work. Empty lists on
  `usable: false` is the guard; do not soften it to a warning.
- A filtered report (`--facility`, `--project`) omits the rest, and absent items read as
  fixed. Same refusal.
- Flask-SQLAlchemy's session routes `QuotaReport` to the status bind; a plain `Session`
  does not. The loader takes both sessions explicitly for that reason.
- `sam/queries/__init__.py` stays empty; `storage_drift.py` keeps `system_status` imports
  inside functions.
- The laptop `.env` arms live Jira. F0 touches a filing path: set `TICKET_PROVIDER=dry-run`
  before any local smoke.
- Comment budget (CLAUDE.md §12), American spelling, no skip-ci tokens in commit or PR text.

## Not in F

- Tickets for expiry. The parent plan keeps them a later phase; F only lists.
- A RESTORE section in the digest. F lists `restore` in the API and the CLI; whether the
  ticket task also asks for it is a decision for after the probed reports show how often it
  happens. It is the one item here where a user is locked out of live data.
- A `sam-admin storage actions` verb and a web table. `storage drift` is the operator view.
- Destor expiry, until HSG describes it.

## Verification

- F0: on samuel-dev and prod, compare the task's shadow `detail` before and after the
  deploy for the same report; `sam-admin storage drift` output unchanged apart from the
  Ticket column rule.
- F, lane: Ben runs `quota-reconcile.sh --dry-run` on the dev lane after the image swap and
  checks the five known filesets report `.expired-*` and a known live one reports `[]`.
- F, endpoint: `api-demo/systems-integration/storage_actions.sh` against samuel-dev with
  the `dasg` key (`SAM_API_BASE`, `SAM_API_USER`, `SAM_API_PASS`), and
  compare `create`/`adjust`/`split` with the same hour's shadow digest; spot-check
  `expire` and `hidden` against Ben's listing, and any `restore` row against the
  project's allocation in SAM.

## Summary in plain language

SAM already works out, every hour, which storage quotas HSG should create or change, and
it can already say which expired projects are past their 90 days. Three places each need
that answer: the ticket, the admin command, and this API. Two of them were built with
their own copies of the surrounding checks (is the report fresh, is it complete, is this
item already on a ticket), and the API would be a third copy. So the plan first moves
those checks into one place, then adds the API on top. The move also makes the read cheap
enough that the production watch will not flag every poll.

For expiry there is one thing SAM cannot know from quotas alone: whether HSG has already
hidden a project's files. All five projects Ben listed as hidden are still in SAM's
"past 90 days" list today. The fix is for the hourly Casper job, which already has the
filesystem in front of it, to look for the `.expired-<date>` directory and say so in its
report. It reports one of three things: hidden, not hidden, or could not look. Only "not
hidden" becomes work. The already-hidden ones are returned as a separate list, which
doubles as HSG's list of what a batch delete would free.

The same look covers every fileset, not just the expired ones, so it also catches the
reverse case: a project that was renewed after its data was hidden. That comes back as a
`restore` action, because its users have an allocation and cannot see their files.

The JSON is produced the way the other newer endpoints produce theirs: a declared
Marshmallow schema over a plain dict, with a test that fails if the two drift apart.

By default the API returns the same facilities the ticket covers (UNIV and WNA), because
the full list includes lab filesets such as a 200 TiB one that ended in 2022, and a
script should not be told to hide those unasked.

## Questions for Ben

Casper or GLADE checks (run as `csgteam`, the lane's user; nothing here writes):

1. Is `/glade/campaign` the same tree as `/gpfs/csfs1`?
   `readlink -f /glade/campaign` and `ls -d /gpfs/csfs1/univ/uahv0006/.expired-*`
2. Can `csgteam` list every fileset root? An unreadable root is reported `unverified`, so
   this sets how useful the `expire` and `restore` lists are. The probe reads every root
   hourly; say if about 700 directory reads an hour on Campaign_Store is unwelcome.
   `for d in /gpfs/csfs1/*/*; do [ -r "$d" ] || echo "$d"; done | wc -l`
3. How many are hidden today, for comparison with the first probed report?
   `ls -d /gpfs/csfs1/*/*/.expired-* | wc -l`

Decisions:

4. Is `dasg` HSG's key, and may it take this grant? If not, which key.
5. Default facility scope: the lever (recommended), or everything.
6. Include the already-hidden list (recommended), or leave it out.
7. Does HSG hide expired Destor projects the same way, some other way, or not at all?
   Destor has no expired quotas today, so nothing waits on this.
8. May HSG's poller see the lead's username and the allocation transaction comment? The
   digest already sends both to HSG through Jira.
