# User status events: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** an append-only `user_status_event` row for every SAM user status change, and a person clearing source in the re-post wait report built on it.

**Architecture:** a `UserStatusEvent` model whose `record` classmethod writes one row in a savepoint inside the caller's transaction, behind `USER_STATUS_EVENTS_ENABLED`. Each status write point calls it with a `source` naming what triggered the change.

**Tech Stack:** SQLAlchemy 2.0, MySQL (prod) and Postgres (dev), pytest with factories on the mysql-test container.

**Spec:** `docs/plans/USER_STATUS_EVENTS.md` (approved 2026-12-30). Read it first.

## Global Constraints

- Naive Mountain datetimes; use the caller's `now` for `event_time` (CLAUDE.md §1).
- No foreign keys on the new table.
- `source` values: `ldapsync`, `directory`, `cli`, `lifecycle`, `purge`.
- `change` values: `created`, `deactivation_pending`, `deactivation_canceled`, `reactivated`, `locked`, `unlocked`, `deactivated`, `restored`, `purged`.
- Setting `USER_STATUS_EVENTS_ENABLED`, read with `sam.integration._config.config_bool(key, False)` (app config, else env).
- ldapsync API response bytes unchanged. CLAUDE.md §12 comment budget; American spelling.
- Commits: markdown body, no Claude attribution, never the literal CI-skip tokens.

## Review Focus

1. A sync with the same values writes no row (no-op PUTs are most traffic): pinned in Task 2.
2. `locked` arriving as None or as the same value writes nothing: pinned in Task 2.
3. A dry run of the directory apply or restore writes no row: pinned in Task 3.
4. A failing insert leaves the status change committed and raises nothing: pinned in Task 1.
5. The report ignores a `reactivated` row outside the episode and an unrelated username: pinned in Task 4.

---

### Task 1: The table, the model, the setting

**Files:**
- Create: **scripts/sql/create_user_status_event.sql** (MySQL) and **scripts/sql/create_user_status_event_pg.sql**, each with a header in the style of `scripts/sql/create_xras_remediation_event.sql` (apply command, no FKs and why).
- Modify: `src/sam/core/users.py` (add `UserStatusEvent` after `User`), `tests/conftest.py` (`_BOOTSTRAP_TABLES`: `('user_status_event', 'create_user_status_event.sql', 'sam.core.users:UserStatusEvent')`), `helm/values.yaml` (`USER_STATUS_EVENTS_ENABLED: "0"` beside the `LDAPSYNC_*` levers, one-line comment: off until the DDL is applied).
- Test: **tests/unit/models/test_user_status_event.py**

**Interfaces:**
- Produces: `UserStatusEvent.record(session, user, change: str, *, source: str, when: datetime, detail: Optional[str] = None) -> Optional[UserStatusEvent]`. Returns the row, or None when the setting is off or the insert failed. Validates `change` and `source` against the two tuples `USER_STATUS_CHANGES` and `USER_STATUS_SOURCES` in the same module (ValueError on an unknown value: a programming error, not a runtime one).
- Columns: `user_status_event_id` PK, `user_id` int, `username` String(35), `change` String(24), `source` String(16), `event_time` DateTime not null, `detail` String(255), `creation_time` DateTime not null default now. Indexes `(username, event_time)` and `(change, event_time)`.
- Fixture `status_events_on(monkeypatch)`: sets the env var to `1`; put it in `tests/conftest.py` so Tasks 2 to 4 share it.

- [ ] **Step 1: Write the failing tests**: `test_off_by_default_writes_nothing`, `test_on_writes_one_row_with_the_given_values` (assert all columns), `test_rolls_back_with_the_caller` (record, `session.rollback()` of an outer savepoint, row gone), `test_a_failing_insert_is_logged_and_swallowed` (monkeypatch the session flush inside `record` to raise `SQLAlchemyError`; assert return None, an ERROR log naming the username and change, and the caller's pending change to `user.title` still flushes), `test_unknown_change_or_source_raises`.
- [ ] **Step 2: Run**: `pytest tests/unit/models/test_user_status_event.py -n 0 -q` fails (no model).
- [ ] **Step 3: Implement** the DDL, model and `record`: `with session.begin_nested(): session.add(row); session.flush()` inside a `try/except SQLAlchemyError` that logs at ERROR and returns None.
- [ ] **Step 4: Run** the test file and `pytest tests/unit/gates -n auto -q`: pass.
- [ ] **Step 5: Commit.**

### Task 2: The identity sync write points

**Files:**
- Modify: `src/sam/manage/ldapsync.py` (`apply_active_transition`, `sync_user`)
- Test: `tests/unit/manage/test_ldapsync_user.py` (new class `TestStatusEvents`, using `status_events_on`)

**Interfaces:**
- Consumes: `UserStatusEvent.record` (Task 1).
- Produces: `apply_active_transition(user, idm_active, now, *, source='ldapsync') -> Optional[datetime]` (return contract unchanged). `sync_user(session, data, *, now=None, on_reactivate=None, source='ldapsync') -> int`.

- [ ] **Step 1: Write the failing tests** (one row each, asserting `change`, `source == 'ldapsync'`, `event_time == NOW`): `test_new_user_records_created`, `test_idm_inactive_records_deactivation_pending`, `test_clearing_a_pending_stamp_records_deactivation_canceled`, `test_a_finished_user_back_records_reactivated_with_the_stamp_in_detail`, `test_a_legacy_inactive_user_back_records_reactivated_without_a_stamp` (detail says no closure stamp), `test_locked_and_unlocked`, `test_identical_put_records_nothing`, `test_locked_none_or_unchanged_records_nothing`.
- [ ] **Step 2: Run**: fail.
- [ ] **Step 3: Implement**: record inside each branch of `apply_active_transition` (the branch decides the change); in `sync_user` record `created` after `User.create`, and compare `bool(user.locked)` with `data['locked']` (skip when None) before `apply_sync`, recording `locked` or `unlocked`. Thread `source` from `sync_user` into `apply_active_transition`.
- [ ] **Step 4: Run** the file plus `tests/api/test_ldapsync_api.py` (response bytes unchanged): pass.
- [ ] **Step 5: Commit.**

### Task 3: Directory, CLI, lifecycle and purge write points

**Files:**
- Modify: `src/sam/manage/directory.py` (`reconcile_person`, `reconcile`, `_person_field`: a `source='directory'` keyword passed to `apply_active_transition`), `src/sam/manage/lifecycle.py` (`finish_user_deactivation` records `deactivated`, source `lifecycle`; `restore_user_deactivation` gains `source='cli'` and records `restored` with the closure instant in `detail` when anything was restored and not `dry_run`; `restore_on_reactivate` gains a `source` it passes on), `src/sam/manage/purge.py` (`purge_user` records `purged`, source `purge`, before `_delete`), `src/cli/user/commands.py` (the directory apply passes `source='cli'`; the restore command uses the default), `src/webapp/api/ldapsync/sync.py` (`restore_hook()` passes `source='ldapsync'`).
- Test: `tests/unit/manage/test_lifecycle.py`, `tests/unit/manage/test_purge.py`, the directory tests that call `reconcile_person` (find with `grep -rl reconcile_person tests`).

**Interfaces:**
- Consumes: Task 1's `record`, Task 2's `apply_active_transition(..., source=...)`.

- [ ] **Step 1: Write the failing tests**: `test_finish_records_deactivated`, `test_restore_records_restored_with_the_instant`, `test_restore_dry_run_records_nothing`, `test_purge_records_purged_before_the_delete` (row survives with username), `test_directory_apply_records_with_source_directory`, `test_directory_dry_run_records_nothing`, `test_cli_directory_apply_records_with_source_cli`.
- [ ] **Step 2: Run**: fail.
- [ ] **Step 3: Implement** as listed under Files.
- [ ] **Step 4: Run** `tests/unit/manage tests/api/test_ldapsync_directory_hook.py tests/api/test_ldapsync_api.py -n auto -q`: pass.
- [ ] **Step 5: Commit.**

### Task 4: The report source, docs, rollout notes

**Files:**
- Modify: `src/sam/queries/xras_repost_wait.py` (`CLEARING_SOURCES['person']` gains `'user_status_event'`; `_clearings` reads `UserStatusEvent.username, event_time` where `change in ('reactivated', 'unlocked')` and lowered username in the people set, one query, stamped with `_stamp(e, b, when, 'user_status_event', until)`; docstring "Unmeasured" list loses the reactivated user and stays within 10 lines), `docs/plans/USER_STATUS_EVENTS.md` (status line: built, setting off), the repost-wait card or CLI display if it lists source names (`grep -rn "users.creation_time" src`).
- Test: `tests/unit/queries/test_xras_repost_wait.py`

- [ ] **Step 1: Write the failing tests**, using the file's `post`, `one`, `h`, `rid` helpers and `errors.pi_not_active`-style builders from `sam.xras.errors` (grep for the inactive-user builder): `test_a_reactivation_inside_the_episode_clears_a_person_line` (cleared_at == h(2), source `user_status_event`), `test_a_reactivation_outside_the_episode_does_not`, `test_another_users_reactivation_does_not`, `test_deactivation_canceled_does_not_clear`, `test_person_sources_stay_one_query_each` (statement count flat with more people, as `_contract_statements` does).
- [ ] **Step 2: Run**: fail.
- [ ] **Step 3: Implement** as listed.
- [ ] **Step 4: Run** `tests/unit/queries tests/unit/xras tests/perf -m "not perf" -n auto -q` and the gates; regenerate perf baselines only if a route's query count changed, in this commit.
- [ ] **Step 5: Commit**, then the full suite `pytest -n auto -q`. Known local-only failure: `tests/unit/webapp/jobs/test_jobs_fragment.py::test_resource_details_user_table_is_sortable` fails on clean staging too.

## After the plan

QA, review, then ship a PR to `staging` with the setting off. Applying the DDL and turning the setting on are human steps (spec, Rollout).
