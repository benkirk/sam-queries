# systems-integration/: the provisioning and scheduler feeds

The APIs that LDAP, provisioning and PBS tooling poll. Their JSON keeps the
camelCase shapes of the legacy Java SAM service they replaced, so existing
consumers switched hosts without code changes.

| Script | Endpoint (`/api/v1/...`) | What it carries |
|---|---|---|
| `directory_access` | `directory_access/[<branch>]` | unix accounts and groups per access branch |
| `project_access` | `project_access/[<branch>]` | project groups, status and expiry per branch |
| `fstree_access` | `fstree_access/[<resource>]`, `.../projects/<projcode>`, `.../users/<username>` | the fair-share tree with allocation, usage and balance |
| `fairshare` | `fairshare/<machine>?rollup=&equalize=&format=` | the PBS `resource_group` file built from that tree |
| `queue` | `queue/[<resource>]` | batch queues and their wallclock limits |
| `wallclock_exemption` | `wallclock_exemption/[<resource>]` | users exempt from a queue's limit |
| `disk_quota` | `disk_quota` (one list, every resource) | project storage quotas and paths |
| `storage_actions` | `storage/actions[?resource=&facility=]` | the quota work SAM wants HSG to do (create, adjust, split, expire, restore) and the filesets already hidden |

Every one but `fairshare` caches its response for 5 minutes and has a `POST
.../refresh` that drops the cache; each script ends with it. `fairshare` caches
per argument set and recomputes on `clear_cache=1`; it needs the
hpc-scheduling-tools plugin, and on a server without one (CI) it skips. Resource names with a space are
URL-encoded (`Derecho%20GPU`). A production key needs the
`api_systems_integration` role. `storage_actions` is the exception to all of this: no cache and no refresh, snake_case
keys, and its own `view_storage_actions` grant. The full field reference is SAM's
`docs/apis/SYSTEMS_INTEGRATION_APIs.md`.
