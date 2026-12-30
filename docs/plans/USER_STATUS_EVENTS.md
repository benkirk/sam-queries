# User status events

Status: built; `USER_STATUS_EVENTS_ENABLED` stays off until the DDL is applied. Design approved, approach A with a savepoint. Branch `feat/user-status-events`.

## Why

SAM keeps no record of when a user's status changed. `users` has `active`, `locked` and
the `deactivate` stamp (the identity sync's ledger, `src/sam/manage/lifecycle.py`), but
only the current values. `modified_time` moves with any edit.

The XRAS re-post wait report (`src/sam/queries/xras_repost_wait.py`) times how long a
refused post waits for SAM to clear its blocker. Read on production on 2026-12-30 over
180 days, it times 0 of 35 person blockers. 30 of the 35 say a user is not active, and
the blocker clears when the user is reactivated, which SAM does not record. Contract
blockers, by contrast, are timed 31 of 31 from `contract.creation_time`.

This adds an append-only log of every user status change, written in the same
transaction as the change, so the time of a reactivation or unlock is a fact SAM holds.
The log also answers questions SAM cannot answer today, such as when a person was
locked.

## Goals

- One row per status change of a SAM user, for every change listed below, from every
  write point in this repo.
- No row for a change that did not commit. A committed change without its row happens
  only when the insert itself fails, and that is logged as an error.
- The re-post wait report stamps person blockers from it.

## Non-goals

- Backfilling the past: nothing records it. Coverage grows from the day it is armed.
- A UI or CLI to browse the log. The report is the first reader; a user-page history
  panel can follow.
- Changes made outside this repo (see Open questions).
- Retention or purge. Volume is a few rows per status change, small enough to keep.

## Anti-goals

- A status change that fails or is lost because the log could not be written. The
  identity sync does not replay a failed update, so the log never fails the change.
- Any change to the ldapsync API's responses. Its endpoints are legacy-compat
  (`docs/apis/SYSTEMS_INTEGRATION_APIs.md` § 8): the bytes returned stay the same.
- Rows for a change that rolled back.

## Constraints

- The SAM database is the schema source of truth: a new table ships as a MySQL script
  under `scripts/sql/` plus a Postgres twin (dev is Postgres), applied by someone with
  DBA rights, and added to the test DDL list in `tests/conftest.py`.
- Datetimes are naive Mountain (CLAUDE.md §1). Use the sync's own `now` where one is
  passed, so an event carries the same instant as the change it records.
- No foreign keys: `purge_user` deletes the user a row names, and the row must outlive it.
  Keep `user_id` and `username` as plain columns, as `xras_remediation_event` does.
- `User.is_active` is `active AND NOT locked`. The sync reads `active` raw on purpose
  (CLAUDE.md §5 exceptions); so does this log, which records each column separately.

## Approaches

| | Approach | Trade-off | Picked |
|---|---|---|---|
| A | Explicit `record` calls at each write point, same transaction | Exact, explicit, source known; a future writer must remember to call it | **Yes** |
| B | ORM flush hook that detects changes to `active`, `locked`, `deactivate` | Catches future writers; implicit, needs source plumbing, fires in every test, misses raw SQL | No |
| C | Log written after commit on a private session | The sync can never fail on the log; rows can disagree with what committed | No |

A was picked (2026-12-30): the identity sync is the one real path, the house style is
explicit model methods (CLAUDE.md §7), and timing needs rows that match commits. A
`system_status` table was ruled out: a separate connection cannot commit with the change.

## Design

### The table: `user_status_event`

One row per change. Columns (widths left to the builder, following `users`):

| Column | Meaning |
|---|---|
| `user_status_event_id` | primary key |
| `user_id`, `username` | the user, no foreign key |
| `change` | one of the changes below |
| `source` | what triggered it: `ldapsync`, `directory`, `cli`, `lifecycle` or `purge` |
| `event_time` | the instant of the change (the caller's `now`) |
| `detail` | optional short text: the closure stamp restored, rows closed |
| `creation_time` | when the row was written |

Indexes: `(username, event_time)` for the report and per-user history, and
`(change, event_time)` for "what changed lately".

### The changes and where each is written

| `change` | Written when | Write point |
|---|---|---|
| `created` | the sync makes a new user | `sync_user`, the `User.create` branch |
| `deactivation_pending` | IdM inactive, SAM user active: the stamp is set | `apply_active_transition` |
| `deactivation_canceled` | IdM active while the stamp is pending, user never left `active` | `apply_active_transition` |
| `reactivated` | IdM active for any user with `active=0`, with or without a closure stamp (`detail` says which) | `apply_active_transition` |
| `locked` / `unlocked` | the synced `locked` value differs from the stored one | `sync_user`, compared before `apply_sync` |
| `deactivated` | memberships closed and `active=0` | `finish_user_deactivation` |
| `restored` | memberships reopened after a reactivation | `restore_user_deactivation` (sync hook or `sam-admin user --restore-deactivation`) |
| `purged` | the user row is deleted | `purge_user`, before the delete |

`reactivated` covers the case `apply_active_transition` returns no stamp for: a user made
inactive before the sync's ledger, or created inactive. Production runs with
`LDAPSYNC_LIFECYCLE_ENABLED: "0"`, so this is the common case there.

`apply_active_transition` is also called by the directory apply path (`_person_field` in
`src/sam/manage/directory.py`), reached from the post-commit check when
`DIRECTORY_APPLY_PERSON` is on and from `sam-admin user --directory-apply` whatever the
levers say. Those rows carry `source` `directory` or `cli`. The post-commit check catches
every exception and logs a warning, so its insert failure must not roll back silently
(Failure behavior).

`apply_active_transition` returns the closure stamp today; it keeps that contract and
gains the change it made, or the caller derives it from the before and after values.
Builder's choice, as long as each branch above maps to exactly one change.

### The model

`UserStatusEvent` with a `record(session, user, change, *, source, when, detail=None)`
classmethod that adds the row to the caller's session and does not commit. It is the only
writer. When the setting is off it returns without writing.

### The setting

`USER_STATUS_EVENTS_ENABLED`, read through the app's usual boolean config helper,
absent or `0` means off. In `helm/values.yaml` it is set to `"0"` with a comment that it
stays off until the DDL is applied, so production cannot start writing to a missing table.

### Failure behavior

Decided 2026-12-30: the insert runs in a savepoint (`session.begin_nested()`) inside the
caller's transaction. If it fails, the savepoint is rolled back, the error is logged at
ERROR with the username and change, and the status change carries on and commits.
If the change itself rolls back, its row goes with it.
An error that ends the transaction (deadlock, lost connection) propagates, because the
change is already gone on the server, and the caller fails as any deadlock does today.

This matters because `sam-ldap-syncd` does not replay a failed `PUT user`: a 500 drops that
user's whole update until the next change or full reload (bug N21,
`docs/plans/implemented/SAM_LDAP_SYNCD_REFERENCE.md`). It also keeps the directory
post-commit check, which logs and swallows any exception, from undoing a change because
its row failed. The setting still guards the predictable failure, a missing table, so the
savepoint is for the unexpected ones.

### The re-post wait report

Add a source `user_status_event` to `CLEARING_SOURCES['person']`. It stamps a person
blocker with the earliest `reactivated` or `unlocked` row for the blocker's username
inside the episode, through the existing `_stamp` rule, in one query for all episodes.
`deactivation_canceled` does not clear a blocker: a pending user is still active, so
the roster check never refused them. Update the module docstring's "Unmeasured" list.

## Tests

- The DDL is added to the conftest DDL list, so the suite runs against the real script.
- One test per write point: drive the path, assert one row with the right `change`,
  `source` and `event_time`.
- A change that rolls back leaves no row; the setting off writes nothing.
- A failing insert (forced in the test) rolls back only its savepoint: the status change
  still commits, the error is logged, and the caller sees no exception.
- No change, no row: a sync with the same values writes nothing.
- The ldapsync API tests still pass unchanged (response bytes).
- The report: a person blocker is stamped by a `reactivated` row inside the episode,
  and not by one outside it.

## Rollout

1. Merge with the setting off everywhere.
2. Apply the MySQL script to production SAM and the Postgres script to dev.
3. Turn it on in dev (`helm/values-dev.yaml`), confirm rows on the next syncs.
4. Turn it on in production.
5. After a few weeks, re-read `sam-admin xras --repost-wait` for the person row.

## Left to the builder

Column widths, index names, the `detail` wording, the module the model lives in, and how
`apply_active_transition` reports which change it made.

## Open questions

- Does legacy SAM (Tomcat) still write `users.active` or `users.locked` directly, from its
  UI or by hand? Those writes bypass the log. The ldapsync daemon was repointed to SAMuel
  on 2026-11-02, so every IdM change since then goes through the write points above; the
  180-day window read on 2026-12-30 is mostly from before that. To confirm with Ben.
- Who applies the DDL to production SAM, and when.
