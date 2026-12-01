# Systems Integration APIs

APIs that serve LDAP provisioning tools, PBS batch schedulers, and other HPC systems
integration workflows. All reproduce the legacy SAM Java system
(`sam.ucar.edu/api/protected/admin/`). Sections 1–7 are read-only, share a common design
(bulk raw-SQL or ORM queries, 5-minute response caching, the v1 auth model) and live
under `/api/v1/`. Section 8, the LDAP sync API, writes, is uncached, and keeps legacy's
own paths and auth. New in SAMuel, for HSG: `docs/apis/STORAGE_ACTIONS_API.md`.

---

## Background: Access Branches

HPC resources are grouped into logical *access branches* that map to LDAP
directory trees provisioned on each system:

| Branch     | Purpose                          | Typical resources                   |
|------------|----------------------------------|-------------------------------------|
| `hpc`      | Batch compute accounts           | Derecho, Derecho GPU, Casper, ...   |
| `hpc-data` | Data-access / interactive logins | GLADE, Campaign Store, ...          |
| `hpc-dev`  | Developer / special accounts     | Small set of internal projects      |

The mapping is stored in `access_branch_resource` (join table between
`access_branch` and `resources`).  Only resources with `configurable = TRUE`
are provisioned.

---

## Authentication and Caching

Every endpoint requires authentication and accepts **either** of two paths
(via the `login_or_token_required` decorator in
`src/webapp/utils/api_auth.py`):

- **HTTP Basic Auth (API key)** — the path used by scheduler / LDAP / systems
  tooling, and the recommended path for scripts and cron jobs. Keys are checked
  against `API_KEYS` and `api_credentials`; in production (`RBAC_SOURCE=db`) a key
  also needs an explicit grant: role `api_systems_integration` covers every API
  here but the cache refresh (`sam-admin rbac --grant apikey:NAME --role ...`).
- **Flask-Login session (browser cookie)** — for interactive use in the web UI.
  Session callers additionally need the endpoint's `Permission` (listed per API
  below).

### Calling with an API key

The examples below assume the key's username and password live in environment
variables (keep them out of shell history / source):

```bash
export SAM_API_USER='my-api-user'
export SAM_API_PASS='...'
export SAM_API_BASE='https://samuel.k8s.ucar.edu'

# GET — curl's -u sends the Authorization: Basic header
curl -u "$SAM_API_USER:$SAM_API_PASS" "$SAM_API_BASE/api/v1/queue/" | jq .

# Single resource (URL-encode names with spaces)
curl -u "$SAM_API_USER:$SAM_API_PASS" "$SAM_API_BASE/api/v1/fstree_access/Derecho%20GPU"

# POST refresh — same auth, no CSRF token needed on the token path
curl -X POST -u "$SAM_API_USER:$SAM_API_PASS" "$SAM_API_BASE/api/v1/queue/refresh"
```

Generate a key with `python scripts/gen_api_key.py` and add its bcrypt hash to
the deployment's `API_KEYS` config.

> **Runnable companion:** `api-demo/systems-integration/` holds a bash and a
> Python worked example per API below (read, then `POST .../refresh`) using the
> same `SAM_API_USER` / `SAM_API_PASS` / `SAM_API_BASE` env vars;
> `api-demo/run_all.sh` doubles as a post-deploy smoke test.

### Caching

- **Cache**: Responses are cached for **5 minutes** (`SimpleCache` in
  development, configurable for production).
- **Cache invalidation**: `POST .../refresh` clears the cache immediately.

---

## 1. Directory Access API

**Base URL**: `/api/v1/directory_access/`  
**Legacy equivalent**: `GET /api/protected/admin/sysacct/directoryaccess`  
**Permission required**: `VIEW_USERS`  
**Source**: `src/webapp/api/v1/directory_access.py`, `src/sam/queries/directory_access.py`

Provides the unix group and account data that LDAP provisioning systems use to
create and maintain accounts on HPC resources.  Returns three layers of group
membership and full unix account details (uid, gid, home directory, shell, gecos)
for every active user on each access branch.

### Endpoints

#### `GET /api/v1/directory_access/`

Returns data for **all** access branches.

**Response schema**:

```json
{
  "accessBranchDirectories": [
    {
      "accessBranchName": "hpc",
      "unixGroups": [
        {
          "accessBranchName": "hpc",
          "groupName":        "wyom0218",
          "gid":              68283,
          "usernames":        ["benkirk", "jsmith", "...]
        },
        {
          "accessBranchName": "hpc",
          "groupName":        "ncar",
          "gid":              1000,
          "usernames":        ["benkirk", "jsmith", "..."]
        }
      ],
      "unixAccounts": [
        {
          "accessBranchName": "hpc",
          "username":         "benkirk",
          "uid":              12345,
          "gid":              1000,
          "homeDirectory":    "/glade/u/home/benkirk",
          "loginShell":       "/bin/bash",
          "name":             "Benjamin Kirk",
          "upid":             9876,
          "gecos":            "Benjamin Kirk,UCAR/USS,"
        }
      ]
    },
    {
      "accessBranchName": "hpc-data",
      "unixGroups": [...],
      "unixAccounts": [...]
    },
    {
      "accessBranchName": "hpc-dev",
      "unixGroups": [...],
      "unixAccounts": [...]
    }
  ]
}
```

#### `GET /api/v1/directory_access/<branch>`

Returns data for a **single** access branch.  Response shape is identical —
`accessBranchDirectories` will contain exactly one entry.

Returns **404** if the branch name is not recognized or has no data.

**Example**: `GET /api/v1/directory_access/hpc`

#### `POST /api/v1/directory_access/refresh`

Invalidates the response cache.  The next GET request will recompute from the
database.

**Response**: `{"status": "ok"}`

---

### Group Pipeline

Unix groups are assembled in three layers (matching the legacy
`HibernateSysAcctQuery` pipeline):

1. **Implicit project groups** — every active project with a current allocation
   (within the 90-day grace period) linked to the branch via
   `account → resource → access_branch_resource`.  Group name = lowercase
   `projcode`; GID = `project.unix_gid`.

2. **Explicit adhoc groups** — `AdhocGroup` records whose tags match an access
   branch name (`adhoc_group_tag.tag = access_branch.name`).  Members come
   from `adhoc_system_account_entry`.

3. **Global `ncar` group** (GID 1000) — every user already present on the
   branch is injected as a member.  This group always exists on every branch.

The result dict returned by `group_populator()` also contains a symmetric
`user_groups` index for O(1) per-user group lookups:

```python
branch_data['user_groups']['benkirk']
# → [{"group_name": "wyom0218", "gid": 68283},
#    {"group_name": "ncar",     "gid": 1000}, ...]
```

---

### Unix Account Fields

| Field           | Source                                                          |
|-----------------|-----------------------------------------------------------------|
| `username`      | `users.username`                                                |
| `uid`           | `users.unix_uid`                                               |
| `gid`           | `users.primary_gid` (default: 1000)                            |
| `homeDirectory` | `user_resource_home.home_directory` → resource default → `/home/<username>` |
| `loginShell`    | `user_resource_shell` → resource default → `/bin/tcsh`          |
| `name`          | `nickname` (or `first_name`) + `last_name`                     |
| `upid`          | `users.upid`                                                    |
| `gecos`         | `"{name},{org},{phone}"` — see below                            |

**gecos format**: `"{name},{org},{phone}"`
- `org`: `"UCAR/{acronym}"` for internal staff (from `user_organization`),
  institution name for external users (from `user_institution`), empty if neither.
- `phone`: UCAR Office phone preferred over External Office phone; empty if none.

**hpc-data kludge**: home directory and login shell for the `hpc-data` branch
are resolved using the `GLADE*` resource attributes rather than the `hpc-data`
access branch resource.  This reproduces legacy behavior.

---

### Constants

Defined in `src/sam/queries/directory_access.py` (with the group-name
defaults re-exported from `src/sam/core/groups.py`) matching
`Constants.java`:

| Constant                     | Value      | Meaning                                      |
|------------------------------|------------|----------------------------------------------|
| `ACCESS_GRACE_PERIOD`        | 90 days    | Allocations expired within this window are included |
| `DEFAULT_COMMON_GROUP`       | `"ncar"`   | Name of the system-wide default unix group (from `sam.core.groups`) |
| `DEFAULT_COMMON_GROUP_GID`   | 1000       | GID for the `ncar` group; also the fallback when `primary_gid` is NULL |
| `DEFAULT_SHELL`              | `/bin/tcsh`| Fallback login shell                         |
| `DEFAULT_HOME_BASE`          | `/home`    | Fallback home directory base path            |

---

### Scale (production approximate)

| Branch   | Unix Groups | Unix Accounts |
|----------|-------------|---------------|
| hpc      | ~1,600      | ~4,300        |
| hpc-data | ~1,600      | ~4,300        |
| hpc-dev  | ~10         | ~30           |

---

## 2. Project Access API

**Base URL**: `/api/v1/project_access/`  
**Legacy equivalent**: `GET /api/protected/admin/sysacct/groupstatus/{access_branch}`  
**Permission required**: `VIEW_PROJECTS`  
**Source**: `src/webapp/api/v1/project_access.py`, `src/sam/queries/project_access.py`

Provides per-access-branch project group status: which projects are active on
each branch, which resources they hold allocations on, and the current
allocation lifecycle status.  Companion to the Directory Access API.

### Endpoints

#### `GET /api/v1/project_access/`

Returns status for **all** access branches.

**Response schema**:

```json
{
  "hpc": [
    {
      "groupName":    "wyom0218",
      "panel":        "WRAP",
      "autoRenewing": false,
      "projectActive": true,
      "status":       "ACTIVE",
      "days_remaining": 452,
      "expiration":   "2028-07-01",
      "resourceGroupStatuses": [
        {"resourceName": "Derecho",        "endDate": "2028-07-01"},
        {"resourceName": "Derecho GPU",    "endDate": "2028-07-01"},
        {"resourceName": "Casper",         "endDate": "2028-07-01"},
        {"resourceName": "Campaign_Store", "endDate": "2028-07-01"}
      ]
    },
    {
      "groupName":    "uclb0049",
      "panel":        "UNIV USS",
      "autoRenewing": false,
      "projectActive": true,
      "status":       "DEAD",
      "days_expired": 124,
      "expiration":   "2025-12-01",
      "resourceGroupStatuses": [
        {"resourceName": "Derecho", "endDate": "2025-12-01"}
      ]
    }
  ],
  "hpc-data": [...],
  "hpc-dev":  [...]
}
```

Projects are sorted alphabetically by `groupName` within each branch.

#### `GET /api/v1/project_access/<branch>`

Returns status for a **single** access branch.  Response is a dict with one
key (the branch name) to keep the shape consistent with the all-branches route:

```json
{"hpc": [...]}
```

Returns **404** if the branch name is not recognized or has no data.

**Example**: `GET /api/v1/project_access/hpc-dev`

#### `POST /api/v1/project_access/refresh`

Invalidates the response cache.

**Response**: `{"status": "ok"}`

---

### Response Fields

| Field                    | Type    | Description                                              |
|--------------------------|---------|----------------------------------------------------------|
| `groupName`              | string  | Lowercase project code (`projcode`)                      |
| `panel`                  | string  | `panel.panel_name` (e.g. `"UNIV USS"`, `"CSLAP"`) — NOT the allocation-type name |
| `autoRenewing`           | bool    | `true` when `panel` in {`NCAR Labs`, `CSLAP`} (legacy derivation) |
| `projectActive`          | bool    | `project.active` flag                                    |
| `status`                 | string  | See status values below                                  |
| `days_remaining`         | int     | Days until expiration — present when `ACTIVE` or `EXPIRING` |
| `days_expired`           | int     | Days since expiration — present when `EXPIRED` or `DEAD` |
| `expiration`             | string  | ISO date (`YYYY-MM-DD`): max `end_date` across all resources |
| `resourceGroupStatuses`  | array   | Per-resource `{resourceName, endDate}` pairs             |

---

### Status Values

Status is computed from the maximum allocation `end_date` across all resources
for the project.  Thresholds match legacy Java `DefaultGroupStatusQuery` and
`InfrastructureConfig` defaults:

| Status      | Condition                                    | Extra field      |
|-------------|----------------------------------------------|------------------|
| `ACTIVE`    | Expires more than **30 days** in the future  | `days_remaining` |
| `EXPIRING`  | Expires within the next **30 days**          | `days_remaining` |
| `EXPIRED`   | Expired **1–90 days** ago                    | `days_expired`   |
| `DEAD`      | Expired **more than 90 days** ago            | `days_expired`   |

Projects whose last allocation expired more than **180 days** ago are excluded
from results entirely (controlled by `dead_cutoff_days`).

> **Note**: The legacy Java endpoint emitted only `ACTIVE` and `DEAD`.  `EXPIRING`
> and `EXPIRED` are new states added here for finer-grained consumer logic (e.g.
> expiration notifications, grace-period workflows).

---

### Constants

Defined in `src/sam/queries/project_access.py`, all matching
`InfrastructureConfig.java` defaults:

| Constant              | Value    | Java property                              | Meaning                                    |
|-----------------------|----------|--------------------------------------------|-------------------------------------------|
| `ACCESS_GRACE_PERIOD` | 90 days  | `accessBranch.group.active.gracePeriod`    | `EXPIRED` vs `DEAD` boundary              |
| `DEAD_CUTOFF_DAYS`    | 180 days | `accessBranch.group.query.gracePeriod`     | Projects older than this are omitted      |
| `WARNING_PERIOD_DAYS` | 30 days  | `accessBranch.group.warningPeriod`         | `ACTIVE` vs `EXPIRING` boundary           |

---

### Scale (production approximate, hpc branch)

| Status   | Count  |
|----------|--------|
| ACTIVE   | ~1,200 |
| EXPIRING | ~85    |
| EXPIRED  | ~73    |
| DEAD     | ~88    |
| **Total**| **~1,450** |

---

## 3. FairShare Tree API

**Base URL**: `/api/v1/fstree_access/`  
**Legacy equivalent**: `GET /api/protected/admin/ssg/fairShareTree/v3/<Resource>`  
**Permission required**: `VIEW_PROJECTS`  
**Source**: `src/webapp/api/v1/fstree_access.py`, `src/sam/queries/fstree_access.py`

Provides the PBS batch scheduler fairshare tree: a hierarchical grouping of active
HPC/DAV projects by `Facility → AllocationType → Project → Resource`, with per-node
fairshare percentages and, at the resource level, allocation amounts, adjusted charge
usage, balance, and active user rosters.

### Endpoints

#### `GET /api/v1/fstree_access/`

Returns the fairshare tree for **all** HPC+DAV resources.

**Response schema**:

```json
{
  "name": "fairShareTree",
  "facilities": [
    {
      "name": "CSL",
      "description": "Climate Simulation Laboratory",
      "fairSharePercentage": 31.0,
      "allocationTypes": [
        {
          "name": "C_CSL",
          "description": "CSL",
          "fairSharePercentage": 0.0,
          "projects": [
            {
              "projectCode": "P93300041",
              "active": true,
              "resources": [
                {
                  "name": "Derecho",
                  "accountStatus": "Normal",
                  "cutoffThreshold": 100,
                  "adjustedUsage": 48883597,
                  "balance": 2616402,
                  "allocationAmount": 51500000,
                  "users": [
                    {"username": "travisa", "uid": 29642},
                    {"username": "bonan",   "uid": 4681}
                  ]
                }
              ]
            }
          ]
        }
      ]
    },
    {"name": "NCAR", "...": "..."},
    {"name": "UNIV", "...": "..."}
  ]
}
```

Projects are sorted alphabetically by `projectCode` within each `AllocationType`.

#### `GET /api/v1/fstree_access/<resource_name>`

Returns the tree filtered to a **single resource**.  Response shape is identical —
only resource entries matching the requested resource appear under each project.

Resource names with spaces must be URL-encoded by the caller:

```
GET /api/v1/fstree_access/Derecho
GET /api/v1/fstree_access/Derecho%20GPU
GET /api/v1/fstree_access/Casper
```

Returns **404** if the resource name is not recognized or has no active project data.

#### `POST /api/v1/fstree_access/refresh`

Invalidates the response cache.  The next GET will recompute from the database.

**Response**: `{"status": "ok"}`

---

### Tree Hierarchy

The tree mirrors the `Facility → Panel → AllocationType → Project` taxonomy stored
in the SAM database:

| Level | DB source | Notes |
|---|---|---|
| `facilities[].name` | `facility.facility_name` | Active facilities only |
| `facilities[].fairSharePercentage` | `facility_resource.fair_share_percentage` (if set) else `facility.fair_share_percentage` | Resource-specific override takes precedence |
| `allocationTypes[].name` | `{facility.code}_{allocation_type.replaceAll("\\W","")}` | e.g. CSL facility + "CSL" type → `"C_CSL"`, NCAR + "Director Reserve" → `"N_DirectorReserve"` |
| `allocationTypes[].fairSharePercentage` | `allocation_type.fair_share_percentage` | |
| `projects[].projectCode` | `project.projcode` | Original case (not lowercased) |

---

### Resource-Level Fields

| Field | Type | Source |
|---|---|---|
| `name` | string | `resources.resource_name` |
| `accountStatus` | string | Computed — see below |
| `cutoffThreshold` | int | `account.cutoff_threshold` (default: 100) |
| `adjustedUsage` | int | `SUM(comp+dav charges) + SUM(charge_adjustments)` over active allocation window |
| `balance` | int | `allocationAmount - adjustedUsage` |
| `allocationAmount` | int | `allocation.amount` for the current active allocation |
| `users[].username` | string | `users.username` |
| `users[].uid` | int | `users.unix_uid` |

**adjustedUsage** includes `comp_charge_summary` + `dav_charge_summary` +
`charge_adjustment` records within `[allocation.start_date, allocation.end_date]`.
This matches the legacy Java `ProjectAccountDetailDTO.getDebit()` definition.

**balance** = `allocationAmount - adjustedUsage`.

**adjustedUsage** is computed via MPTT subtree rollup — a parent project's usage
includes charges from all descendant sub-projects.  This matches the legacy Java
`ProjectAccountTreeQuery` behavior.

**accountStatus** values (priority order, matching `DefaultAccountStatusCalculator.java`):

| Priority | Value | Condition |
|---|---|---|
| 1 | `"Overspent"` | `adjustedUsage > allocationAmount` |
| 2 | `"Exceed Two Thresholds"` | both N-day usage windows exceeded per-account thresholds |
| 3 | `"Exceed One Threshold"` | exactly one N-day window exceeded |
| 4 | `"Normal"` | default |

**N-day threshold logic** (from `NDayUsagePeriod.java`):
```
threshold_alloc = P × allocationAmount / (end_date − start_date, in calendar days)
use_limit       = threshold_alloc × (account.first_threshold or second_threshold) / 100
exceeded        = window_charges_in_P_days > use_limit
```
where P ∈ {30, 90} days.  Threshold percentages come from `account.first_threshold`
(30-day) and `account.second_threshold` (90-day).  Both are `NULL` for ~99.7% of
accounts, so the threshold check is skipped for almost all accounts.
The divisor is legacy's day count (364 for a year-long allocation), shared with the rolling
windows and HEUV since 2026-10 (#786); `useLimitCharges`/`pctUsed` from earlier runs used 363,
about 0.3% apart.

**Parent → child propagation**: If a parent project's `accountStatus` is non-Normal,
that status cascades to all child projects on the same resource (pre-order walk,
matching `DefaultAccountStatusCalculator.defineStatusFromParent()`).

---

### Resource Scope

Resources included match `FairshareTreeResourceSelector.java`'s filter of
`ActivityType IN (HPC, DAV, COMP)` — mapped to `resource_type IN ('HPC', 'DAV')`
in the Python schema, combined with `configurable = TRUE`:

| Resource | Type |
|---|---|
| Derecho, Derecho GPU | HPC |
| Casper GPU | HPC |
| Gust, Gust GPU | HPC |
| Cheyenne, Laramie, DNext | HPC |
| Casper, Anemone | DAV |

---

### Constants

No grace-period cutoffs apply (unlike `project_access`).  All active projects
(those with a current non-deleted allocation) appear in the tree.

---

### Scale (production approximate)

| Resource | Facilities | Projects |
|---|---|---|
| Derecho | 6 | ~1,260 |
| Casper | 6 | ~1,430 |
| All HPC+DAV | 6 | ~1,470 (combined unique) |

---

### Performance

| Request | Uncached | Cached |
|---|---|---|
| Single resource (e.g. `Derecho`) | ~0.7s | near-instant |
| All HPC+DAV resources | ~2.8s | near-instant |

Charge aggregation uses `batch_charges` (VALUES CTE primary
path) — one query per charge model with all account IDs and date windows inlined.
This avoids the LEFT JOIN fanout on charge summary tables that would otherwise
produce hundreds of millions of intermediate rows.

---

## 4. Queue API

**Base URL**: `/api/v1/queue/`  
**Legacy equivalent**: `GET /api/protected/admin/ssg/queue` (+ `/queue/<resource>`)  
**Permission required**: `VIEW_RESOURCES`  
**Source**: `src/webapp/api/v1/queue.py`, `src/sam/queries/queue_access.py`

Provides the active job-queue configuration (wallclock limits, class-of-service
ids, validity windows) that the PBS batch scheduler and systems-integration
tooling use to configure queues on each HPC resource.

### Endpoints

#### `GET /api/v1/queue/`

Returns active queues for **all** active resources.

**Response schema**:

```json
{
  "name": "queues",
  "resources": [
    {
      "resourceName": "Derecho",
      "queues": [
        {
          "queueName": "main",
          "wallClockHoursLimit": 12.0,
          "startDate": "2023-01-01T00:00:00",
          "endDate": null,
          "cosId": 5
        }
      ]
    }
  ]
}
```

Resources are sorted alphabetically by `resourceName`; queues are sorted by
`queueName` within each resource.

#### `GET /api/v1/queue/<resource_name>`

Returns queues for a **single** resource.  Response shape is identical —
`resources` will contain exactly one entry.  Resource names with spaces must be
URL-encoded by the caller (e.g. `Derecho%20GPU`).

Returns **404** if the resource name is not recognized or has no active queues.

**Example**: `GET /api/v1/queue/Derecho`

#### `POST /api/v1/queue/refresh`

Invalidates the response cache.

**Response**: `{"status": "ok"}`

### Response Fields

| Field                 | Type        | Source                                      |
|-----------------------|-------------|---------------------------------------------|
| `resourceName`        | string      | `resources.resource_name`                   |
| `queueName`           | string      | `queue.queue_name`                          |
| `wallClockHoursLimit` | float/null  | `queue.wall_clock_hours_limit`              |
| `startDate`           | string/null | `queue.start_date` (ISO-8601)               |
| `endDate`             | string/null | `queue.end_date` (ISO-8601, end-of-day)     |
| `cosId`               | int/null    | `queue.cos_id` (class-of-service id)        |

### Active-Filter Semantics

A queue appears when **both** `Queue.is_active` and `Resource.is_active` are true
(the universal `is_active` hybrids — see CLAUDE.md §5).  The legacy Java
`DefaultQueueQuery.findAllActive()` filtered on `end_date >= today OR end_date IS
NULL` **plus** resource-active, but did **not** check the queue's own
`start_date`.  Using `Queue.is_active` adds that `start_date <= now` bound — a
deliberate, negligible tightening (future-dated queues are vanishingly rare; the
parity harness absorbs any such row with a count tolerance).

### Scale (production approximate)

One entry per active HPC/DAV resource (~6 resources), each with tens of queues.

---

## 5. WallClock Exemption API

**Base URL**: `/api/v1/wallclock_exemption/`  
**Legacy equivalent**: `GET /api/protected/admin/ssg/wallClockExemption`  
**Permission required**: `VIEW_RESOURCES`  
**Source**: `src/webapp/api/v1/wallclock_exemption.py`, `src/sam/queries/wallclock_exemption_access.py`

Provides the active per-user queue wallclock overrides that let named users run
jobs beyond a queue's default wallclock limit for a bounded time window.
Consumed by the PBS batch scheduler alongside the Queue API.

### Endpoints

#### `GET /api/v1/wallclock_exemption/`

Returns active exemptions for **all** resources.

**Response schema**:

```json
{
  "name": "exemptions",
  "resources": [
    {
      "resourceName": "Derecho",
      "queues": [
        {
          "queueName": "main",
          "limits": [
            {"username": "benkirk", "wallClockLimit": 48.0}
          ]
        }
      ]
    }
  ]
}
```

Resources / queues / user limits are each sorted by name for stable output.

#### `GET /api/v1/wallclock_exemption/<resource_name>`

Returns exemptions for a **single** resource.  Response shape is identical.
Resource names with spaces must be URL-encoded.  This per-resource variant is a
convenience added for symmetry with the Queue API — the **legacy endpoint has no
per-resource route**.

Returns **404** if the resource name is not recognized or has no active exemptions.

**Example**: `GET /api/v1/wallclock_exemption/Derecho`

#### `POST /api/v1/wallclock_exemption/refresh`

Invalidates the response cache.

**Response**: `{"status": "ok"}`

### Response Fields

| Field           | Type   | Source                                              |
|-----------------|--------|-----------------------------------------------------|
| `resourceName`  | string | `resources.resource_name` (via queue)               |
| `queueName`     | string | `queue.queue_name`                                  |
| `username`      | string | `users.username`                                    |
| `wallClockLimit`| float  | `wallclock_exemption.time_limit_hours`              |

### Active-Filter Semantics

An exemption appears when `WallclockExemption.is_active` is true — i.e. today
falls within `[start_date, end_date]`.  This matches the legacy
`activeWallclockExemptions` named query exactly (`DATE(start_date) <= CURDATE()
AND DATE(end_date) >= CURDATE()`).  The legacy query applies **no** active filter
to the resource, queue, or user — only the exemption's own window — and this
implementation does the same.

### Scale (production approximate)

Small — typically a handful of resources, each with a few queues and a modest
roster of user overrides.

---

## 6. Admin Cache Refresh API

**Base URL**: `/api/v1/admin/`  
**Permission required**: `SYSTEM_ADMIN` (session path; the Basic-auth token path
authenticates by API key and bypasses the permission gate, like the other
`/refresh` routes)  
**Source**: `src/webapp/api/v1/admin.py`

A single global cache-invalidation entry point on top of the unified caching
facade (`webapp.caching.caching`). Unlike the per-resource `.../refresh` routes
(which clear only the Flask HTTP-response cache), this can clear **any or all**
of the four cache categories the webapp owns.

### Endpoints

#### `POST /api/v1/admin/cache/refresh`

Clears caches and returns the number of entries cleared per category.

**Query params**:

| Param      | Values                          | Effect                        |
|------------|---------------------------------|-------------------------------|
| `category` | `flask` \| `chart` \| `usage` \| `read_model` \| `scans` \| `jobs` \| `awards` \| `xras_api` | Clear only that category |
| *(omitted)*| —                               | Clear **all** categories      |

**Response**:

```json
{"status": "ok", "cleared": {"awards": 0, "chart": 3, "flask": 12, "jobs": 4, "read_model": 0, "scans": 1, "usage": 0, "xras_api": 0}}
```

With `?category=chart`, only the `chart` key is present. An unrecognized
`category` returns **400**.

**Examples**:

```bash
# Clear everything
curl -X POST -u "$SAM_API_USER:$SAM_API_PASS" \
     "$SAM_API_BASE/api/v1/admin/cache/refresh"

# Clear just the chart SVG caches
curl -X POST -u "$SAM_API_USER:$SAM_API_PASS" \
     "$SAM_API_BASE/api/v1/admin/cache/refresh?category=chart"
```

The `sam-admin cache --refresh [--category X]` CLI wraps this endpoint using the
same `SAM_API_USER` / `SAM_API_PASS` / `SAM_API_BASE` env vars. Admins can also
clear caches from **Admin > Configuration > Caching** via the "Clear…" dropdown
(gated on `SYSTEM_ADMIN`).

**Worker affinity**: with the in-process cache fallback (no Redis) and multiple
gunicorn workers, a single call only clears the worker that served it. With
Redis configured (production) the shared stores clear globally.

---

## 7. Disk Quota API

**Base URL**: `/api/v1/disk_quota/`  
**Permission required**: `VIEW_PROJECTS` (legacy gated `ROLE_API_DASG`; SAM has
no disk-specific permission)  
**Source**: `src/webapp/api/v1/disk_quota.py`, `src/sam/queries/disk_quota.py`,
`src/sam/schemas/disk_quota.py`

Reproduces legacy `GET /api/protected/admin/dasg/diskquota` — one record per
DISK account whose project is active, whose resource is commissioned, and which
has a currently-active allocation. Consumed by DASG for disk provisioning.

**This is the reference for the "legacy shape via a declared schema" pattern**:
the camelCase contract is declared with marshmallow `data_key`
(`DiskQuotaSchema`), not hand-built in the query layer — unlike the older
legacy-compat endpoints (see .claude/rules/webapp-api.md, "Output shaping").

### Endpoints

`GET /api/v1/disk_quota/` — full list. `POST /api/v1/disk_quota/refresh` —
invalidate the cache.

### Response Fields

| Field          | Type          | Description                                               |
|----------------|---------------|-----------------------------------------------------------|
| `projcode`     | string        | Project code                                              |
| `groupName`    | string        | Lowercase `projcode`                                      |
| `dataManager`  | string\|null  | Project admin username, else project lead username        |
| `resourceName` | string        | Disk resource name                                        |
| `quota`        | float\|null   | Latest allocation `amount` (null-end_date, else max end_date) |
| `paths`        | array[string] | Active project directories resolving to this resource, sorted |

`paths` resolution mirrors legacy `DiskResourceByPathSelector`: a directory
belongs to the disk resource whose `root_directory` is the longest prefix of the
directory name (`disk_resource_root_directory`).

> **Difference from legacy** (explainable): resource eligibility uses the house
> `Resource.is_active` hybrid (CLAUDE.md § 5), which treats a NULL
> `commission_date` as commissioned; legacy required `commission_date <= NOW()`.
> Immaterial for real disk resources, which always carry a commission date.

---

## 8. LDAP Sync API

**Base URL**: `/api/protected/admin/` (legacy's prefix: `sam-ldap-syncd` repoints by
`SAM_URL` alone)  
**Auth**: HTTP Basic, a DB `api_credentials` key holding `ROLE_API_ADMIN`; the 401
challenge is literally `Basic realm="Realm"`  
**Source**: `src/webapp/api/ldapsync/`, `src/sam/{queries,manage}/` (`ldapsync`,
`user_lifecycle`, `purge`, `lifecycle`, `employment`), `src/sam/schemas/ldapsync.py`

The identity mirror: the daemon pushes institutions, organizations, users, unix groups
and GID blocks from the UCAR directory, and reads project groups and collaborator
expiry back. Contract rules, levers and every deviation from legacy:
[`docs/plans/implemented/LDAP_SYNC_API.md`](../plans/implemented/LDAP_SYNC_API.md) § 10.

| Method | Path | Answer |
|---|---|---|
| GET | `ldapsync/{institution,organization,user,group,gidAllocation,projectGroup,groupTag,status}`, `ldapsync/user/<uid>` | collections; an unknown user is 200 empty, never 404 |
| PUT | `ldapsync/{institution,organization,user,group,gidAllocation}` | upsert; the key as a bare JSON integer |
| GET / DELETE | `{user,group,institution,organization}PurgePermit` / `...Purge` | permit `{<key>, purgeable, message}`; purge 200 empty |
| GET | `userlifecycle/collabexpiryupdates`, `userlifecycle/pendingdeactivations/<h>` | collaborator keep-alive; pending usernames |
| PUT | `userlifecycle/deactivate/<username>` | finish one deactivation |

Levers `LDAPSYNC_PURGE_ENABLED`, `LDAPSYNC_LIFECYCLE_ENABLED` and
`LDAPSYNC_RESTORE_ON_REACTIVATE` ship off in `helm/values.yaml`. Operator undo:
`sam-admin user <u> --deactivation`.
With `DIRECTORY_CHECK_ON_SYNC` on and a directory configured, each user, organization,
institution and group PUT is followed, after its commit, by one read of that record from the
directory and one log line of the differences; fail-open (`docs/plans/implemented/DIRECTORY_CLIENT.md`).

The researcher portal's feed, `/api/protected/heuv/v1`, has its own page: [`HEUV_API.md`](HEUV_API.md).

---

## Common Design Notes

### Shared Infrastructure

`directory_access` and `project_access` use the same `access_branch_resource`
JOIN pattern to filter by branch:

```sql
JOIN resources AS r          ON (a.resource_id = r.resource_id AND r.configurable IS TRUE)
JOIN access_branch_resource AS abr  ON r.resource_id = abr.resource_id
JOIN access_branch AS ab     ON abr.access_branch_id = ab.access_branch_id
WHERE (:branch IS NULL OR ab.name = :branch)
```

`fstree_access` uses a different join path through the facility taxonomy:

```sql
JOIN facility f
JOIN panel pa            ON (pa.facility_id = f.facility_id AND pa.active IS TRUE)
JOIN allocation_type at  ON (at.panel_id    = pa.panel_id   AND at.active IS TRUE)
JOIN project p           ON (p.allocation_type_id = at.allocation_type_id AND p.active IS TRUE)
JOIN account a           ON (a.project_id = p.project_id AND a.deleted IS FALSE)
JOIN resources r         ON (r.resource_id = a.resource_id AND r.configurable IS TRUE)
JOIN resource_type rt    ON (rt.resource_type_id = r.resource_type_id
                              AND rt.resource_type IN ('HPC', 'DAV'))
WHERE (:resource IS NULL OR r.resource_name = :resource)
```

### Performance

All three APIs use raw SQL with bulk fetches to avoid N+1 ORM loads.
Python-side aggregation assembles the nested response structure.
Cached responses are near-instant; see per-API scale tables for uncached times.

### Comparing with the Legacy System

The new APIs were validated against the live legacy system
(`sam.ucar.edu/api/protected/admin/`) via the standalone parity harness
(`utils/parity/check_legacy_apis.py`; run with `--api queue` / `--api wallclock`):

| API              | Legacy count | New count | Gap explanation                          |
|------------------|-------------|-----------|------------------------------------------|
| directory_access groups   | ~1,600 / branch | ~1,600 / branch | 1 project missing (DB mirror lag) |
| directory_access accounts | ~4,300 / branch | ~4,300 / branch | 1 user missing (same DB mirror lag) |
| project_access hpc        | 1,419       | ~1,463    | New API has wider `DEAD` window (180d vs legacy ~124d effective window); `EXPIRING`/`EXPIRED` states are new |
| project_access hpc-dev    | 8           | 8         | Exact match                              |
| fstree_access Derecho     | ~1,260      | ~1,257    | ~3 projects missing (DB mirror lag; same root cause as above) |
| queue                     | _run harness_ | _run harness_ | New excludes future-dated queues (`Queue.is_active` start_date bound) — absorbed by count tolerance |
| wallclock_exemption       | _run harness_ | _run harness_ | Exemption date-window filter matches legacy exactly |
| disk_quota                | 590         | 590       | Exact on identical data (dataManager / quota / paths all match) |

The one consistent gap (1 project, 1 user across LDAP APIs; ~3 projects in fstree)
is a known local database mirror sync lag — not a code defect.

**`project_access` expiration — an explainable legacy bug.** For a project whose
latest allocation was *soft-deleted and replaced* (only `ufsu0023` in prod today),
legacy reports the later, deleted allocation's date because its groupstatus SQL
omits the `deleted` filter; the new API excludes deleted rows (correct — a deleted
allocation must not extend reported expiration or LDAP access). The parity
expiration check allows this **legacy-later-than-new** direction and still fails on
**new-later-than-legacy** (a real regression).

### Cache Refresh Workflow

```bash
# Invalidate all caches after a bulk SAM update.
# Uses the API-key Basic Auth path (see "Calling with an API key" above).
export SAM_API_USER='my-api-user'
export SAM_API_PASS='...'
export SAM_API_BASE='https://samuel.k8s.ucar.edu'

for api in directory_access project_access fstree_access queue wallclock_exemption disk_quota; do
  curl -X POST -u "$SAM_API_USER:$SAM_API_PASS" "$SAM_API_BASE/api/v1/$api/refresh"
done
```
