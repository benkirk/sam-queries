# Storage Actions API

`GET /api/v1/storage/actions`: the storage quota work SAM wants HSG to do, per
resource, from the latest quota report the lane uploads. The runnable companion
is `api-demo/systems-integration/storage_actions.sh` (and `.py`).

It reads what the `storage_quota_tickets` task and `sam-admin storage drift`
read (`storage_drift.load_resource` in `src/sam/queries/storage_drift.py`), so
the API, the HSG digest ticket and the operator listing cannot disagree. Plan
and decisions: `docs/plans/STORAGE_QUOTA_API_HANDOFF.md`.

## Request

```bash
curl -u "$SAM_API_USER:$SAM_API_PASS" \
  "$SAM_API_BASE/api/v1/storage/actions?resource=Campaign_Store&facility=UNIV"
```

| Parameter | Meaning |
|---|---|
| `resource` | One trusted resource (`Campaign_Store`, `Destor`); anything else is a 400 naming the legal values. Absent: every one. |
| `facility` | Repeatable (or comma-separated), case-insensitive; `facilities` is accepted too. Absent: the deployment's `SAM_TASKS_STORAGE_FACILITIES` (UNIV and WNA in production), the facilities the digest covers. `facility=all`: every facility. |

Any other parameter is a 400 naming the legal ones, so a misspelled filter cannot
fall back to the default silently.

Authentication: an API key (HTTP Basic) or a session, holding
`view_storage_actions`. Under `RBAC_SOURCE=db` a key needs that grant
(`sam-admin rbac --grant apikey:<name> --permission view_storage_actions`). The
response is not cached: every call reads the stored report and live SAM, so open
ticket keys are current. It costs about 16 statements.

## Response

```json
{
  "kind": "storage_actions",
  "as_of": "2026-12-01T09:31:02",
  "facilities": ["UNIV", "WNA"],
  "facility_source": "default",
  "resources": [{
    "resource": "Campaign_Store", "source": "glade-json",
    "snapshot_date": "2026-12-01T09:05:10", "generated_at": "2026-12-01T09:18:07",
    "age_days": 0, "usable": true, "reason": null,
    "expiry_probe": {"prefix": ".expired-", "probed": 709, "unreadable": 0},
    "counts": {"create": 6, "adjust": 3, "split": 0, "expire": 40, "restore": 1,
               "hidden": 44, "unverified": 0},
    "actions": [{"action": "adjust", "resource": "Campaign_Store", "projcode": "UMIC0104", "target_tib": 15.0,
                 "current_tib": 5.0, "filesets": [{"path": "/gpfs/csfs1/univ/umic0104",
                 "projcode": "UMIC0104", "limit_tib": 5.0}], "ticket": "RC-41200", "...": "..."}],
    "hidden": [{"resource": "Campaign_Store", "projcode": "UAHV0006", "path": "/gpfs/csfs1/univ/uahv0006",
                "hidden_on": "2026-10-15", "expired_dirs": [".expired-2026-10-15"], "...": "..."}]
  }]
}
```

`facility_source` is `default`, `request` or `all`; `facilities` is empty for
`all` (and for a deployment whose lever is empty). Keys are snake_case; dates are
ISO, and times carry no zone (naive Mountain, as SAM stores them); TiB values are
rounded to two places. The field list is declared in
`src/sam/schemas/storage_actions.py`.

### Actions

One action shape serves all five; a field an action does not use is `null`. Each action
and hidden row carries its `resource` (`Campaign_Store` is GPFS, `Destor` Lustre), so a
flattened list of a default call still says which filesystem a change belongs to.

| `action` | When | Key fields |
|---|---|---|
| `create` | An allocation changed in the last 90 days has no quota | `target_tib`, `changed`, `comment`, `allocation_end`, `lead` |
| `adjust` | The quota differs from SAM's amount, changed in the last 90 days | `current_tib`, `target_tib`, `filesets` |
| `split` | One allocation covers several projects' filesets: set the total, split as the project directs | `current_tib` (sum), `target_tib` (total), `filesets` |
| `expire` | More than 90 days past the allocation's end, and the probe found no `.expired-*` directory | `current_tib`, `usage_tib`, `files`, `days_since_end` |
| `restore` | An active project's fileset still holds a `.expired-<date>/` directory: its users cannot reach that data | `hidden_on`, `expired_dirs`, `current_tib`; `allocation_end` and `lead` are the covering allocation's (its own or an ancestor's) |

`create`, `adjust` and `split` are listed whether or not they are on a ticket;
`ticket` is the open digest ticket's key, `prior_ticket` the ticket an earlier
ask for the same account was on. A poller's natural key is
`(resource, projcode, target_tib)`, or the path for `expire` and `restore`.

## The three hidden answers

HSG hides an expired fileset by moving its contents into
`<fileset>/.expired-<YYYY-MM-DD>/`. The quota file cannot show that, so the lane
looks in every fileset root each hour and reports one of three answers:

- **hidden**: a `.expired-*` directory exists. The fileset is listed under
  `hidden` (with the space a batch delete would reclaim), never as an action.
- **not hidden**: the root was read and holds none. Past the 90 days, `expire`.
- **could not look**: the root was unreadable, or the lane did not probe. Counted
  as `unverified`, never listed as work. Until the lane image carries the probe,
  every expired fileset is `unverified` and no `expire` is listed.

## `usable: false`

A resource whose report is `missing`, `stale` (older than 3 days) or `filtered`
(cut to some facilities or projects) answers `usable: false`, that `reason`,
zero counts and empty lists, still with HTTP 200. Absent items would otherwise
read as done. It is the same refusal the ticket task applies before filing, and
the case a poller meets after a lane outage: skip that resource and try later.

Every item is re-checked against live SAM: an expired project that holds an active
allocation on the resource again (renewed since the report) is in neither `expire`
nor `hidden` until the next report.

`review` (older drift), `changed` (SAM moved since the report) and `in_grace`
items are not listed; `sam-admin storage drift` is the view of everything.
