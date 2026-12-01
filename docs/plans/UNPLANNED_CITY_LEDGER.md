# Unplanned-city ledger

The running record of `unplanned-city-sweep` passes (skill: `.claude/skills/unplanned-city-sweep/`).
Each sweep adds an entry. The next window sweep starts from the newest entry's end commit, and the
metrics table shows whether the city is getting more legible or less.

**Entry shape:** date, mode, range or area, end commit, then done (with PR), tried and dropped
(with the measurement), and open. Open items stay on the list until a sweep does them or Ben drops
them. Tick an item when its fix merges.

## Metrics

From `scripts/sweep_inventory.py`, whole tree, run at the end commit.

| date | end commit | private imports (helpers / sites / package-private) | dup-function groups (extra copies) | py-dup-names (names / definitions) | dead CSS classes (dynamic stem) | CSS lines / `!important` / repeated blocks | inline styles (templates) | bs4-classes (uses / classes) | row-buttons | JS shared names / shared events | modal alerts (templates) | helper-bypass (sites) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-03 | `79f1a147` | 70 / 88 / 33 | 9 (10) | — | 38 (17) | 4,789 / 70 / 14 | 405 (106) | — | — | 5 / 4 |
| 2026-10-03 | `5254c65b` + js sweep | 70 / 88 / 33 | 9 (10) | — | 38 (17) | 4,817 / 70 / 14 | 404 (105) | — | — | 5 / 4 |
| 2026-10-04 | `0515333f` + css sweep | 70 / 88 / 33 | 9 (10) | — | 15 (15), 2 kept | 4,631 / 59 / 10 | 404 (105) | — | — | 5 / 4 |
| 2026-10-04 | `75f89900` (base, py) | 70 / 88 / 33 | 9 (10) | 17 / 59 | 15 (15), 2 kept | 4,631 / 59 / 10 | 404 (105) | — | — | 5 / 4 |
| 2026-10-04 | `75f89900` + py sweep | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,631 / 59 / 10 | 404 (105) | — | — | 5 / 4 |
| 2026-10-04 | `21e6bae5` (base, templates) | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,631 / 59 / 10 | 404 (105) | 20 / 3 | — | 5 / 4 |
| 2026-10-04 | `21e6bae5` + templates sweep | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,621 / 57 / 10 | 323 (95) | 0 / 0 | — | 5 / 4 |
| 2026-10-04 | `21e6bae5` + sweep 5 + trees round | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,615 / 57 / 10 | 263 (94) | 0 / 0 | 0 (from 22) | 5 / 4 |
| 2026-10-04 | `21e6bae5` + sweeps 5–7 | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,603 / 54 / 10 | 257 (93) | 0 / 0 | 0 | 5 / 4 |
| 2026-10-04 | `a75b9db7` + project list + headers | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,617 / 54 / 10 | 255 (92) | 0 / 0 | 0 | 5 / 4 | 52 (23) |
| 2026-10-04 | `ede454cf` + modal sweep | 61 / 70 / 33 | 3 (4) | 14 / 46 | 15 (15), 2 kept | 4,699 / 50 / 10 | 216 (80) | 0 / 0 | 0 | 5 / 4 | 20 (14) |
| 2026-10-04 | `36e69595` (base, filters) | 61 / 70 / 33 | 3 (4) | 14 / 46 | 16 (16), 2 kept | 4,714 / 50 / 10 | 216 (80) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 39 |
| 2026-10-05 | `36e69595` + filters sweep | 52 / 61 / 24 | 3 (4) | 14 / 46 | 16 (16), 2 kept | 4,810 / 50 / 10 | 210 (78) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-05 | `97b8d876` + charts sweep | 50 / 59 / 24 | 2 (3) | 14 / 46 | 16 (16), 2 kept | 4,754 / 50 / 9 | 210 (78) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-05 | `2122755e` + sweep 12 (src from the air) | 50 / 59 / 24 | 2 (3) | 14 / 46 | 16 (16), 2 kept | 4,754 / 50 / 9 | 210 (78) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-06 | `b682c918` + Resource Details round A | 50 / 59 / 24 | 2 (3) | 14 / 46 | 20 (20), 2 kept | 4,736 / 50 / 8 | 183 (74) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-06 | `b682c918` + round B (shared-usage grammar) | 50 / 59 / 24 | 2 (3) | 14 / 46 | 20 (20), 2 kept | 4,750 / 50 / 8 | 183 (74) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-06 | `b682c918` + round C (jobs, disk scans, drill macros) | 50 / 59 / 24 | 2 (3) | 14 / 46 | 20 (20), 2 kept | 4,763 / 50 / 8 | 163 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-06 | `5f27d3b7` + round E (mid-word breaks) | 50 / 59 / 24 | 2 (3) | 14 / 46 | 20 (20), 2 kept | 4,810 / 51 / 8 | 163 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-08 | `0bf88a49` + sweep 18 (XRAS incoming vs ACCESS) | 50 / 59 / 24 | 2 (3) | 14 / 46 | 20 (20), 2 kept | 4,810 / 51 / 8 | 163 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-09 | `afafd5b9` + sweep 19 (#773 from the air) | 50 / 59 / 24 | 1 (2) | 15 / 49 | 20 (20), 2 kept | 4,822 / 51 / 7 | 165 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-09 | `2af64319` + sweep 20 (`src/cli`) | 49 / 58 / 24 | 1 (2) | 14 / 46 | 20 (20), 2 kept | 4,822 / 51 / 7 | 165 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-10 | `bd428a14` + sweep 21 (HEUV port, #786) | 49 / 58 / 24 | 1 (2) | 14 / 46 | 20 (20), 2 kept | 4,822 / 51 / 7 | 165 (68) | 0 / 0 | 0 | 5 / 4 | 33 (23) | 6 |
| 2026-10-11 | `c25a7cb8` + sweep 22 (XRAS cards and dialogs) | 49 / 58 / 24 | 1 (2) | 14 / 46 | 20 (20), 2 kept | 5,224 / 51 / 7 | 127 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-16 | `78742660` + sweep 29 (the directory client, #841) | 52 / 64 / 26 | 1 (2) | 21 / 67 | 20 (20), 2 kept | 5,245 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-12 | `726a0e0c` + sweep 23 (account queue / Pending Users), py only | 51 / 63 / 26 | 1 (2) | 16 / 52 | — | — | — | — | — | — | — | 6 |
| 2026-10-13 | `172a5651` + sweep 25 (XRAS sweep windows, cadence, ticket groundwork) | 51 / 63 / 26 | 1 (2) | 16 / 52 | 20 (20), 2 kept | 5,245 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-13 | `1526d856` + sweep 26 (XRAS request identity) | 51 / 63 / 26 | 1 (2) | 16 / 52 | 20 (20), 2 kept | 5,245 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-14 | `50bda35a` + sweep 27 (XRAS soft-deleted records) | 51 / 63 / 26 | 1 (2) | 16 / 52 | 20 (20), 2 kept | 5,245 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-15 | `034fff4a` + sweep 28 (quota reconcile), py only | 52 / 64 / 26 | 1 (2) | 16 / 52 | — | — | — | — | — | — | — | 6 |
| 2026-10-23 | `bfb58fd8` + sweep 30 (XRAS validate-only lookups), py only | 52 / 64 / 26 | 1 (2) | 21 / 67 | — | — | — | — | — | — | — | 6 |
| 2026-10-29 | `5cf3eebe` (#874 as merged), before sweep 31 | 61 / 73 / 26 | 1 (2) | 21 / 68 | 20 (20), 2 kept | 5,250 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-29 | `5cf3eebe` + sweep 31 (the submission window and impersonation) | 53 / 65 / 26 | 1 (2) | 21 / 67 | 20 (20), 2 kept | 5,250 / 51 / 7 | 116 (61) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-31 | `dfef6f6f` + sweep 32 (the My Requests window, #877) | 53 / 65 / 26 | 1 (2) | 21 / 67 | 20 (20), 2 kept | 5,332 / 53 / 7 | 109 (54) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 6 |
| 2026-10-31 | `283fe47c` (#878-#882 as merged), before sweep 33 | 60 / 73 / 26 | 1 (2) | 28 / 89 | 20 (20), 2 kept | 5,425 / 53 / 7 | 109 (54) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 7 |
| 2026-10-31 | `283fe47c` + sweep 33 (the sprint-2 window) | 51 / 63 / 26 | 1 (2) | 26 / 83 | 20 (20), 2 kept | 5,425 / 53 / 7 | 109 (54) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 5 |
| 2026-11-01 | `af62e41d` + sweep 34 (navigation) | 51 / 63 / 26 | 1 (2) | 26 / 83 | 20 (20), 2 kept | 5,498 / 54 / 8 | 109 (54) | 0 / 0 | 0 | 5 / 6 | 17 (13) | 5 |
| 2026-11-01 | `32972b63` + sweep 35 (badges) | 51 / 63 / 26 | 1 (2) | 26 / 83 | 20 (20), 2 kept | 5,485 / 54 / 8 | 107 (53) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 5 |
| 2026-11-04 | `03fdc1af` + sweep 36 (tables without chips) | 51 / 63 / 26 | 1 (2) | 28 / 91 | 20 (20), 2 kept | 5,610 / 54 / 9 | 107 (53) | 0 / 0 | 0 | 5 / 5 | 17 (13) | 5 |
| 2026-11-05 | `8ea42a3f` (#920, #922 as merged), before sweep 37 | 52 / 65 / 26 | 1 (2) | 28 / 91 | 20 (20), 2 kept | 5,698 / 55 / 10 | 107 (53) | 0 / 0 | 0 | 6 / 5 | 17 (13) | 5 |
| 2026-11-05 | `8ea42a3f` + sweep 37 (the XRAS tree) | 44 / 56 / 26 | 1 (2) | 28 / 91 | 20 (20), 2 kept | 5,698 / 55 / 10 | 107 (53) | 0 / 0 | 0 | 6 / 5 | 17 (13) | 5 |
| 2026-11-10 | `148676cb` + sweep 38 (the XRAS loop end to end), py only | 44 / 56 / 26 | 1 (2) | 28 / 91 | — | — | — | — | — | — | — | 5 |
| 2026-11-11 | `e5398e99` + sweep 39 (expanded rows across a reload) | 44 / 56 / 26 | 1 (2) | 28 / 91 | 20 (20), 2 kept | 5,727 / 55 / 10 | 107 (53) | 0 / 0 | 0 | 6 / 5 | 17 (13) | 5 |
| 2026-12-01 | `102e717e` + sweep 40 (window, #939-#998) | 41 / 52 / 26 | 1 (2) | 29 / 97 | 20 (20), 2 kept | 5,724 / 55 / 10 | 107 (53) | 0 / 0 | 0 | 6 / 5 | 17 (13) | 5 |

## 1. 2026-10-03: allocations views, window sweep

**Mode:** window, retroactive. **PRs:** #707 (at-date table, calendar, Burn, Pace on burn data),
#711 (one builder for the batch charge sums). **End commit:** `79f1a147`, the merge of #712.

**Done, in #712**, one commit each:

- [x] Rolling-window charges folded into `batch_charges`, so they gain the probe, the fallback and
  routing by `activity_type`. Parity found that a mid-day window start counted the first day on
  MySQL for some query shapes and never on Postgres. The window now starts at midnight.
- [x] `_usage_anchor()`: one anchor builder for usage rows, burn and the summary.
- [x] The usage cache reports a per-bucket list, like scans and jobs.
- [x] `ALLOCATIONS_TABLE_VIEWS.md` moved to `docs/plans/implemented/`.
- [x] Pace treats ARCHIVE as storage, as the calendar does (Ben's call).

**Tried and dropped:** grouping the burn's subtree anchors by date range. 24 anchors fall into 6
ranges. MySQL went 207 to 215 ms, Postgres 82 to 83 ms, and wall time was flat. The record is
the allocations follow-ups handoff, item 2.

**Open from this window:**

- [x] Three leaf-versus-subtree rules (sweep 12: `Project.sums_as_subtree()`; there were four, and
  they agreed on every row of both snapshots): `src/sam/queries/allocations.py` (valid tree and not a leaf),
  `src/sam/queries/dashboard.py` (`is_leaf()` only), `src/sam/queries/fstree_access.py`
  (coordinates). This is convention drift; pick one rule.
- [ ] `get_allocation_summary_with_usage(projcode='TOTAL')` issued 1,433 statements in a capture.
  Nobody has checked whether a real caller uses that shape.
- [ ] Private imports touching the window: `sam.queries.allocations._aggregate_usage_to_total`
  (allocations blueprint), `sam.queries.disk_usage._EMPTY_CAP`, `webapp.api.v1.health._ping_engine`
  (config inspector), and `webapp.dashboards.allocations.blueprint._window_control_context`
  (XRAS card routes).
- [ ] From the #707 review: calendar month figures live only in hover tooltips; the run-out tick
  shares the >= 2x color token; a new project with a few zero-charge days projects zero on Pace.

## 2. 2026-10-03: area sweep, `js`

**Mode:** area, `src/webapp/static/js/` (20 files, 3,575 lines). **End commit:** `5254c65b`
(`origin/staging`). Run as a screening test of the skill: report short, most items dropped.
Inventory: 5 shared names, 4 shared events, 3 jscpd clones (0.9% of lines). Every
`registerAction` name has a template user. `js-dead`, added by this sweep, reads 1 unreferenced
global before (`initLazyLoading`) and 0 / 0 / 1 after; the 1 is Turnstile's own
`data-action="register"`.

**Done, in this sweep's PR**, one commit each:

- [x] Admin card sort ran twice per click. `admin-cards.js` re-bound the Machines and NSF
  Programs headers that `sortable_table.js` already binds, so the column stayed descending.
  Confirmed in a browser on the old and new code. The copy (a jscpd clone) is deleted.
- [x] Date-range presets formatted local dates with `toISOString()` (UTC). At 20:30 Mountain a
  30d click sent `end_date` one day ahead (measured with a pinned browser clock). It now uses
  the local calendar fields.
- [x] `SamCollapseChevron` retired. Its last caller, the Project Directories rows, uses the
  house `.collapse-icon` rule instead. Dead `initLazyLoading()` and a duplicate `afterSwap`
  binding in `sortable_table.js` are also removed.

**Tried and dropped:** `writeCookie` twins (session cookie vs one-year `Secure` cookie, and
`theme-toggle.js` loads alone on the login/register pages); `has()` twins (3 lines); merging
`number-preview`/`path-preview` (shared wiring, no shared logic); one `htmx:afterSettle`
dispatcher (10 unrelated, cheaply guarded listeners; a dispatcher couples 5 files); folding
`show-user-details` into `show-detail-modal` (5 sites, cosmetic); the error-toast twins in
`htmx-config.js`.

**Open from this sweep:**

- [ ] Hardcoded routes in JS: `dashboard-init.js` (`/admin/expirations`, `.../export`,
  `/admin/project/`) and `modals.js` (`/status/htmx/outage/<id>/edit`). The house idiom is a
  `url_for`-rendered `data-*-url` attribute.
- [ ] The "strip overridden params from `detail.path`" clone in `layout-axis.js` and
  `nav-view-persistence.js` could be one helper.

## 3. 2026-10-03: area sweep, `css`

**Mode:** area, `src/webapp/static/css/` (9 files, 4,817 lines, 70 `!important`). **End commit:**
`0515333f` (`origin/staging`, the merge of #722; planned stacked on it). Planning record:
`docs/plans/implemented/CSS_SWEEP_HANDOFF.md`. Contract: nothing looks different. Proved with
`ui_snapshots.py --styles` on a base server and the branch server: 13 pages (gallery, login,
register, admin resources/organizations/institutions/projects, allocations, status, user
dashboard, job history, `/database`) x 3 layouts x 2 themes, `--compare` reports 0 of 78
captures differ. The same compare between the two servers before any CSS change was also 0.

**Done, in this sweep's PR**, one commit each:

- [x] 21 classes nothing names, deleted (10 `!important`), plus the banners they emptied.
- [x] One `.sortable-header` rule: the `admin.css` and `allocations.css` copies of
  `components.css`'s rule are gone.
- [x] Login and register inherit the page watermark from `dashboard.css`'s `body` rule instead
  of repeating it.
- [x] The filter UI (facet chips, ladder range, filter sidebar, section toggle; 536 lines) moved
  to `css/filters.css`, linked right after `dashboard.css`. `dashboard.css` is 1,916 lines.
- [x] `test_css_dead.py` holds unnamed classes at zero.
- [x] Skill friction, fixed first: css-dead stems count as dynamic only before an interpolation
  (`id="col-{{ i }}"` had made `.col-chevron` look dynamic); `CSS_KEEP` with stale-keep
  reporting; every jscpd pair printed from its JSON report (the console tail lost 8 of 18) with
  the `/* ==== */` banners ignored (10 of 18 were banner noise); `ui_snapshots.py --styles` /
  `--compare`; `scripts/dev_server_alt.sh` for the base server.

**Tried and dropped:** jscpd's remaining 4 clones: the light/dark token block in `variables.css`
(must exist under both the media query and `[data-bs-theme=dark]`), two button variants that
override the same Bootstrap variables with different values, and an admin/status pair that is
mostly a banner. The `!important` left on rules that must beat Bootstrap's own utilities (muted
badges, text colors, tab counters).

**Open from this sweep:**

- [x] PROJECT CARDS / PROJECT TREE (`dashboard.css`, about 240 lines) are user-dashboard
  specific and could move to their own file. Not crowding anything today. Closed by sweep 6:
  mostly shared rules, see its dropped list.

## 4. 2026-10-04: area sweep, `py`

**Mode:** area, `src/` Python, focused on helpers written more than once. **End commit:**
`75f89900` (`origin/staging`, the merge of #723). Planning record:
`docs/plans/implemented/PY_HELPERS_SWEEP_HANDOFF.md`. Ben's constraint: no net new code. `src/` across the
branch is +445 / -920; every finding commit shrinks `src/` on its own.

**Parity:** an untracked capture (`utils/profiling/py_sweep/`) of 230 calls, run before and after
on mysql-test and postgres-test, compares values order-insensitively with a float tolerance, plus
the SQL each call emits. It covers `get_allocation_summary` with every scope as None / "TOTAL" /
scalar / list / "", root-only, transactions and adjustments plus counts, usage, both searches
and an env matrix through `NotifyConfig`, `ReadModelConfig` and the scheduling readers, in and
out of a Flask app. Two reruns of unchanged code agree exactly once selectin batches and anchor
order are normalized; both float with unordered rows. The final diff on both backends holds only
the two intended changes below. Perf tier: 64 passed before and after; `baselines.json` unchanged.

**Done, in this sweep's PR**, one commit each (`src/` lines added / removed):

- [x] Skill friction: jscpd `--format` per area (py: 888 files / 321 clones down to 428 / 135),
  and the `py-dup-names` detector with a fixture test.
- [x] Forms (+43 / -110): `_date_range` on `HtmxFormSchema` replaces 13 date post_loads. New
  stdlib-only `sam/dates.py`. `normalize_end_date` stops importing `webapp` and raises a field
  error. **Behavior change:** a malformed end date was a 500 on 11 forms; it is now an inline
  "Invalid end date format.".
- [x] Dates (+51 / -100): `parse_ymd_or` / `start_of_today` at the `active_at` and query-string
  sites. Each site keeps its own fallback.
- [x] Queries (+21 / -86): `apply_scope_filters` replaces the 15 None/TOTAL/list/scalar copies.
  Parity: identical values and SQL.
- [x] Config (+44 / -138): the notify and read-model readers fold into
  `sam.integration._config` (`config_int(minimum=None)` keeps 0 and negatives), and
  `xras_sweep._positive_int` folds into `positive_int_env`. **Behavior change (tests only):** an
  explicit `env={}` no longer falls through to `os.environ` in the five notice/digest readers.
- [x] Status models (+42 / -145): the `staged_name` descriptor replaces 13 getter/setter pairs.
- [x] Caching (+6 / -38): `chart_cached_redis` is deleted; one `chart_cached` serves both backends.
- [x] Search (+18 / -30): `Organization.search_by_pattern` replaces 3 copies, and `limit=` on
  `search_projects_by_code_or_title` replaces 3 `[:10]` slices. The rows and their order match;
  the pickers emit `LIMIT 10` and fewer selectin loads.
- [x] Text (+61 / -83): `sam/text.py strip_or_none` replaces 3 helpers (59 references).
- [x] Names (+108 / -136 including tests): 7 private helpers made public. `to_display_tz` moves to
  `charts/series.py`, which drops the stacked → dualpanel family edge from the boundary gate.
  `_require` becomes one `require_text`, and the `drop_already_notified` docstrings are de-duplicated.
- [x] Wire dates (+55 / -86): `parse_wire_date` replaces `preflight._parse_date` and three inline
  `fromisoformat` try blocks. `modals.py` and `remediation.py` imported the private `_as_date`.

**Tried and dropped:**
- `account_requests` `_normalize` hooks: DateTime fields with no end-of-day rule, and other work
  in the same hook.
- `awards/audit._as_date`: a passthrough, not a parser.
- `_iso` ×3 (one-liner; two copies on the legacy byte-exact path).
- The NSF / USAspending `_parse_date` (vendor formats).
- `_read_model_rows` ×3 (the fstree copy picks the legacy path).
- `get_cache_adapter` ×3 (different default buckets).
- `refresh_cache` ×7 (legacy blueprints).
- Name collisions: `institutions_fragment`, `page_context`, `parse_filters`, `filters`,
  `resolve`, `contracts`, `xras`.
- The ORM `is_active` hybrid repeats (per-model semantics).
- The `get_session` twins (low value).
- `charges._apply_filter` (LIKE semantics, a different shape from the scope filter).

**Open from this sweep:**

- [ ] `caching/buckets.py` reads app config only and raises on a bad int; folding it into
  `integration._config` gains env fallback and error tolerance, a behavior change.
- [ ] `on` vocabulary drift: `READ_MODEL_ENABLED=on`, `MAIL_USE_TLS=on` and `NOTIFY_ENABLED=on`
  read true in the runtime readers but false in `webapp/config.py`'s import-time tuple. Ben's
  call: recorded, not fixed.
- [ ] `webapp/api/v1/status.py` (about L86, 426, 433, 613) builds timezone-aware datetimes with
  `fromisoformat(s.replace('Z', '+00:00'))` against naive-UTC `system_status`; check whether the
  model layer strips the zone.
- [ ] `search_projects_by_code_or_title` has no `ORDER BY`, so which 10 rows the pickers show is
  plan order on both backends. It also filters on `Project.active == active` (§5 drift).
- [x] (sweep 12: a session proxy + `test_layer_imports.py`) `sam` still imports `webapp.extensions` in `sam/schemas/__init__.py` and `sam/base.py`
  (this sweep removed the `normalize_end_date` edge). The rule is not gated.
- [ ] jscpd clones not read (sweep 12 read the first: ~60-line loops differing in four places,
  a merge decision recorded at `adjustment.py:59`; leave): `sam/xras/handlers/adjustment.py` / `supplement.py`,
  `sam/summaries/archive_summaries.py` / `disk_summaries.py`, the `cli/*/display.py` pairs.
- [x] dup-functions left: `active_account_users` on User and Project (sweep 19 deleted the dead `User` copy). (The duplicate `decorate`
  in `charts/stacked.py` went in sweep 11.)
- [ ] `CacheBase` has no `bytes_used`, which `chart_cached` reads; both backends define it.

## 5. 2026-10-04: area sweep, `templates` + `css` (aesthetic)

**Mode:** area. Read `src/webapp/templates/` and `static/css/` for UX patterns the recent PRs
introduced that older templates never adopted (#696/#697/#704–#707/#721).

**End commit:** `21e6bae5` (`origin/staging`: the #724 promotion, which carries #725).

**Contract:** unlike sweeps 1–4, this one is not "nothing looks different". The changes are
visual on purpose, and each commit declares its change. `src/` across the branch is +578 / -916.

**Proof:**
- `scripts/ui_snapshots.py`, before and after, reviewed by eye. Before is a base worktree served
  by `dev_server_alt.sh` on :5053; after is the branch on :5052. 13 pages × 3 layouts × 2 themes.
- Contrast is measured in the page (WCAG ratio, both themes); spacing with
  `getBoundingClientRect`.
- Full MySQL suite green, except the known `reconcile_quotas` flake, which passes on rerun.
- The webapp, status and gate tests are also green on postgres-test.

**Brand stance (Ben):** honor the NSF NCAR brand guide without being bound by it.
- Keep: Poppins; NCAR Blue `#0057C2`, Dark Blue `#00357A`, Space `#011837`, Aqua; orange and
  yellow as small accents.
- Unity is built for sparse marketing pages, with solid-fill alerts, solid-blue table heads and
  18px cell padding. SAM's density is much higher.

**Declared deviations from the brand guide and Unity:**
- Alerts are tinted surfaces with a left rule, not Unity's solid fills. This follows the guide's
  own "no accent as a large block" rule.
- The guide has no red or green. Danger is `#c0272d` / `#ff8a7a` and success is `#2b8a4b` /
  `#4cc77f` (`--status-*` tokens).
- Compute utilization bars use one brand fill. Threshold colors stay only where full is bad:
  filesystems and login-node load.
- The Google Calendar embed is CSS-inverted in dark mode, so its event colors are approximate.

**Done, in this sweep's PR**, one commit each (`src/` lines added / removed):

- [x] Skill friction: the `bs4-classes` detector with a fixture test, the status pages in
  `ui_snapshots.py` `DEFAULT_PAGES`, and an "aesthetic sweep" note in the skill.
- [x] Alerts (+32 / -68): tinted surface plus left rule app-wide, with `--status-*` and
  `--alert-tint` tokens. Body text is 9.3–12.2:1 and muted text at least 5.5:1, in both themes.
- [x] Page titles (+80 / -103): one `fragments/page_header.html` macro across 9 pages; the h1
  goes from 48px to 28px. On the status page, title to first content goes from 228px to 161px.
- [x] Reservations (+97 / -94, plus +4 / -2 for phones): one `reservation_table` on Derecho,
  Casper and Events. Rows are 62px, where each slab was 120–150px. A
  `ResourceReservation.is_active` hybrid drives "in progress".
- [x] Calendar (+15): a dark-mode filter on the cross-origin embed.
- [x] Status tables (+97 / -146):
  - the house table vocabulary;
  - counts colored only when they mean something;
  - `<code>` in heading ink instead of Bootstrap pink;
  - outage actions as `btn-row` buttons.
- [x] Utilization (+44 / -93): the brand fill; four tiles become one macro; the node-type cells
  use `alloc_meter`.
- [x] JupyterHub (+77 / -273):
  - the shared `metric_card` / `util_card` macros;
  - no jumbo icons, and the orphan heading is gone;
  - inline styles go from 12 to 0;
  - a shared `.status-dot`.
- [x] Bootstrap 4 classes (+14 / -14): 20 uses down to 0, held there by `test_template_detectors.py`.
- [x] Audit-log tables (+102 / -109): seven ledgers on `col-shrink` / `col-num` /
  `cell-truncate`; inline styles go from 50 to 1.
- [x] Leftovers (+44 / -42): light and dark badges muted, redundant badge ink dropped, and
  `opacity-50` becomes `row-inactive`.

**Tried and dropped:**
- Wrapping the reservation window on phones. It pushed the System column wider too, so the
  window moves under the name instead.
- Autosquashing that phone fix into the reservations commit. It conflicts with the JupyterHub
  commit's `.status-dot` change, so it stays a separate commit.

**Open from this sweep:**

- [x] The project trees, `shared/project_tree.html` and `admin/.../project_allocation_tree_htmx.html` (sweep 6).
  - Today: 23 inline styles each, a nested table and px colgroups.
  - Target: `tree-cell` + `col-num` + `btn-row` + `alloc_meter`.
  - Ben wants this as a second round, planned with fresh context. Sweep 3's move of the
    project-card CSS rides along.
- [ ] Resource Details (user `resource_details*` and the day/user subtrees): nested tables, 13 raw
  collapse toggles, and `td.text-end` instead of `col-num`.
- [x] `xras_request_detail.html`: 9 small outline buttons remain beside its 6 `btn-row`s. The XRAS
  cards are only half adopted (nested tables, `width:99%`). Done in entry 22; after #920's footer
  two outline buttons remain, both footer verbs ("Add dates", "Open in XRAS"), re-read in sweep 37.
- [x] The saturated `modal_scaffold` headers (entry 9: quiet accent headers) and the `text-bg-*` toasts (the alert recipe, sweep follow-ups). This is an app-wide
  design call.
  - Create: `bg-success`.
  - Edit: `bg-warning`, which renders navy.
  - Confirm: `bg-danger`.
- [ ] Brand-drift tokens. `charts/theme.py` mirrors these, so a fix moves the chart fingerprints.
  - `--ncar-light-blue` is really UCAR Aqua.
  - `--info-color` is `#0056C2`, a step off NCAR Blue.
  - `--success-color` and `--warning-color` are Tailwind colors.
- [ ] The solid-blue `page_tabs` strip and `nav-pills`. Ben kept them this round.
- [ ] A one-off failure in `tests/unit/gates tests/unit/webapp` that did not reproduce in two
  reruns.

## 6. 2026-10-04: area sweep, `templates` round 2 (the project trees)

**Mode:** area. This is sweep 5's first open item, planned and run with sweep 5's context still
loaded.

**Stacked on:** sweep 5's branch (`sweep-templates-ux-2026-10`, end commit `21e6bae5`). Retarget
to `staging` once that merges.

**Contract:** aesthetic, like sweep 5; each commit declares its visual change.
`src/` is +244 / -637.

**Shared rows (Ben's call):** two variants were shown side by side, then a hybrid was picked.
- *Muted pool numbers:* the pool's Allocated and Remaining in gray.
- *Label only:* "from NCGD0006" in place of the numbers. Ben's objection: with the label alone,
  a row has no quantitative reference once the owner's row has scrolled off the page.
- *Hybrid (shipped):* Allocated says "from <owner>", Used is the project's own `self_used`, and
  Remaining keeps the pool's remaining, muted.

**Done, in this round's PR**, one commit each (`src/` lines added / removed):

- [x] Project trees (+145 / -526): one `project_tree_rows` recursion for both trees, built on
  `tree-cell` + new `.tree-guides` (guide lines at any depth), `alloc_meter`, `btn-row`,
  `tree_label_cell` and `collapse_toggle`.
  - Fixes the user hierarchy's all-bold, all-yellow bug: children were nested inside the
    current node's `<li>`.
  - The user hierarchy goes from 862px to 738px for 18 nodes.
  - Deleted: the dead allocation branch of `render_project_tree`, the second recursion, and the
    `.alloc-caret` / `.alloc-resource-header` / `.tree-node-inactive` CSS.
  - `.btn-entity` loses Unity's 3px border, which added 6px to every row with an entity link.
- [x] Row actions (+38 / -41): 22 icon-only outline buttons in table cells become `btn-row`.
  A new `row-buttons` detector with a fixture test is held at zero by
  `test_template_detectors.py`, which absorbs `test_bs4_classes.py`. Prompted by Ben: "many
  places where an edit or delete button appears on subsequent rows with a fat border".
- [x] Manage Project header (+19 / -32): one breadcrumb trail, where it had two; the shared
  `page_header`; the toolbar back at `btn-sm`.
- [x] Linked elements (+36 / -38): house table vocabulary, `hidden` instead of an inline
  `display:none`; inline styles go from 17 to 3.
- [x] Phones (+10 / -4): the tree is wrapped in `table-responsive`. A `visually-hidden` label in
  a `<th>` (`position: absolute`) was escaping the scroll wrapper and stretching the page to
  587px. Tree cells keep a projcode-wide minimum.

**Tried and dropped:**
- Moving the "PROJECT CARDS / PROJECT TREE" CSS (sweep 3's open item) into its own file. Most
  of that section is shared rules: `.stat-item` / `.stat-label` (user and configuration cards),
  `.accordion-chevron`, `.sam-fluid-1800`, and `.tree-list`, which Resource Details still uses.
  A file named for project cards would mislabel half of it. Closing the item.

**Open from this round:**

- [ ] Resource Details scope pickers (`resource_details*.html`) still use nested `.tree-list`
  `<li>`s, so they have the same inherited bold and tint under a current node. Moving them to
  `project_tree_rows` would delete `.tree-list`.
- [ ] 14 `class="btn  btn-…"` double-space leftovers in 10 templates: an old bulk `btn-sm`
  removal whose reason isn't recorded. Several are pane-toolbar buttons that the house rule
  says should be `btn-sm`.
- [ ] `.tree-d1` / `.tree-d2` could become `.tree-guides`, which draws the same lines at any
  depth. Prove it with `ui_snapshots.py --styles --compare`.
- [ ] One test failure in `tests/unit/gates tests/unit/webapp` that did not reproduce on rerun,
  seen twice across rounds 1 and 2.

## 7. 2026-10-04: area sweep, `templates` round 3 (project and user cards and modals)

**Mode:** area, run with sweeps 5–6 still in context. **Stacked on:** sweep 6's branch
(`sweep-trees-2026-10`). **Contract:** aesthetic, with each commit declaring its change.
`src/` is +186 / -266. Full MySQL suite: 10,595 passed, 0 failed.

**Ben's picks:**
- The project card and modal show resources in the tree-table columns.
- The user card groups SAM permissions by verb.

**Done, in this round's PR**, one commit each (`src/` lines added / removed):

- [x] Resources (+73 / -158): `render_project_resources`, which serves the user card, the admin
  card and the project modal, uses the Manage Project columns and the shared `allocation_cells`.
  - A shared allocation reads the same everywhere.
  - Rows are about 45px; they were 70–87px across three lines.
  - "361d remaining" appears once per date group, not on every row.
  - `allocation_cells` gains units and shows the elapsed tick only for HPC/DAV.
- [x] Card shell and info (+57 / -57):
  - the expanded header is the accent surface, not a solid blue slab;
  - Manage Project goes into the info heading via a `caller()` slot;
  - org ancestry is inline and directories sit on one line;
  - multi-line labels go in the label column via opt-in `.stat-item-inline`;
  - the modal sorts resources by name like the card.
  - SCSG0001's card goes from 1,587px to 954px; the modal from 1,564px to 905px.
- [x] User card (+56 / -51):
  - the `project-stats-box` panels, with labels beside values in a `fit-content(10rem)`
    label column;
  - `btn-row` edits for GID and shell;
  - permissions as a by-verb table, which fixes the chip row clipped by `.scrollable-list`.
  - `/user/info` goes from 2,001px to 1,726px; the admin user modal from 1,931px to 1,761px.

- [x] Bar widths (Ben: "uniform treatment on desktop that is wider"): every `share_bar` and
  `alloc_meter` column takes `--bar-share-w` / `--bar-meter-w`. Below 1200px those are 3.5rem
  and 5rem; at ≥ 1200px both are 8rem. That covers the Allocations tree, the admin
  facility/resource cards, Manage Project, the project card, and the status node-type and
  JupyterHub tables. It replaces the per-table 7.5rem rule.

**Tried and dropped:** nothing.

**Open from this round:**

- [x] The Allocations project list (`allocations/partials/project_table.html`, loaded under a
  type row) still draws `render_usage_bar` in one `colspan="6"` usage-and-dates cell behind six
  sortable headers (`min-width:280px`). It should become `alloc_meter` plus real columns, which
  means reworking its data-sort attributes. Done in entry 8. Resource Details
  (`resource_details.html`, `resource_details_disk.html`) is the last user of `render_usage_bar`.

- [ ] On a phone, the project card's resource table scrolls sideways inside its frame. The
  meter column could hide below md and show only the percentage.
- [ ] The user card's group branch switch is still the solid-blue toggle bar, like the page
  tabs and pills that sweep 5 kept.
- [ ] `contract_card.html` uses `stat-item-block` with stacked labels and could opt into
  `.stat-item-inline`, as the transaction / adjustment / XRAS detail modals do (entry 9).

## 8. 2026-10-04: area sweep, `templates` round 4 (the Allocations project list)

**Mode:** area, from `docs/plans/implemented/ALLOCATIONS_PROJECT_LIST_HANDOFF.md` (entry 7's open item).
**Stacked on:** sweep 7's branch (`sweep-cards-2026-10`, end commit `a75b9db7`). **Contract:**
aesthetic, with each commit declaring its change. `src/` is +123 / -192.

**Done, in this round's PR**, one commit each:

- [x] Adapter and lift (handoff step 3, landed first because the columns read it):
  - `sam.queries.dashboard.allocation_timeline` replaces three copies of the elapsed / bar-state
    rule: two in `dashboard.py` and 25 lines of Jinja in `project_table.html`.
  - `projects_fragment` normalizes rows into the `allocation_cells` shape (`_as_resource_row`)
    and no longer writes titles into the cached usage rows.
  - `ui_snapshots --styles --compare` against the base: 0 of 6 captures differ.
- [x] Columns (step 2):
  - Project | Title | % used | Allocated | Used | Remaining | Annual rate | Start | End |
    Days left, each cell carrying its own `data-sort-value`; the `data-sort-attr` indirection
    is gone.
  - `allocation_cells` gains opt-in `sort=` and `units=`, so a pool member reads "from <root>"
    as everywhere else.
  - Rows are 44px at 1440px (from ~76px) and 38px at 390px (from 69–212px). The page never
    scrolls sideways.
  - `.elapsed-tick` deleted: this list was its only user.
- [x] States (step 4): expired / open-ended / no dates as a `state_tag` in Days left; expired
  rows are `row-inactive`; no usage renders `allocation_cells(None)`.
- [x] Title N+1 (step 5): `sam.queries.projects.project_titles`, one `IN` query.
  - Route queries go from 18 + 2 per row (495 at 239 rows, 837 at 410) to a flat 18.
  - Pinned by `test_allocations_project_table_route`, baseline 27.
- [x] Header wrapping (Ben: "Annual rate" and "Days left" set their columns' widths; then
  "sweep this for consistency"):
  - A multi-word `.col-num` / `.col-shrink` header wraps at its spaces, app-wide, so a column
    sizes to its figures. Where the content is wider (share bars, meters) nothing changes.
  - Measured column width before -> after, at 1440px:
    - the tree's Annual rate: 115 -> 76;
    - Default amount: 146 -> 80; Wallclock limit: 146 -> 105;
    - Processed by: 145 -> 100; Adjusted by: 136 -> 95;
    - Used / Capacity (TiB): 93 -> 63 / 130 -> 90.
  - Wrapping exposed sort icons orphaned on a second line (Font Awesome's `inline-block` is a
    break point) and a bare `#` leading a line. `sort_link` / `sort_header` and the `::after`
    arrows now join the icon with `&nbsp;`, and "Request #" / "Contract #" bind the `#`.
  - Orphan check across 34 pages at two widths: 0 new.

**Deviations from the handoff:**
- Annual rate follows Remaining, so `allocation_cells` stays one call.
- DISK/ARCHIVE drop "Data Volume", which repeated Allocated.
- The unit sits in the Allocated header's title, not on 50 rows.
- The usage bar loses its red / orange / green thresholds for the house meter: blue, red only
  past 100%.
- Step 6 had no commit of its own. Its one deletion had to ride with the columns commit to keep
  `test_css_dead` green.

**Tried and dropped:** the unit on every Allocated row. On a 50-row list it was noise and
widened the column.

**Open from this round:**

- [ ] Resource Details (`user/resource_details.html`, `resource_details_disk.html`), the
  allocations usage modal and the status filesystem table are the last `render_usage_bar` /
  raw `.progress` holdouts. The usage modal was an orphan and is deleted (entry 9).
- [ ] The project list is still a nested table in a spanning cell, not rows of the tree table
  (wire-dashboard §7). Its column set differs from the tree's, so folding it in would mean the
  tree growing columns.
- [ ] On a phone, the list's own `table-responsive` never scrolls. It sits in an auto-layout
  cell, so the tree's wrapper scrolls the whole tree (1055px).
- [ ] Headers outside the column roles (no `.col-num` / `.col-shrink`) keep Bootstrap's
  wrapping and no `&nbsp;` icon join. jobs, disk scans and the members table carry their own
  sort markup; the orphan check found nothing there today.

## 9. 2026-10-04: area sweep, `templates` round 5 (the modals)

**Mode:** area, from `docs/plans/implemented/MODAL_SWEEP_HANDOFF.md`. **Stacked on:** sweep 8's branch
(`alloc-project-list-2026-10`, #729; end commit `ede454cf`). **PR:** #730, merged with the
stack as #726.
**Contract:** aesthetic; each commit declares its change with dialog heights from
`ui_snapshots.py --recipes scripts/ui_snapshots_modals.json` (42 modals, 1440px and 390px, both
themes). Ben's calls: quiet accent headers everywhere; one PR; the three bugs first.

**Done, in this round's PR**, one commit each:

- [x] Bugs, each with a regression test:
  - Create Resource's two pickers reach the row. The schema dropped them; the ORM always
    accepted them.
  - Detach / re-link / propagate errors render inline. They were 400s that htmx never swaps.
  - The orphan panel-session edit is deleted.
- [x] `ui_snapshots.py --modal` / `--step` / `--recipes`: shoots the open dialog and prints
  `height` / `natural`, the latter being what a fullscreen phone dialog needs unclipped.
  It retries a suspended navigation and grows the window for a tall dialog.
- [x] Shared chrome:
  - one `--surface-accent` header (10.41:1 light, 8.81:1 dark);
  - danger ink for a destructive confirm only;
  - square corners;
  - footer buttons sized to the dialog;
  - the ten lazy hand-rolled shells on `modal_scaffold`.
- [x] Shared pieces:
  - `form_fields` `tip=` / `tip_rich=`;
  - `select_field` option data, `groups=`, `attrs=`, `help_html=`;
  - `date_field` `attrs=`;
  - `htmx_form` `submit_id=`;
  - `modals.modal_title` (the identity in the header);
  - `.modal-facts` (facts as one quiet panel);
  - ten glossary terms;
  - `email_preview.delivery_banner`.
- [x] Per-modal passes: edit allocation; exchange and allocate down; renew / extend / align;
  add allocation and notify; the tree and linked elements; the admin CRUD family;
  invitations; add member; create adjustment; the detail modals; queue cleanup and bulk
  deactivate; the XRAS merge and action forms.
- [x] Submit buttons say the bare verb when the header names the thing (Ben, mid-sweep).
- [x] The orphan usage modal is deleted (Ben). It replaced step 19.
- [x] `modal-alerts` detector plus an equality ratchet (`test_template_detectors.py`, 33: 20 in
  the form and shell templates, 13 in the XRAS fragments that swap into the details modal).

**Dialog natural height**, before -> after (light; 35 modals with both captures). Total:
23,143 -> 20,698 at 1440px (-11%) and 29,968 -> 24,455 at 390px (-18%).

| modal | 1440px | 390px |
|---|---|---|
| edit allocation, shared | 764 -> 637 | 1078 -> 798 |
| edit allocation, carve-out child | 788 -> 597 | 1054 -> 731 |
| edit allocation, pool root | 790 -> 627 | 1056 -> 812 |
| edit allocation, carve-out root | 690 -> 589 | 908 -> 723 |
| user edit allocation | 585 -> 499 | 733 -> 612 |
| exchange | 551 -> 427 | 593 -> 454 |
| allocate down | 675 -> 583 | 757 -> 658 |
| add allocations | 1145 -> 1015 | 1514 -> 1075 |
| renew | 900 -> 843 | 1258 -> 1001 |
| extend | 897 -> 877 | 1204 -> 926 |
| align | 596 -> 511 | 806 -> 655 |
| notify | 1963 -> 1996 | 2360 -> 2332 |
| invite | 800 -> 729 | 1126 -> 929 |
| new event | 1178 -> 1003 | 1584 -> 1185 |
| add member | 493 -> 500 | 713 -> 631 |
| create adjustment | 683 -> 651 | 793 -> 705 |
| transaction / adjustment details | 679 -> 639 / 539 -> 499 | unchanged |
| fair-share override | 428 -> 279 | 581 -> 303 |
| resource edit | 524 -> 405 | 718 -> 494 |
| machine / queue edit | 545 -> 451 / 607 -> 513 | 739 -> 513 / 763 -> 537 |
| facility / panel / allocation type edit | 475 -> 381 / 389 -> 295 / 475 -> 381 | 607 -> 381 / 521 -> 295 / 607 -> 381 |
| resource create | 655 -> 733 | 827 -> 811 |

**Deviations from the handoff:**
- The danger header is danger ink plus a rule, not a fill: white on vermilion measured 3.84:1.
- Notify keeps its own delivery banner, now the shared macro: with a Skip first row, the pane
  shows a note and no banner.
- Bulk deactivate stays hand-rolled: its Back button re-fetches step 1, which `htmx_form`'s
  Cancel cannot express.
- Step 6 had one more shell (`allocations/adjustments.html`).
- Step 15 measured and did not fold: only 11-15 lines per create/edit pair are shared, so a
  `mode=` template is no shorter.
- Step 19 became a deletion.
- Institution and organization keep their read-only pair (an id plus a type or parent, not a
  name).
- Resource create grows: its fields stack at the default width.
- The add-member commit message gives 484 / 653; the true heights are 508 / 701.

**Tried and dropped:**
- Bare `tip=` icons after an inline-block label: a wrapped label orphaned the icon. Fixed with
  `.form-label-tip` and `&nbsp;`.
- A term inside "emailed a link": tests pin the phrase. A help icon follows it instead.

**Open from this round:**

- [ ] Resource edit cannot set the primary sysadmin or responsible organization
  (`EditResourceForm`, `Resource.update`).
- [x] `htmx_panels_for_facility` admits `CREATE_FACILITIES` as well as `CREATE_PROJECTS`, so
  New Allocation Type's Panel cascade fills for its own creators (sweep follow-ups).
- [ ] The hand-rolled detail shells (project, user, contract, audit, chart expand, outage)
  could share a static-body scaffold.
- [ ] The XRAS forms' own footers keep the page-size buttons (they are not `.modal-footer`). Done
  in entry 22.
- [ ] Extend's resource table scrolls sideways at 390px now that its dates no longer wrap.
- [x] The toasts take the alert recipe instead of `text-bg-*` fills (sweep follow-ups).
- [x] `test_ticket_card::test_a_request_without_tickets_renders_no_ticket_row` reads only its
  own row, so another worker's ticketed request cannot reach it (sweep follow-ups).
- [ ] `test_db_browser_killswitch` fails under xdist on some postgres-test runs.

## 10. 2026-10-04: area sweep, `templates` + `py` (filters and facets)

**Mode:** area, from `docs/plans/implemented/FILTERS_SWEEP_HANDOFF.md`. **Base:** `36e69595` (staging).
**Branch:** `filters-sweep`. **PR:** #733 (draft).
**Contract:** mixed, declared per commit. Items 7 and 8 must look identical; items 3b, 6 and 11
are deliberate visual changes; items 1 and 9 change behavior to fix a bug.

**Done**, one commit each:

- [x] 1. `webapp/utils/facets.py`: `Facet` / `FacetSet`, one in-memory facet engine for account
  requests and the three XRAS worklist cards.
  - Fixes Pending Users: an Identity selection reached none of the other four strips, and a
    Request selection reached no strip.
  - A selected value always renders, so Readiness and Blocker chips can be deselected at zero.
- [x] 2. `read_multi` replaces nine `getlist` comprehensions.
- [x] 3. `facet_fields` / `facet_form` / `facet_grid_row`: about 20 hand-written hidden selects
  go. Gate: `tests/unit/gates/test_facet_form_contract.py` (every chip resolves to a control;
  every `FacetSet` dimension has one).
- [x] 3b. Chips are multi-select toggles (`aria-pressed`). A single-value target (jobs explorer,
  mnemonic Show, Last seen Source) still replaces.
- [x] 4. One `sort_rows` in `utils/htmx.py`; mnemonic codes reads its sort through `read_sort`.
- [x] 6. In-card atoms: `facet_clear_all`, `filter_search` (seven boxes, five triggers, now one),
  `active_switch` (seven cards).
- [x] 7. One pill markup (`btn-outline-secondary` + `active`); the second CSS rule goes. Gate:
  `test_pill_markup.py`.
- [x] 8. The Allocations and Expirations panels on `filter_panel_shell`, which gains a bare mode
  for a form its page's script submits.
- [x] 9. `webapp/utils/windows.py`: `read_days`, `read_log_window`, `read_chart_window`.
  The audit default window loses its sub-second upper bound.
- [x] 10. Eleven flag, sort and page reads move onto the shared helpers; first direct tests of
  `read_flag`, `read_page`, `read_sort`, `build_facet_strip`, `parse_window`.
- [x] 11. (Added by Ben at kickoff: ordering and packing of the older panels.)
  `multiselect_filter` is a one-line dropdown checklist; the XRAS action log panel drops the two
  lists its chips already cover; `filter_apply()` is the one primary action; the house field
  order is written into `filter_panel.html`.

- [x] Growth rule, from the friction this sweep met:
  - `helper-bypass` detector (`sweep_inventory.py`, fixture test) and a "Bypassed helper"
    heuristic in the sweep skill: request reads that hand-roll a shared reader. 39 sites at
    the base, 6 now.
  - `ui_snapshots.py --compare` counts a custom property that differs alone without failing
    (`--strict` fails it) and takes `--px-tolerance`; `--element SEL` + `--compare-pixels`
    prove a restructure, where every element path moves. Replayed on item 7's captures:
    36 of 42 "differ" -> 6, all one live clock label.
  - `wire-dashboard-feature`: the filter tiers and macros, and the `compose --watch` trap (a
    module saved one edit before its import exits samuel-dev). Its length budget goes
    250 -> 275.

**Panel height**, before -> after (px), desktop / tablet / phone:

| panel | 1440 | 1024 | 390 |
|---|---|---|---|
| Transactions / Adjustments | 279 -> 203 | 469 -> 289 | 996 -> 788 |
| Allocations | 279 -> 175 | 349 -> 245 | 743 -> 535 |
| Expirations | 279 -> 175 | 349 -> 245 | 749 -> 573 |
| XRAS action log | 305 -> 203 | 521 -> 203 | 962 -> 530 |

**Deviations from the handoff:**
- Item 5 stopped at the strips (`build_facet_strip` in the action-log route). The `LogSpec`
  retrofit is larger than "add a `LogSpec`": `facet_counts` groups on the raw column, so the
  `Adjust` / `Adjustment` aliases would split; `_apply_action_filters` returns a query, not
  terms; and `summarize_xras_actions` also feeds the CLI. `src/querykit/README.md` lists it as
  deferred growth.
- Last seen's Source stays one value. Choosing a source re-derives every row from that
  source's sightings (`review()`), so it is a lens, not a filter. The buckets are multi-select.
- Mnemonic Show stays one value: its values overlap and `all` is a sentinel.
- Item 7's `--compare` is not literally zero: it reports the selected pill's own `--bs-btn-*`
  custom properties and sub-pixel noise on live status charts. No rendered property differs.
- Item 8's Expirations panel is not identical: its title gains the shell's collapse chevron.
- Item 9's audit bug is latent. Both pages always send their form's explicit dates.
- The handoff paths `xras/...`, `jobs/routes.py` and `disk_scans/routes.py` were wrong
  (`allocations/xras/...`, `src/webapp/jobs`, `src/webapp/disk_scans`).

**Tried and dropped:**
- A solid-blue icon cell on the search box (the default `.input-group-text`): too loud beside
  quiet chips. It takes the input's own surface; contrast 4.0:1 light, 7.3:1 dark.
- Text-tertiary for that icon: 2.86:1.
- Folding the Expirations hints into longer labels: "(abandoned users)" wrapped Export CSV to a
  second row at 1440px. "(abandoned)" fits.

**Open from this round:**

- [ ] XRAS action log as querykit's third caller (see Deviations).
- [ ] `observed_task_names` (`system_status/queries/task_runs.py`) has no caller outside its
  tests since the tasks page stopped pre-filling its hidden select.
- [ ] `get_observed_action_types` likewise, since the action-log panel dropped its list.
- [ ] `/admin/organizations?tab=institutions` leaves the pane on "Loading institutions…": its
  trigger is `shown.bs.tab ... once`, which never fires for a tab rendered active.
- [x] The Notifications and Scheduled tasks Filter cards are gone: the search and the window
  are rows of the log's chip grid (`search_box.filter_window`), and the summary is a one-row
  `.stat-strip`. The log starts about 200px higher.
- [ ] `tests/unit/queries/test_contract_audit.py` deadlocks on an `nsf_program` insert between
  xdist workers (passes with `-n 0`).
- [ ] A `ViewState`-like registry for the jobs explorer's five overlapping key lists (model:
  `db_browser/params.py`); one macro for the notifications and tasks filter cards; a shared
  uppercase-label CSS block. Ledger-only by Ben's call in the handoff.
- [ ] The disk-scan directory sort is still hand-whitelisted (`read_sort` is not a drop-in).
- [ ] The six `helper-bypass` leads left: `include_adjustments` (`api/v1/allocations.py`,
  `api/v1/projects.py`), `strict` (`api/v1/health.py`), `sent` (`register/blueprint.py`), and
  two `int(v) for v in form.getlist('resource_ids')` in `admin/projects_routes.py`, which is
  a form POST and wants a schema, not `read_multi`.
- [x] Option order in the Facilities and Resources checklists stays alphabetical, matching
  the resource tabs (Ben, 2026-10-05).

## 11. 2026-10-05: area sweep, `py` + `templates` (charts)

**Mode:** area, from `docs/plans/implemented/CHARTS_SWEEP_HANDOFF.md` (22 items, all picked by Ben).
**Base:** `97b8d876` (staging). **Branch:** `charts-sweep`. **PR:** #735 (draft).
**Contract:** mixed, declared per commit. Fingerprints are the proof for the package, and
`scripts/chart_sheet.py --compare` (new) is the stronger one for a refactor: all 227 sample
renderings byte for byte, which sees the geometry, strokes, opacity and `<title>` text the
fingerprint cannot.

**Done**, one commit each unless noted:

- [x] 0. Tooling: `scripts/chart_sheet.py` (a byte-stable contact sheet of every chart in six
  states), `ui_snapshots.py --pages charts` (19 chart hosts, each with its own steps), the
  allocations profiler off the retired pie generators.
- [x] 1. Pace honors the facility filter. The fix as written would have given the page-wide
  chart the facility card's DOM id; the card marks itself (`card=1`) instead.
- [x] 2. `#chartExpandModal` is in `dashboards/base.html`. The machine job explorer drew the
  opener with no modal on the page.
- [x] 3. The public queue-history page no longer loads the login-only user/project chart (its
  401 carried `HX-Redirect`, sending an anonymous visitor to the login screen).
- [x] 4. Tick labels in one unit and one precision per axis (`fmt.axis_labels`). The old
  formatter also rounded fractions: ticks at 2.5, 7.5 and 12.5 read `2`, `8`, `12`.
- [x] 5. Four wrong texts: the disk card's "top 10", partition history calling itself a node
  type, an all-zero distribution drawing empty axes, the used-window caption written twice.
- [x] 6. Dead code: the pie legend fallback, every private alias on the charts facade (20),
  `generate_jobs_user_pie_chart`, two unused parameters, dead template branches, the
  `loading_spinner` macro and its CSS.
- [x] 7. Stale prose, done last: counts, the lifecycle docstring, "no chart SVG in a cached
  route", CLAUDE.md, `CHART_ARCHITECTURE.md` (it said PROPOSED), three Status lines.
- [x] 8. The duplicate `decorate` in `stacked.py` (entry 4's open item).
- [x] 9. Family homes: `_CumulativePie.build`, `PieChart.tooltip_text` and `ring`, the usage
  trends' shared base, the dual-panel `cache_key`. The three-ring rim names its entity
  (`rim_link`, `rim_noun`).
- [x] 10. Two legend kinds and one `legend_cells(label, value)` signature.
- [x] 11. Sizes and inks from `Layout` and `Theme`: `label_kw` on the histograms and dual
  panels, `Layout.line_scale`, `Theme.muted_alpha`, Pace's remainder at `area_alpha`.
- [x] 12. `series.fold_top` and `series.other_label`; `Series.is_other`; the three producers
  of the stacked remainder emit their folded `count`.
- [x] 13. The axis-forwarding gate checks every call in all six calling modules.
- [x] 14. Route smokes for four chart routes that had only a route-map pin.
- [x] 15. Pins: `PanelSunburst` in `LAYOUT_OWNERS`, the light surface, `facility_slots`.
- [x] 16. `webapp.utils.charts.draw_chart` at all 21 call sites; a cached page declines to
  cache a chart error.
- [x] 17. Hover titles on pies, histograms, stacked charts, area bands and Pace (four
  commits), with project titles for viewers `hover_titles` admits.
- [x] 18. Table legends with figures on the usage trend, disk usage and the jobs timeline.
- [x] 19. The chart frame: `fragments/chart_bits.html` (`chart_figure`, `chart_loading`,
  `chart_pills`, `chart_error`). Twenty loaders, twenty pill groups, fifteen unnamed charts.
  Gate: `tests/unit/gates/test_chart_frame.py`.
- [x] 20. `charts.css`. Pace's doubled gutter, one pie cap.
- [x] 21. The status history pages change their window in place (`chart_pills` with `select`
  and `push`), with no fragment route.

- [x] Growth rule. This sweep's new class is **a shared opener whose shell each page must
  remember to include** (item 2). The modal-shell gate walks `extends` and `include` but not
  `{% from %}`, so it cannot see which hosts call a macro. `SITE_WIDE_SHELLS` pins the
  structural answer: such a shell is included by the base page and nowhere else. The
  dashboard skill says so beside the modal trap.

**Deviations from the handoff:**
- Order: bugs, then the safety net (13 to 15) ahead of the refactors it guards, then 5, 4, 6,
  8 to 12, 16 to 21, and 7 last, so prose was rewritten once.
- Item 2: the handoff's pin (`jobs_usage_panel.html` in `HTMX_FRAGMENT_SHELL_DEPS`) cannot
  work, for the reason under Growth rule.
- Item 6: `PaceChart(top_n)` stays (a sample passes it; the layout clamps it), and
  `allocations.css:31-44` was not dead (its `width: 100%` stretches Pace); item 20 moved it.
- Item 8: one duplicate `decorate`, not four.
- Item 12: the three-ring rim keeps `+N` on the wedge (a 7pt radial label where `12 other`
  rarely fits); its hover says `N other`. Plugin remainders read `Others`: the count is unknown.
- Item 16: the five places a panel skips its chart when it has no rows stay. Each panel's own
  "no jobs match" message covers the table too.
- Item 17: bar segments hover with their own value, not the band total; area bands and Pace
  got titles although `CHART_HOVER_LAYER.md` had left areas out. That plan records both.
- Item 20: the ring charts stay out of the below-desktop gutter, on purpose (grid columns).
- Item 21: swapping only the chart would have left the statistics card, the breadcrumbs and
  the user/project card on the old window, so the page's main content is swapped instead.

**Tried and dropped:**
- Following `{% from %}` in the modal-shell gate's closure walk: 36 of 54 pinned entries
  change, mostly noise (an imported file is not a called macro), and it surfaced one lead,
  `dashboards/user/accounts.html` (allocate-down and exchange modals), left open below.
- `MaxNLocator(integer=True)` with its default steps on the dual-panel count axes: ticks at
  150, 300, 450. `steps=[1, 2, 5, 10]` keeps AutoLocator's ticks less the halves.
- Naming fs-scan histogram segments after the fold: a uid cached as a string was taken for a
  username. Owners are rekeyed by username before the fold.

**Measured:**
- Hover titles add about 11% to the bar charts (a 365-day, 11-band usage trend: 1.39 MB of
  SVG before, 156 KB of titles; the 120-bar jobs timeline: 405 KB to 454 KB) and 12% to the
  three-ring chart on Derecho (242 KB to 270 KB, 436 project titles).
- Pinned routes with one more query each: Pace 40 of 55, expanded 28 of 36 and 17 of 22.
- Item 19: 32 of 38 before/after page shots pixel-identical; the six are the intended ones.
- Item 20: 104 of 114 computed-style captures identical; the ten are Pace's gutter and one
  color serialized differently.

**Open from this round:**

- [ ] **The By User sunburst** (Ben, 2026-10-05): facility, panel, user, with usernames on the
  rim. Needs a user x account rollup in `hpc-usage-queries` first.
  `docs/plans/JOBS_USER_SUNBURST_HANDOFF.md`.
- [ ] A usage trend over a long window is megabytes of SVG (4,015 rectangles at 365 days by 11
  bands), before any title. Weekly bars past some span, as the jobs timeline does, would fix it.
- [ ] `dashboards/user/accounts.html`: the import-following experiment says it reaches the
  allocate-down and exchange modals without including their shells. Not read for intent.
- [ ] The chart-expand shell is still hand-rolled (entry 9's scaffold item); its ids are
  `...Title` / `...Body`, which `svg-chart-links.js` reads.
- [ ] Count axes outside the dual panels (jobs histogram, timeline) can still tick at halves.
- [ ] `test_account_requests_manage.py::TestEventEnrollmentLedger::
  test_existing_user_invite_without_event_records_nothing` counts every `EventEnrollment` row
  and failed once under xdist; passes alone. (`test_contract_audit.py`, entry 10, also bit.)
- [ ] The local `hpc-usage-postgres` container was down for this sweep, so no jobs chart was
  seen in a browser: By Project expand, the timeline legend and the jobs hovers want a look
  on samuel-dev.
- [ ] Carried from the handoff's "Ledger only" list, not built:
  - Palette single-sourcing and the brand-drift tokens (entry 5): every fingerprint moves.
  - The `auto` theme; a styled tooltip (`CHART_HOVER_LAYER.md` step 4); per-surface figure
    tuning (`MOBILE_CHARTS.md`).
  - The expanded chart reuses the viewport's layout and is stretched by CSS.
  - "Others" is the largest band on the status load chart at top 15: a data-design question.
  - JS: the param-stripping `configRequest` code in `layout-axis.js` and
    `nav-view-persistence.js`; two cookie writers, one setting `Secure`; the breakpoint
    strings in four files.
  - Facility ordering written three times (`sunburst.py`, `jobs/routes.py`,
    `allocations/blueprint.py`, the last by id rather than slot).
  - The #707 review items on entry 1: the run-out tick's color token, Pace's zero projection
    for a new project, calendar month figures living only in hover titles.
  - `CacheBase.bytes_used` (entry 4); matplotlib's own ids repeating when one cached SVG
    appears twice on a page.

## 12. 2026-10-05: area sweep, `src/` from the air (allocation usage, import graph)

**Mode:** area, all of `src/` (117k lines, 30% prose), read for the structural debt a small team
has to carry rather than for detector leads, which sweeps 1–11 had drained. **End commit:**
`2122755e` (`origin/staging`). Three censuses (allocation usage, the XRAS footprint, the route
monoliths and CLI) ranked three findings; Ben picked #1 and #3, deferred XRAS and left #2 open.
`src/` across the branch is +262 / -1,646.

**Parity:** `utils/profiling/usage_sweep/` (untracked): 659 captures over 108 projects (every
non-leaf, a child of each, inheriting and disk holders, charged leaves, SCSG0001) of every live
usage assembly at a fixed as-of date, plus a rule matrix that sums each anchor both ways from the
kernel. Two runs of unchanged code agree exactly on mysql-test and postgres-test; the backends
differ from each other only at the eighth significant digit.

**Done, in this sweep's PR**, one commit each:

- [x] Dead: `sam/queries/examples.py`, the ORM notebook, the `sam_search_cli` shim (-425).
- [x] `sam/queries/__init__.py` re-exports nothing. Its 122 names had one consumer, the dead
  `examples.py`; the facade was the whole reason for the eager-import trap three docstrings, a
  CLAUDE.md DON'T and two tests described (-418).
- [x] The schema packages bind `sqla_session` to a proxy, so `import sam.schemas` loads no Flask;
  `tests/unit/gates/test_layer_imports.py` holds the facade empty and the `sam`-side packages free
  of module-level `webapp` imports.
- [x] `Project.sums_as_subtree()`: the leaf-versus-subtree rule, written 5 times in 3 shapes (8
  copies of the coordinates check), now one method. **The four rules agreed on every row:**
  `is_leaf()` already answers True without coordinates, and the "leaves included" spelling can
  only differ through a deleted or duplicate account, of which both snapshots hold zero.
  Rule matrix: 247 anchors, 146 on parents, 80 with a subtree total that differs from the
  own-account total, 0 disagreements.
- [x] `usage_anchor` / `anchored_charges` in `accounting/calculator.py`; the four hand-built anchor
  dicts and the `Project.batch_get_*_charges` pass-throughs are gone; fstree needs no `Project`.
- [x] One assembly. `Project.get_detailed_allocation_usage` reshapes the dashboard builder's rows
  (its 7 callers gain the read model; `include_adjustments=False` works, it raised before);
  `AllocationWithUsageSchema` sums through the kernel once per allocation per dump (statements
  2,926 -> 712 over the set); the per-account kernel copy (`get_subtree_charges`, five siblings,
  `calculate_charges`) is deleted. **Output change:** the CLI JSON drops the unread `hierarchical`
  key. Perf tier green, `baselines.json` unchanged.

**Tried and dropped:**
- Having the API routes precompute usage and hand it to the schema (plan step 1f): memoizing one
  kernel call per allocation got the 4x without a new context key, and the read model already
  serves those routes when fresh.
- Deleting `sam/queries/xras_remediations.py` (tests-only): XRAS, so it waits with the rest.

**Deferred until `XRAS_SUBMISSION.md` lands (Ben, 2026-10-05); re-measured and worked in sweep 37.**
The XRAS census (22.7k Python
lines, 4.9k template lines; two HTTP clients on purpose; the query modules do three different
jobs): `webapp/dashboards/allocations/xras/remediation.py`'s seven editors each repeat a
`_safe_*` fallback / GET modal / one-click-write triplet (984–1929; about -250);
`xras_api/admin_client.py`'s 14 write calls share a read/write/re-read tail `_act` could
generalize (about -150); the preflight batch duplicated by `manage/xras_remediation.py:257` and
`scheduling/tasks/xras_sweep.py:265` (about -60); five of the six `xras_views` classes and
`queries/xras_remediations.py` have no `src/` caller (about -200); both clients import parsing
helpers from `queries/xras_requests.py`, so the HTTP layer depends on the query layer; about
1,000 lines of over-budget prose in `integration/xras.py`, `xras/extractors.py`,
`queries/xras_actions.py`, `queries/xras_accounts.py`, `api/xras/actions.py`. The
adjustment/supplement handler clone was read: leave.

**Open from this sweep:**

- [ ] **`admin/projects_routes.py` (3,527 lines).** Nine sections with clean ranges (create
  210–689, add/exchange 1017–1537, renew/extend 1538–2313, linked entities 2689–3027,
  directories CRUD 3028–3394, access grid 3395–3527) want to be ~6 modules on the same blueprint.
  Project creation (`:580–660`) is duplicated in `sam/xras/handlers/new.py:170–207` and belongs in
  `sam.manage.projects.create_project()`; `_exchange_candidates:1195`, the renew date proposals
  `:1547–1660` and the contract auto-retire `:2943` are domain rules testable only through Flask.
- [ ] Eight retire/toggle routes on one `management_transaction` + error skeleton
  (`resources_routes.py:160,238,261,386,749`, `contracts_routes.py:694`,
  `projects_routes.py:3268`, `admin/blueprint.py:1262`, which has no guard): extend
  `handle_htmx_soft_delete`.
- [ ] `_window_control_context` exists three times (allocations blueprint, `jobs/routes.py:1473`,
  `disk_scans/routes.py:168`); home: `utils/age_bands.py`. Homes for the other private imports:
  `_available_primary_groups` -> `sam/queries/lookups.py`; `_user_can_access_project` ->
  `utils/project_permissions.py` (`_get_sam_user` repeats a query `current_user.sam_user` has);
  `_RESOURCES_TABS` / `_ORGANIZATIONS_TABS` -> move the page routes into their modules.
- [ ] The six linked-element routes (`projects_routes.py:2833–3006`) check a global
  `require_permission` where their GET is project-scoped. A policy decision, not a tidy-up.
- [ ] CLI: ~~shared option bundles~~ and ~~the provisioning-issues table, status-style and
  timestamp helpers~~ (sweep 20); the mnemonic handlers onto `HtmxFormHandler` (about -40);
  `legacy_dedup_key` once a notification cycle has passed.
- [ ] `READ_MODEL.md:141` now matches the code: resource details' summary card is served by the
  read model through `get_detailed_allocation_usage`.
- [ ] Prose: `src/` is 30.0% doc lines; `DOC_SLIMMING.md` phases 5–8 remain the vehicle.

## 13. 2026-10-06: area sweep, `templates` round 6 (Resource Details, round A)

**Mode:** area, `templates`, from `RESOURCE_DETAILS_SWEEP_HANDOFF.md` round A. **End commit:**
`b682c918` (`origin/staging`, sweep 12 merged). Aesthetic contract as sweeps 5–9: each commit
declares its visual change; bug fixes say "bug". Proof rig: staging served on 5053, the branch on
5052, `ui_snapshots.py` in the six states on CESM0002 (Derecho, Campaign_Store), P93300042/Casper
(shared) and SCSG0001/Derecho; Playwright smoke of every control moved.

**Done, in this sweep's PR**, one commit each:

- [x] The compute and disk scope pickers are `project_tree_rows` tables. The macro gains a picker
  mode (`href`, `link_attrs`, `idle_title`, `value` as node macros); its two older callers render
  byte-identically (HTML diffed against staging). `.tree-list` (two CSS blocks) is deleted, and
  `.tree-node-current` keeps only its `<tr>` form, which drops the whole-row bold (bug).
- [x] The summary rows are `allocation_cells` + `allocation_actions` (`edit_url=` added for the
  user-route edit form). `get_resource_detail_data` stamps `elapsed_pct` / `bar_state`;
  `get_detailed_allocation_usage` is untouched, so the CLI JSON and `/api/v1/users` do not move.
  `shared/usage_bar.html`, `.progress-small`, `.table-col-usage`, `.table-bordered` are deleted.
- [x] Nine card headers on `collapse_toggle` + `.accordion-chevron` (now in components.css). Their
  chevrons never rotated: `.transition-smooth` had no transform (bug). `drill_toggle` added to
  `collapse.html` for a row that also holds a link (By User rows: `user_link` + chevron button,
  `data-bs-target` kept on the `<tr>` for `openUserRow`).
- [x] Column roles: every numeric cell on both pages and the subtrees is `.col-num`; `user_count | fmt_number`.
- [x] Paths are copyable (Ben, 2026-10-06): the disk tree's fileset paths ride an inline
  `copy_button` in the size cell (the name cell truncates); the Filesets Path cell is a link plus
  a copy icon on a new `.cell-truncate .cell-path` (min-width 12rem). The Filesets row stops being
  a `data-action="navigate"` row: a copy button there would also navigate, because the clipboard
  listener on `body` lets the click reach the document-level dispatcher.
- [x] The rolling-rate gauge's 16 inline styles are a `.rate-*` family (geometry on custom
  properties; fill color a state class). Pixel-identical gauge (edge rows aside). Limit actions
  are icon `btn-row`s.
- [x] Bug, pre-existing: on a phone the gauge's bar column resolved to zero width and the
  fixed-layout usage tables split header words letter-wise. `minmax(6rem, 1fr)` + a wrapping
  annotation; the usage tables take a min-width and scroll.

**Handoff corrections (census, 2026-10-06):** `.progress` stays (four status templates use it;
the three `!important`s are on global `.bg-*` utilities); 9 card headers, not 13; 49 `text-end`
cells, not 24; `page_header` was already on both pages; the rolling bar is a rate gauge, not a
pool bar, so it takes neither `alloc_meter` nor round B's pool tone; the disk tree's clickability
and URL differ from compute (no `usage_tab`).

**Tried and dropped:**
- Passing `elapsed_pct` through `get_detailed_allocation_usage` (the handoff's route): it feeds
  the CLI JSON envelope and `/api/v1/users`, so the summary computes it beside its other
  page-only keys instead.
- An `extra=` cell hook on `project_tree_rows` for the copy icon: a trailing icon in a truncating
  cell is the first thing clipped, so the icon lives in the value cell.

**Open from this sweep:**

- [ ] The Filesets card could not render on the local snapshot (no multi-fileset project with
  `disk_activity`); proven by test client + injection. Recheck on samuel-dev.
- [ ] `css-dead`'s dynamic-stem count is 20 (from 16): the four `rate-{{ state }}` classes.
- [ ] The threshold inline form (`threshold_form_htmx.html`) keeps its documented inline styles.

## 14. 2026-10-06: area sweep, `templates` + `py` round 7 (one shared-usage grammar, round B)

**Mode:** area, from `RESOURCE_DETAILS_SWEEP_HANDOFF.md` round B, stacked on entry 13's branch.
**End commit:** `b682c918` (`origin/staging`). One rule for a shared (inheriting) allocation
everywhere it is drawn: the project's own % and Used, "from <root>", the pool's Remaining.

**Done, in this sweep's PR**, one commit each:

- [x] `alloc_meter(..., pool_pct=)`: the pool as a lighter layer of the same hue under the solid
  own share; `.meter-over` (red) follows the pool. `allocation_cells` passes it and restores the
  elapsed tick shared compute rows dropped. A negative Remaining is `text-danger` (bug: muted).
  B.5 (Ben): Allocated keeps sorting by the pool's amount; its title says so.
- [x] Glossary: `g_shared_pool` rewritten (it described the tones backwards and had no caller)
  and carried by `g_usage_bar`, the "% used" help; `g_roots_only` names the pool's Remaining.
- [x] Bug: the card's usage badge read the pool's % over rows showing the project's own; it
  now takes the highest % the rows show and names the fullest shared pool in its title. 30d /
  90d limit lines on a shared row say "pool".
- [x] Bug: shared DISK rows mixed units and owners (own TiB as `used`, TiB-years as
  `self_used`; the summaries path forced them equal; the API schema did both). Pool = the root's
  subtree capacity, self = the project's own, in the builder, the summaries path, the API schema
  and both read-model paths. Found on the way: `bulk_get_subtree_disk_capacity` double-counted a
  repeated pair (the whole-snapshot projection read a 4,096 TiB pool as 8,191).
- [x] `sam-search project`'s shared rows read as on the web; the JSON envelope is unchanged.

**Output changes:** shared DISK rows only. `used` / `remaining` / `percent_used` go from the
project's own TiB to the pool's, and `self_used` from TiB-years to the project's own TiB, on
`/api/v1/projects/<projcode>/allocations` and, because the builder feeds
`Project.get_detailed_allocation_usage()`, on `GET /api/v1/users/<username>/projects` (readable
with an API key) and in `sam-search --format json project`.

**Parity:** sweep 12's 659-capture set moved 0 values on MySQL and Postgres. It holds no shared
disk row (its inheriting set is capped alphabetically at 25), so a new untracked
`utils/profiling/usage_sweep/shared_disk.py` captures all 91 inheriting DISK allocations through
the builder, the summary and the API schema, staging vs branch: only inheriting rows move (58
`used`, 15 `self_used`, 32 summary `total_used`), MySQL and Postgres agree exactly.

**Design and deviations (brand stance of entry 5):** no new hue; the pool tint is the row's own
color mixed 32% toward the track. Measured in-page: solid vs tint 3.4:1 light / 3.2:1 dark (40%
fell to 3.0 / 2.7); tint vs track 1.6:1 / 1.8:1. **Deviation:** the pool layer is below WCAG
1.4.11's 3:1 against the track; it is supplementary, since every shared row also states the
pool's Remaining as text and its title names both figures. In the over state the tint spans the
bar, so only solid vs tint matters (2.3:1, red on red).

**Tried and dropped:**
- A stronger mix for the over state (45-65%): the tint never meets the track there, and a
  stronger mix only lowered solid vs tint (2.0 -> 1.6).
- Keeping the API's `current_used_*` on the project's own subtree: the read-model row carries one
  snapshot date (the pool's), so on and off could not agree; they follow `used`.

**Open from this sweep:**

- [ ] Read-model rows written before deploy carry the old shared-disk figures until the hourly
  `refresh_allocation_state` rewrites them; run it once after the deploy.
- [ ] The rolling-rate fragment keeps its "(N yours)" slice beside the pool's burn: it is a rate
  gauge, not a meter, and its banner already says the rate covers the pool.

## 15. 2026-10-06: area sweep, `templates` round 8 (jobs explorer, disk scans, drill macros; round C)

**Mode:** area, `templates`, from `RESOURCE_DETAILS_SWEEP_HANDOFF.md` round C, stacked on entry
14's branch (`36897959`). **End commit:** `b682c918` (`origin/staging`). Aesthetic contract as
before. Proof rig: staging served on 5053 and the branch on 5052, both with fs-scans on
(`ALT_FS_SCANS_ENABLED=1`, the round's first commit) against the read-only plugin replica. Pages:
both explorers (the jobs pages pinned to a past window, since the machine view lists live jobs),
CESM0002 Derecho Job History and Campaign_Store Filesystem Scans, status Job History / Filesystem Scans.

**Done, in this sweep's PR**, one commit each:

- [x] The jobs and disk-scans partials and both explorer pages moved to `dashboards/jobs/` and
  `dashboards/disk_scans/` (a partial lives with its blueprint; 48 path sites). `--styles
  --compare`: 0 of 42 captures differ (the two live job pages reshot with a pinned window on
  both commits at once).
- [x] `sort_link(..., extra_qs=, fixed_dir=)`. The per-job table's private copy goes (per_page
  rides `extra_qs`). The directory table's `dir_sort_link` goes: `fixed_dir` sends no `sort_dir`
  and points the arrow the facade's way, so Path points up (bug). The route reads the key through
  `read_sort` against `_DIR_SORT_WHITELIST` (kept).
- [x] `collapse.lazy_drill_row` (tr#`<rid>-row`, body #`<rid>-content`, `persist=`) beside
  `drill_toggle`, which the By User / By Project and disk owner/group drills adopt. Pixel-identical
  (`--element` + `--compare-pixels`, six states).
- [x] `collapse.owner_tier`: a band's owners are rows of the outer table in its columns, one
  collapsing `<tbody>` per band (closing a band hides any open drawer), with a trailing Share
  `share_bar` (Ben: band share of the whole, owner share of the band). Histogram, timeline and the
  disk distribution adopt it. On a phone the nested tier never scrolled (bug, entry 8); the outer
  table now scrolls. `tier_num` reads 'charges' as cpu + gpu (no dict carries the key; a plain
  `sum(attribute=)` raised under the Charges pill before it shipped). Owner modal buttons take
  `btn-entity` (20px names). The disk distribution keeps its Owners count as a column (Ben: no
  count badges on row labels).
- [x] Column roles on every jobs and disk-scans table; the job name is the one `.cell-truncate`
  column (10rem floor, `components.css`). One filter-width scale (`.ctl-w-xs..lg`,
  `.ctl-minw-picker`, `filters.css`) for both filter panels: 14 inline widths go; Queue and the
  numeric fallbacks widen 10px.
- [x] Bug: the plugin-off banner's "Check the Database card" link was `/dashboards/admin/configuration`,
  never a route. `url_for`; `jobs_fragment`'s copy of the banner calls `jobs_disabled()`.
- [x] Exit status through `exit_status_badge`; the uncalled `mode_badge` is deleted.
- [x] Bug: the directory table's Last Access header sat left of right-aligned dates. Paths are
  `.cell-truncate .cell-path`; the folder icon is the copy button (Ben: one icon per path), and the
  drill link is titled "Browse into <path>". The atime prints through `fmt_date` (the route
  normalizes the plugin's datetime or ISO string with `parse_wire_date`).
- [x] `page_header` on both explorer pages.

**Handoff corrections:** 18 files moved and 48 path sites, not 25 in 8 files; `mode_badge` had an
import but no call; the owner tiers' columns differ (the timeline adds Charges, the distribution
Data/Files), so the macro takes a column spec rather than one fixed table.

**Tried and dropped:**
- A `group_count` badge on the distribution's band label in place of its Owners column (the
  wire-dashboard §7 group-row rule): Ben, the badge is noise; a count that matters is a column.
- A separate copy icon before the folder icon: two icons for one path.

**Open from this sweep:**

- [x] **Phone-width wrap sweep (Ben, next after this round):** a chevron or caret plus a name in an
  auto-width cell wraps onto two lines on a phone (the owner tier did until `text-nowrap`); Ben has
  seen carets with project codes do it elsewhere. Done in entry 16.
- [ ] Bug, pre-existing (staging too): sorting the per-job table by Elapsed desc puts null-elapsed
  jobs first on Postgres; `_visible_cols` then folds the empty columns, Elapsed included, so the
  sort cannot be toggled back.
- [ ] `copy_button`'s title is the copied text, so a hover on the folder says the path, not "Copy";
  discoverability rests on the aria-label and the toast.
- [ ] The distribution's tier persists open across reloads (no `data-no-persist`) while the jobs
  tiers do not; kept as it was.
- [ ] The By User / By Project drawers and the owner drawers render a full per-job table in a
  spanning cell; on a phone that table widens the outer one (it scrolls as a whole).

**Pre-staging review of entries 13-15 (2026-10-06), on this sweep's PR:**

- [x] Bug: disk Resource Details' Capacity Summary, on a scope drawing on another project's pool,
  subtracted the scope's own bytes from the pool's amount (P03010039: Remaining 2,796 TiB while
  NCGD0009's pool is 1,300 TiB over). The row is `allocation_cells` fed by the route:
  `scope_disk_pool` (moved from the blueprint to `sam/queries/disk_usage.py`) names the pool's
  owner, and a scope that is not the owner reads as every shared row does. A scope that owns its
  pool renders as before.
- [x] The dashboard skill's reuse list and `/dev/gallery` name `drill_toggle`, `lazy_drill_row`,
  `owner_tier`, `sort_link`'s two arguments, the `ctl-w-*` scale and `copy_button`.
- [x] `AllocationWithUsageSchema._disk_caps` was memoized per instance and never cleared (#739
  gave `_sums` a one-dump lifetime); it shares that `dump()` hook now. No figure moved: every
  caller builds a schema per request.
- [ ] A `?fileset=` view on a project that owns its pool still reads Remaining as the pool's
  amount minus that one fileset's bytes.
- [ ] The card's usage badge is silent when only the pool is nearly spent (own 3%, pool 96%); the
  meter's lighter layer is the one cue. Ben's call; left as entry 14 set it.

## 16. 2026-10-06: area sweep, `templates` + `css` (the phone-width wrap sweep, round D)

**Mode:** area, from `PHONE_WRAP_SWEEP_HANDOFF.md` (now under `implemented/`, with an as-built
section). The branch is `phone-wrap-sweep` off `origin/staging` (`0cdf5b96`, #741).

**Proof rig:** the base (`0cdf5b96`) on 5054 and the branch on 5052, both with fs-scans on, and
one saved stub login per server. Before the work, at 360px (every collapse and tab forced open
three times):
- CESM0002 Campaign_Store Resource Details: 45 wraps
- the CESM0002 job explorer: 33
- SCSG0001 Derecho: 9

These match the handoff's census. WARNING: a dev server left running on a port makes
`dev_server_alt.sh` fail with "Address already in use" while the old server keeps answering. The
first baseline of this round came from a pre-#741 server that way. Check the listener's cwd
(`lsof -a -p <pid> -d cwd`) before trusting a "before".

**Done, in this sweep's PR**, one commit each:

- [x] **Bug, drill rows:** on a phone the chevron sat on a line above its label.
  - One rule in `components.css`: a `.table td` whose first element is a `.collapse-icon` or a
    collapse button does not wrap. It reaches about 30 cells; 7 were already nowrap and 20 hold an
    icon or a short identifier.
  - The XRAS audit errors cell keeps its chevron and count in a `text-nowrap` span, so its 38ch
    excerpt still wraps.
  - Result: the three pages above went to 0 wraps. Page overflow was unchanged on all 9 pages
    measured, and every widened table already scrolled in its `table-responsive`.
- [x] **Bug, collapsible headers:** the chevron wrapped onto a line of its own.
  - The chevron comes first and `float-end`, as on Resource Details, so the title flows around it.
    On a phone the project card's title row is block flow.
  - Applies to the project card (the `/user/` dashboard and admin Expirations), User / Resource
    Access, and Project Hierarchy (the switch and the toggle float together).
- [x] **One chevron vocabulary.**
  - Two rotation idioms remain: `.collapse-icon` for rows and `.accordion-chevron` for headers.
    `.access-grid-chevron` is deleted, and the access grid now points down when collapsed.
  - New `collapse.section_toggle(target_id, label)` for a section heading's chevron. Three bare
    `btn  btn-link` chevrons became it; before, they never turned and had no label. It has a
    gallery specimen.
- [x] **Detector.** `scripts/ui_snapshots.py --wraps` (`--pages wraps`, `--width 360`), and
  `e2e/test_phone_wraps.py` at 360px.
  - The e2e checks: the CI-filled pages, Manage Project, and a squeezed drill-table fixture with a
    control case.
  - Against staging it fails 3 tests: the two project-card chevrons, User / Resource Access, and
    the fixture.
- [x] The dashboard skill's section 6 says where a chevron goes, and names the check and the gate.

**Proof:**
- `ui_snapshots.py --wraps --pages wraps` on the branch: 0 wraps across all 50 pages at both 360px
  and 390px. The census before the work found 213 at 360px.
- Dark mode, phone and tablet, of the touched headers: by eye.

**Handoff corrections:**
- D.1 reaches about 30 cells, not 6.
- D.2's nowrap flex row cost a line on four of six `/user/` headers. Floats cost a line only where a
  title fits with under 20px to spare (SCSG0001 83 to 107px, SSSG0001 73 to 81). SVST0002 went 147
  to 131, and User / Resource Access 112 to 88.
- D.3 had three bare toggles, not one.
- D.4's unit fixture test could not run the JS (the unit tier has no browser), so the gate is in
  `e2e/`.
- The census is noisy: SCSG0001 Derecho gave 9 hits at 360px and 82 at 390px on the same code.

**Tried and dropped:**
- A `.chevron-header` nowrap flex row ([content | chevron]): it reserves the chevron's column on
  every line of the title.

**Open from this sweep:**

- [x] Pre-existing page overflow at 360px, unchanged by this round: SCSG0001 Derecho Resource
  Details 17px, the job explorer 22px, admin Expirations 30px. Fixed on the stacked
  `phone-overflow` branch:
  - The first two were the shared pagination strip; it wraps now.
  - The 30px was the bare `/admin/expirations` fragment measured with no CSS. On its host page
    (`/admin/projects`) the real overflow was a 553px contract-source badge in a 69px value column.
    The project info grid now stacks its multi-line rows on a phone, and its badges may wrap.
- [ ] The census is phone-only; no tablet (768px) pass was run.

## 17. 2026-10-06: area sweep, `templates` + `css` (the mid-word break sweep, round E)

**Mode:** area, from `PHONE_MIDWORD_SWEEP_HANDOFF.md` (now under `implemented/`, with an as-built
section). The branch is `phone-midword` off `origin/staging` (`5f27d3b7`, #745).

**Why:** inside any Bootstrap `.card` (`word-wrap: break-word`) a column narrower than its
longest word splits the word, so every mid-word break marks a layout too narrow for its content.
The fix belongs to the layout, not the text.

**Proof rig:** the base (`5f27d3b7`) on 5054 and the branch on 5052, fs-scans on, one saved
stub login per server. Census before the work at 360px (every collapse and tab open):
86 hits on 9 pages, 38 + 36 of them the project info grid (nested in the admin Expirations card,
and the Directories paths on `/user/`), 6 the Resource Details "Charges" headers, 2 the config
page, 2 the dev gallery. The census keyed one hit per (host, box signature, column), so a `<dl>`
whose every `dd` split counted once; the promoted detector adds the word.

**Done, in this sweep's PR**, one commit each:

- [x] **Project info grid keys off its own width** — the tree's first container query.
  `.project-stats-box` is `container: stats / inline-size`; at 24rem a multi-line value goes
  under its label (replacing #745's `<576px` media rule), at 16rem every label sits over its
  value. 24rem, not the handoff's 30rem: the user card's box is 27rem on a tablet.
  - Containment: all 15 emit sites rendered at 360 and 1440px, none 0 wide; tablet and desktop
    pixel-identical on `/user/`, `/user/info` and the Expirations card (0 of 10 differ).
  - Nested card values 118 -> 204px. The wire-dashboard skill's section 10 says `@container` is
    in use and what `inline-size` containment costs.
- [x] **Bug, directory paths:** `/quasar/HPCD` split as "/quasar/H" / "PCD". A `path_breaks`
  filter (`webapp/utils/template_filters.py`: escape, then `<wbr>` after every slash) on the
  Directories row. It lives in the webapp because `sam.fmt`'s registrar also feeds the notify
  sandbox.
- [x] **Bug, usage-table floors:** "Charges" needs 85px with its help term and 96px with the
  sort arrow; the fixed columns gave 82-83. `.usage-table-5` 32 -> 34rem (87px),
  `.usage-table-4` 26 -> 31rem (99px). This also closes `SAMUEL_PRESENTATION.md`'s "Mobile
  table headers wrap mid-word" follow-up (#741's floors had cleared Users, Jobs and the values).
- [x] **Config page, plus the detector.** `.config-stats` stacks dt over dd below 576px (dd
  120 -> 242px; the caching, server, rate-limits cards and the notification modal share it).
  `scripts/ui_snapshots.py --midword` (`check_midword`), with `check_wraps` sharing one
  `open_everything` walk; `e2e/test_phone_wraps.py` asserts no mid-word hits on its pages plus
  `/admin/projects` with Expirations open, and a 60px card fixture proves the detector live.
- [x] The unplanned-city skill's Legibility pass has the mid-word heuristic.
- [x] **Gallery specimen** (`/dev/gallery` → Stat grids): `render_project_info` at the card's
  width, 22rem and 14rem, so both rungs are visible without finding a nested card. Building it
  found two facts: a flex item sized by `max-width` alone is shrink-to-fit, so the contained
  grid collapsed to 156px (the wrappers now have definite widths); and a box cannot query its
  own width, so the pair count (2 at 768px, 3 at 1200px) stays a viewport rule, with one opt-in
  `@container stats (max-width: 36rem)` cap for a caller that wraps a narrow box in its own
  `container: stats` (the gallery's narrow specimens). Real pages are pixel-identical.

**Proof:**
- `ui_snapshots.py --midword --pages wraps --width 360` on the branch: 3 hits across the 48
  pages, from 86 before the work: one config-page Postgres URL and the two gallery titles, both
  on the open list below. At 390: 2 hits, both config-page URLs (the gallery titles fit).
- `e2e/test_phone_wraps.py`: 18 pass on the branch. Against staging the two mid-word page cases
  fail (`/user/accounts`: "HPCD"; `/admin/projects`: "Environmental" at 118px and the
  Directories paths) and the other 16 pass.
- Phone shots before and after of the Expirations card, a `/user/` card, the two Resource
  Details headers and the config page, sent to Ben.

**Handoff corrections:**
- 24rem, not 30rem, for the inline-row rung (measured above).
- The card template is `dashboards/user/partials/project_card.html`; the `fmt_*` filters are
  registered from `sam.fmt`, not `create_app()`, so the new filter has its own module.
- `.config-stats` is shared by four other surfaces.
- The census under-counted lists (one hit per box signature).

**Open from this sweep:**

- [ ] `/dev/gallery` specimen titles (`date_range_picker.date_range_picker`): a dotted
  identifier in a card header; dev-only.
- [ ] `/admin/configuration`'s Postgres URLs still split at 360px: a URL has no break point, and
  `word-break` is what holds it on a phone. `path_breaks` at the slashes is the candidate.
- [ ] The census is phone-only; no tablet (768px) pass was run.

## 18. 2026-10-08: area sweep, the XRAS incoming surface against a peer

**Mode:** area, `src/webapp/api/xras/` + `src/sam/xras/` read against ACCESS's accounting
service (`allocations-api.access-ci.org/xacct/`, 37 endpoints) and `api.xras.org/apidoc/1.0/`.
Branch `xras-sweep-peer` off `origin/staging` (`0bf88a49`, #764).

**Why:** the peer is the first other implementation of the contract we serve (it is what
XRAS posts into for ACCESS sites). The question was which of its endpoints we lack, whether
its choices close an open question in `docs/xras/`, and whether a different approach is
suggested. Ben's underlying goal is a closed author → approve → receive loop.

**The measurement that ranked everything** (prod `xras_action_log`, six weeks since the
cutover): 285 rows — processed 237, failed 42, rechecked 3, manual 2, **unmapped 1** (#182,
`GET /v1/users/projects/<u>`, `remote_actor='XRAS'`: XRAS proxying our own `/v1/projects`
probe); 0 `POST /roles`; action types New 124, Extension 115, Supplement 45 and nothing else.
Every endpoint the peer serves and we do not (the `/v1/users/…` membership family,
`/users/projects`, `/projects_managed`, `/usage/by_month`, `DELETE /roles`, `/test_auth`) has
never been requested of NCAR. The design difference behind the gap: XRAS is ACCESS's system
of record for allocation membership (their service holds `spState: active / pending-active`
per user and resource and XRAS reads it back); NCAR's is SAM.

**Done, in this sweep's PR**, one commit each:

- [x] `sam-admin xras --status unmapped`: the `click.Choice` is `XRAS_ACTION_STATUSES`
  (it restated five of the six) and `unmapped` has a style in `cli/xras/display.py`. The
  catch-all is now readable as the "what does XRAS want that we don't serve" report.
- [x] `XRAS_OUTGOING_QUERIES.md` § 4.6 said `/v1/projects` was "another service entirely,
  do not re-probe"; `XRAS_SUBMISSION_PROBES.md` R1b and row #182 prove it proxies to us.
  Rewritten to the later fact, with the peer's response schema cited; `XRAS_SUBMISSION.md`
  § 5's `/v1/projects` row answered by the measurement, and a row recording that the API has
  no approve / recommend / finalize / post verb (the peer approves in `xras_admin` too).
- [x] `XRAS_REIMPLEMENTATION.md`: divergence row 5 described pre-catch-all behavior; the
  out-of-scope endpoint list carries the measurement. `XRAS_TRIAGE_PLAYBOOK.md`: the CLI
  caveat, its § 6 sketch row and the § 7 `unmapped` bullet updated; the Date Adjustment
  question closed by data (none posted, the peer has no such type).

**Leave (read, not changed):** the second `POST /actions/<id>/<rid>/<type>` form (0 of 237
posts, in the spec legacy served); ~30 schema fields no handler reads (they document the
wire, `unknown=EXCLUDE` would drop them silently otherwise, `test_xras_wire_vocabulary`
pins read ⊆ declared); the XRAS census deferred in entry 12, still until
`XRAS_SUBMISSION.md` lands. No wire byte changed.

**Open from this sweep:**

- [ ] A **Peer** heuristic for § 4 of the sweep skill: when a peer implementation of a
  contract we serve is published, diff its endpoint list against ours *and* against the
  unmapped log; a gap the log has never recorded is a note, not a build.
- [ ] Asks for Steve, recorded in `XRAS_SUBMISSION.md` § 5: an `admin`-context approve verb
  or an auto-approve rule on the demo instance; whether ARC calls `/v1/projects` for NCAR;
  whether `xras_admin` would render `/v1/usage/by_month` if we served it.

## 19. 2026-10-09: area sweep, PR #773 (the LDAP sync API) from the air

**Mode:** area, the open branch `ldapsync-api` read against the whole tree, base
`origin/staging` (`afafd5b9`). Commits landed on the PR's own branch (still draft), so there is
no sweep PR; the soak of the converged stack ran on throughout.

**Why:** #773 adds ~2,000 lines and several concepts at once (a legacy-compat blueprint with its
own envelope, a matching ladder, purge permits, a recorded deactivation undo, epoch-ms dates, the
first `User` producer). Each piece was right alone; the question was what it duplicated, which
idiom should be the house idiom, what prose it left behind, and whether a silent path sat on the
default route.

**Done, on `ldapsync-api`**, one commit each:

- [x] The lifecycle finish and restore use `unended(now)`, the window every other removal uses
  (a future-start membership is deleted on finish, counted on restore); `end_membership` and
  `unended` went public, which also cleared the window's `private-imports` lead.
- [x] `read_since` with an oversized integer overflowed into a 500; now None. Seven
  warn-and-continue paths got tests.
- [x] Lookups through `User.get_by_username` / `get_by_upid`: `users.username` collates
  case-insensitively on both backends, so the `lower()` fallback was dead and purge's
  `func.lower` skipped `username_uk`.
- [x] `User.update` → `apply_sync`: it writes `None`, the opposite of every other `update()`
  (CLAUDE.md § 7 records the exception).
- [x] Deleted the dead, broken `User.active_account_users` / `User.users` (the detector's lead
  since 2026-10-03; `ACCOUNT_USER_SOFT_DELETE.md` had asked for it).
- [x] `sam/schemas/wire.py`: the lenient string, the optional factories, the ignore-unknown base
  and `EpochMillis`, shared by the XRAS and sync input schemas (XRAS bytes unchanged).
- [x] `webapp/api/helpers.flatten_errors` / `compact_json`, shared by XRAS and the sync.
- [x] `sam.dates.end_of_day` adopted at its six hand-rolled twins (three in the allocation
  usage queries, the renew handoff, `parse_ymd_end_of_day`, the lifecycle grace end);
  `format_ymd` replaces the sync's `_ymd` and XRAS's `_date_string`; `parse_ymd_or`'s keyword
  no longer shadows the function.
- [x] The CLI undo follows the JSON conventions (`not_found` envelope,
  `json_unsupported_for_writes`, datetimes via the encoder, `date_cell`).
- [x] Prose: inline "superseded by Dnn" pointers in LDAP_SYNC_API.md's plan sections and the
  names the code has; "never creates users" → "never originates users" in seven places;
  CLAUDE.md (ROLE_API_ADMIN, the blueprint, the raw-`active` exception, `membership_cutoff`,
  the undo flags); run.py and the webapp README; two "raw on purpose" notes.
- [x] Small drift: one `parse_int` for the three id readers, `sam.text.ci_unique`, `_blank`
  via `strip_or_none`, `USER_LOGIN` named, XRAS's `_epoch_millis` passthrough inlined,
  `fmt.to_local_dt` says which data its naive-UTC rule covers.

**Deferred (Ben, 2026-10-09):**

- [ ] The reactivation path clears `users.deactivate` (the undo's key) whether or not
  `LDAPSYNC_RESTORE_ON_REACTIVATE` restored anything, so with the lever off — the shipped
  default — the operator undo finds nothing afterwards. Left as is: the feature goes to
  dev/k8s soon and the lever is enabled almost at once; nobody calls the hook-off path in
  practice. If that changes: log `closed_at` when no restore ran and give the CLI `--closed-at`.
- [ ] `Institution.upsert_from_sync` ≡ `Organization.upsert_from_sync`: two copies of twelve
  lines; a `SyncUpsertMixin` waits for a third sync-owned table.

**Leave (read, not changed):** the per-module `_enabled()` lever readers (the house idiom);
`_int_arg` answering 400; the width tables (pinned to the ORM); the purge blocker tuples and
the savepoint delete (no counterpart); `read_json_body`; `_deny`/`roles=` (the house hook;
`/api/v1` keeps the session path); raw `active` checks in the sync (each would change meaning
under `is_active`; noted in CLAUDE.md § 5).

**Open:**

- [ ] `GidAllocation.create_block` sets `next_gid=start_gid`; the model's docstring says NULL
  until the first draw. Ask whether legacy's gidAllocation PUT set it before changing.
- [ ] `LDAPSYNC_TESTBED_VERIFICATION.md` (Status: done) retires to `docs/plans/implemented/`
  once #773 merges — window mode after that merge.
- [ ] `Project.active_account_users` drops the `start_date` guard (nrit review B3, P1-18); the
  `User` twin is gone, this one is still called.

**Growth rule:** a **Default route** heuristic in § 4 of the skill, from the deferred finding.

## 20. 2026-10-09: area sweep, `src/cli` (and the CLI's start time on HPC)

**Mode:** area, `src/cli` (11.5k lines) plus the model calls it makes. **End commit:**
`2af64319` (`origin/staging`). Ben also asked whether the CLI should try the REST API first and
fall back to the ORM, because each run "is a database handshake" on Casper and Derecho. The
sweep measured that first.

**Measured on Casper** (crlogin3, the conda-env build of 2026-09-28, prod `sam-sql`):

| | wall | what it is |
|---|---|---|
| connect to sam-sql | 0.085 s | the handshake |
| one statement round trip | ~4.5 ms | times the statement count |
| `sam-search project SCSG0001` | ~1.9 s | 158 statements, 0.90 s in the DB |
| `sam-search user benkirk` | ~1.0 s | 9 statements |
| `--help`, conda env | 0.57 s warm, 2.8 s cold | imports only |
| `--help`, the apptainer SIF | 1.3 s (1.0 s with a writable pycache) | apptainer 0.15 s; the image ships no `.pyc` for `src/` |

**API-first verdict: not now.** It would save the 85 ms handshake, and an HTTPS request costs about
the same. The cost is round trips times N+1 statement counts, and imports. The project, allocation
and charges endpoints take no API key, and the CLI and API JSON shapes were built independently.
Interactive HPC users run the conda env (`/glade/u/apps/opt/sam-queries/conda-env`); the SIF lanes
are cron-only while their per-lane `env` files are csgteam-only.

**Parity:** `utils/profiling/cli_sweep/` (untracked): `capture.py` runs 112 commands (Rich and
JSON; user, project, allocations, accounting, contracts, admin validate/reconcile/rbac,
not-found and usage-error paths) on mysql-test and postgres-test, recording rc, stdout and
stderr. Two runs of unchanged code agree exactly. `count.py` / `attribute.py` count statements
per command and attribute them to source lines; the same scripts ran on Casper.

**Done, in this sweep's PR**, one commit each:

- [x] `Project.get_user_count()` in one statement: SCSG0001 141 → 32 statements, the perf tier's
  largest project 60 → 1. Equal to `len(project.users)` on 400 projects.
- [x] `latest_allocation_end_by_project`, one grouped `MAX` for both builders; Lead/Admin by
  foreign key. `user --list-projects` 261 → 10 (55 projects), 110 → 10 (benkirk). Perf tier:
  `cli_build_project_core` 136 → 18 (baseline 27), `cli_build_user_projects` 187 → 10 (15).
- [x] `--format json` keeps stdout one document: `rbac --effective` without grants,
  `--validate` / `--reconcile`, the `-v` traceback, `require_plugin`, progress bars.
  `Context.message_console`; `display_utils.progress(ctx)`.
- [x] `BaseCommand.emit()` / `not_found()`: 33 + 7 sites (-138 lines). Rich not-found messages
  move to stderr.
- [x] `accounting/commands.py` (2,193 lines) splits into `comp_ingest.py`, `disk_ingest.py`
  and `quota_reconcile.py` mixins; a pure move, checked line by line.
- [x] `core/options.py`: `verbose_option` (subcommand `-v` now also sets INFO logging),
  `provisioning_option`; admin `project` regains `-f` / `-p`.
- [x] Display lifts: `issues_table`, `styled`, `stamp` (11 sites), `BYTES_PER_TIB` (10).
- [x] Exit codes follow jobhist's table. Usage errors exit 2 on stderr via `usage_error` (49
  sites exited 1 on stdout). Empty `allocations` exits 1 like `accounting`. Accounting's literal
  ints are now the named constants.
- [x] Dead: `--archive`, `process_result`, `usage_tib`, an ORM branch, `if verbose: pass`, the
  CLI `_iso`, `Project`'s commented-out relationship; `resolve_user` public. `ruff --select F
  src/cli` is clean.
- [x] Docs: the CLI README matches the tree. The `ExporterRegistry` claim is corrected here and
  in CLAUDE.md. The quota-reconcile docstring was wrong about its flags. Six module docstrings
  are now within budget.

**Tried and dropped:**
- Folding the comp and disk epoch checks, and the two plugin+session opens. They differ in
  constants, messages and loop shape, so a shared helper saves ~10 lines and changes error
  wording.
- `user_line` as a shared helper: the project listing's row has a different shape, so it stays
  local to `user/display.py`.

**Re-timed after deploy** (conda env, prod `sam-sql`, best of 3, warm, 2026-10-09; Derecho cold import 3.8 s):

| | before | Casper | Derecho |
|---|---|---|---|
| `user benkirk --list-projects` | 110 stmts (test DB) | 1.08 s, 10 stmts | 1.47 s, 10 |
| `project SCSG0001` | 1.9 s, 158 stmts | 2.02 s, **143** | 2.46 s, 143 |
| `--help` | 0.57 s | 0.66 s | 0.94 s |

`project <code>` did not move. On HPC hosts, `NCAR_HOST` turns the provisioning check on, and
`check_project_provisioning` reads `project.users`, the same per-member walk. The parity capture
ran with provisioning off, so it never exercised this path.

- [x] Follow-up PR: `Project.users` / `account_linked_users` load their `User`s in one `IN` query
  behind `_member_ids()` (the one membership rule). `get_user_count` / `has_user` become id-set
  checks.
  - Equal to the old walk on 600 projects, on both backends.
  - Parity capture, provisioning on and off, both backends: 0 differences.
  - `project.users` on the 187-member project goes 62 → 15 statements (perf baseline
    `project_users`). `project SCSG0001` with provisioning on goes 142 → 42.
  - **Dev lane, 2026-10-09** (#779 + #780 image `samuel-staging-7b8d9070b57e`, prod public read-only
    layer, provisioning on, best of 3):
    - `project SCSG0001` went from 143 statements / 0.86 s DB to **43 / 0.31 s** (Casper 1.69 s,
      Derecho 2.11 s).
    - `user --list-projects` went from 10 to 11.
    - Inside the SIF, wall time is import-bound: `import cli` takes 1.0 s on Casper and 1.3 s on
      Derecho, because the image ships no `.pyc` (the held SIF follow-on).

**Follow-ons:**

- [x] The SIF bytecode (`compileall` in the `base` stage, every image), in #782 with the layered
  lane env. It is real but small: the SIF loads 157 `src` modules from `.pyc` and compiles none,
  and that saves 0.1-0.2 s. #782's local A/B (1.60 → 0.51 s) was wrong: `-X pycache_prefix`
  hid the libraries' bytecode as well as `src`'s.
- **The SIF path, start to now** (`project SCSG0001`, same wrapper, prod public layer, provisioning
  on, 2026-10-09):

  | image | Casper | Derecho |
  |---|---|---|
  | prod lane, `main` @ `581c42f0` (143 stmts, no `.pyc`) | 3.0 s | 3.8 s |
  | dev lane, #779 + #780 (`bdfa0c41`, 43 stmts) | 2.40 s | 2.89 s |
  | dev lane, + #782 bytecode (`ca101e8a`) | **2.33 s** | **2.70 s** |

  Medians of 5 (the 3.0 / 3.8 s row: 1–3 runs). That is −22% on Casper and −29% on Derecho, nearly
  all from #779's statement count. `--help` is 1.38 / 1.68 s. The k8s `import cli.cmds.admin` went
  1.00 → 0.95 s.
- **Where Casper's 2.33 s goes:** apptainer start ~0.2 s, imports ~0.8 s, the rest is the query.
  Import costs (cumulative, overlapping):
  - `cli.core.context` 281 ms, mostly `sqlalchemy.orm`, which any query needs;
  - numpy 176 ms, loaded only because `system_status/__init__` imports its queries eagerly
    (`SOURCE_KINDS`);
  - `cli.user.commands` 170 ms;
  - `cli.contracts.commands` 111 ms (`requests`).
- [ ] **Tabled (Ben, 2026-10-09):** lazy subcommands (a Click `LazyGroup`) and no numpy for
  `SOURCE_KINDS`, worth an estimated 0.3-0.45 s per run on every path, including conda. Revisit if
  users report start time once the module points at the lanes (plan step 5).
- **Side-by-side for step 5** (2026-10-09 20:40, both on `main` @ `c020b188`, as benkirk, medians of 5):

  | | conda, as found | conda + `.pyc` | lane (SIF) |
  |---|---|---|---|
  | Casper `--help` / import / `project SCSG0001` | 0.68 / 0.68 / 1.56 s | **0.57 / 0.55 / 1.33 s** | 1.43 / 1.38 / 2.32 s |
  | Derecho, same | 0.98 / 0.96 / 2.00 s | **0.80 / 0.80 / 1.72 s** | 1.77 / 1.69 / 2.73 s |

  - "As found": the conda env runs Python 3.15, but the checkout's `__pycache__` held only 3.13 and
    3.14 bytecode. Only csgteam can write there, and csgteam's cron moved to the lanes, so every
    user compiled all 157 `src` modules on every run. `compileall` as csgteam fixed it. It goes
    stale again for each module a `git pull` changes, until csgteam recompiles.
  - The lane is ~1 s slower. The container start is ~0.2 s; the rest is imports, ~2.2x slower
    from the SIF for the same modules (`sqlalchemy.orm` 273 vs 118 ms, numpy 166 vs 27 ms).
    That points at reading files from the image (apptainer 1.4, unprivileged), not at our code.
    Not chased.

**Open:**

- [ ] `sam.fmt` bypasses in `accounting/display.py` (`:.1f`, `:.4f`, `_fmt_factor`, `str(date)`),
  hand-built plurals, and `'N/A'` ×14 vs `—`. These change Rich output; Ben chose ledger only.
- [ ] Date parsing seven ways and duration parsing three ways; `--last 7d` means today−6…today in
  accounting and now−7d in xras. Ledger only, for the same reason.
- [ ] `xras/commands.py`'s recheck imports `webapp` (waits with the XRAS work).
- [ ] `rbac --grant/--revoke/--seed` and `accounting --comp` / `--reconcile-quotas` have no
  `json_unsupported_for_writes` guard; the last two print Rich text to stdout under `--format json`.
- [ ] `get_user_count` keeps `active_account_users`' rule, which has no `start_date` guard
  (sweep 19's open item); fix both together.
- [ ] `tests/unit/queries/test_contract_audit.py::TestUrlMissing` errors under xdist (a
  whitespace-only parametrize id) and passes serially.

**Growth rule:** a **Round trips** heuristic in § 4 of the skill: on a surface that runs far
from its database, count statements per command before reading code.

## 21. 2026-10-10: area sweep, the HEUV port (#786) and what it touched

**Mode:** area, the `heuv-api` branch against the whole tree, base `origin/staging` (`bd428a14`).
Picks landed as commits on #786 itself, each with its own proof.

**Why:** a fourth `/api/protected` surface and a second legacy status calculator were about to
be written; the port also read the kernel, the disk loader and the group directory from a new
angle, and parity against prod turned up a SAMuel bug.

**Done, on #786:**

- [x] `webapp/api/protected.py`: the `/api/protected` envelope, Realm 401 and handlers, lifted
  out of ldapsync (its 44 API tests unchanged); HEUV uses it.
- [x] `sam/queries/account_status.py`: legacy's status precedence and threshold math, lifted out
  of fstree (`get_fstree_data` byte-identical for every resource); one `prorate_divisor` (legacy's
  day count) for fstree, the rolling windows and HEUV (Ben, Q1).
- [x] `role_keys(monkeypatch, {user: [roles]})`: one helper behind `xras_keys` and `ldapsync_keys`.
- [x] `group_populator(username=)`: one user's groups without building the directory
  (~245 -> ~19 ms; the directory and 192 users' answers byte-identical).
- [x] `_load_disk_snapshot_by_account`: the stale-row fallback now uses the resource's latest
  scan date (prod NCIS0001 2,527 -> 1,397 TB, legacy's and `df`'s figure).
- [x] `utils/parity/clients.py`: three tolerance idioms -> one `allow=` tuple; `--api heuv` with a
  pacer for the shared limiter bucket.
- [x] Pre-merge review (`bf7dcdc3`, `e53b2bb7`, `cfa6af4e`): the ingest registers a scan date
  not current until its rows are written, and the loader's fallback skips such a date (accounts
  read 0 mid-ingest); four parent-cascade tests (a parent account with no allocations is No
  Account, legacy-exact); one `==` idiom on `_ci` columns, the contract in `sam/sqlcompat.py`.
- [x] fstree's threshold divisor moved 363 -> 364 days with Q1; noted for its consumers in
  `docs/apis/SYSTEMS_INTEGRATION_APIs.md` next to the formula.

**Open:**

- [ ] Two membership-window spellings: inclusive `>=` (`DateRangeMixin`, `unended`, fstree SQL)
  vs exclusive `>` (`directory_access.py`, `queries/ldapsync.py`, `accounting/accounts.py`).
- [ ] `has_active_allocations` vs `Allocation.is_active` re-spell one rule; zero-caller helpers in
  `queries/allocations.py` (`get_active_allocation`, `get_latest_allocation_for_project`),
  `queries/projects.py` and `queries/users.py`; `search_projects_by_code_or_title` has no ORDER BY.
- [ ] Wallclock admin edits never invalidate `api/v1/wallclock_exemption.py`'s caches.
- [ ] `register_error_handlers` discards a 404's text.
- [ ] Parity: `comparators.py` passes `pct=0.05` to `within_tolerance`, which means 0.05%.
- [x] The API-key limiter keys on `ip:`, which was one shared bucket while client IPs were lost
  at the ingress (to 2026-11-19). Closed 2026-11-26: each caller host has its own bucket. Keying
  on the unverified key name was rejected as a lockout lever (`RATE_LIMITING.md`).
- [ ] SAMuel's allocation editor records end-date edits as ADJUSTMENT; legacy's replay applies
  dates only on EXTENSION (shows on legacy surfaces until each cutover).
- [ ] Legacy rules HEUV reproduces, for Ben's follow-on plan: the parent cascade (a child reports
  No Account), deleted allocations in the usage tree, the 364-day divisor and 31-day window.
- [ ] A disk file mixing dates keeps each row's own date; an account dated before its resource's
  newest scan reads as gone. Not seen (Campaign_Store scans are weekly, single-date).

## 22. 2026-10-11: area sweep, `templates` + `css`, Allocations > XRAS (cards and dialogs)

**Mode:** area, the XRAS page and its 23 dialogs, from entry 5's and entry 9's open items. Branch
`xras-ui-sweep` off `origin/staging` (`c25a7cb8`). The Python XRAS census (entry 12) stays deferred
until `XRAS_SUBMISSION.md` lands (Ben, 2026-10-11: "lay an aesthetic foundation"); route code moved
only for a bug, a dead key, the window count and the sort.

**Design stance:** one XRAS state language, inside the brand stance of entries 5 and 14 (no new hue,
no new type). A state is a quiet `state-tag`; color is kept for what needs a person (`attention`)
or went wrong (`alarm`); an action type is a word. One small badge size across the page and its
dialog (Ben). The deliberate move is in the request dialog: the amount is its own editor.

**Proof rig (untracked, `utils/profiling/xras_ui/`):** XRAS data is live-read and the local action
log is empty, so `serve.sh` + `serve.py` run a worktree with a fake XRAS client (outbound to anything
but localhost raises), the card queries patched to test-shaped rows, and the sweep snapshot and
Feed B published to its own Redis DB. Base on 5053, branch on 5052, identical fixtures; no SAM DB
writes. `recipes.json` (21 page, card and dialog recipes), `shoot.sh`, `pair.py` (labeled before |
after), `pin_check.py` (footer pinned, body scrolls), `edit_check.py` (the inline editor).
Milestones: M0 base, M2 cards (sent to Ben), M5 final.

**Dialog natural height**, M0 -> M5 (px, light; a phone dialog is fullscreen, so only the ones
taller than the screen move there):

| dialog | 1440px | 390px |
|---|---|---|
| request, three stages | 1825 -> 1414 | 2281 -> 1832 |
| request, submitted | 1715 -> 1313 | 2110 -> 1622 |
| request, incomplete | 1523 -> 1180 | 1886 -> 1425 |
| push readiness | 677 -> 414 | fullscreen |
| merge | 780 -> 704 | 1174 -> 954 |
| action details | 623 -> 538 | fullscreen |
| withdraw | 502 -> 465 | fullscreen |
| notify | 924 -> 959 | 1050 -> 1079 |
| opportunity / XRAS user / history | 257 / 373 / 291 -> 310 / 421 / 313 | fullscreen |

The three that grew gained a real footer row (Done, or Back and Save) where there was none or an
in-body button.

**Done, in PR #796**, one commit per card or dialog group (the plan said per finding; a
finding spanned every card, so a commit per surface kept each one testable):

- [x] Page: the two halves are collapsible section headings, not cards around the pane cards; the
  log reloads on `refreshXrasTab` through `hx-trigger` (a `dashboard-init.js` listener went). XRAS
  styles move to `static/css/xras.css`.
- [x] `fragments/xras_bits.html`: `tag` / `attention` / `alarm`, `type_label`, `verdict` (one
  table with the chips; "Would succeed", was "would land", in the chips, toasts and `sam-admin
  xras`), `identity_tag`, `request_link` (the third request-opener idiom goes), `queue_badges`,
  `queue_switch`, `swept_stamp`, `empty_state`, `unblock_strip`, and the dialog set below.
- [x] The four cards on the column vocabulary: 34 inline styles, `width:99%` x3 and `50%/50%` go;
  one `.cell-truncate` slack column each (two had none and no `title=`: **bug**, Person and Project
  lead); `drill_toggle` chevrons; `group_count` + `.cell-child`; `.row-inactive` for a dismissed
  row; `pane_toolbar` for the bulk buttons; muted empty states (copy pinned, unchanged).
- [x] Remediations: the switch is "Everything in the window (N)" (was "Show everything (N
  swept)", but `show_all` applies the window; the route counts `in_window_total`); the three
  data-fix strips are one macro.
- [x] The log: quiet tags for `processed` / `received`, hue for `failed` / `manual` / `unmapped`
  (`status_badge(quiet=)`, additive); identifiers at body weight (Ben: "lots of colors").
- [x] Activation card sorts by Project and Received, like the other three cards.
- [x] Dead: two context keys on two routes, `_WINDOW_TARGET`, the `audit-table` class (5 logs).
- [x] **XRAS gets its own dialog** (`modal_scaffold(scrollable=, footer_id=)`): the body is the
  `.modal-body` and a sibling footer slot is filled out of band; `modals.js` clears it on each body
  swap; `.modal-footer:empty` hides it. Bare-string route responses keep a padded body. The audit
  modal stays on the page for the Accounts-queue reason forms (admin fragments). Closes entry 9's
  footer and static-body-shell items for XRAS.
- [x] Request dialog (Ben: "the pencil edits ... a crisp design"): the figure is the control,
  swapped for a small input with Save / Cancel / "with a comment…" (Enter, Esc), posting to the
  existing route with the cell's comment so a save never clears it; one lock on the Approved
  header; Remove trails each line; dates: the range is its editor. Worded consequential verbs are
  footer buttons with an icon (Ben), smaller than the house two-button footer. Closes entry 5's
  `xras_request_detail.html` item.
- [x] Every dialog: `dialog_title` (house `modal_title` + quiet meta); facts in `.modal-facts` /
  `.project-stats-box`; `outcome` for a result; the writes-off fact once from one constant;
  `form_footer` (Back quiet, the bare verb, `form=`); `xras_modal_shell.html` retired.
  **Bug, a11y:** the override reason boxes had placeholders and no label.
- [x] **Bug:** notify, dismiss and comment answered a missing project with a 404 into the open
  dialog, which htmx does not swap; now `htmx_modal_not_found` (200).
- [x] **Bug (visual):** a disabled `.btn-row` drew Bootstrap's disabled border (an outlined box on
  every writes-off icon editor); it dims, borderless.
- [x] Growth rule: the modal-alerts detector recognizes `dialog_title(` (fixture test).
  `MODAL_ALERTS` 33 -> 17; XRAS holds 2 (Add action's warning, Notify's inactive project).
- [x] `/dev/gallery` "XRAS state language" section, live (loads xras.css and xras.js).
- [x] Pulled forward from the Submission-bound list (Ben: "a better exemplar for the later work"):
  `_dialog_message` replaces the Python-built alert strings (one interpolated the flash unescaped),
  `_not_found` is the one "not found" (was three idioms), `_back_to_detail` the eleven back links.
- [x] Compact matrix figures carry their exact value in a tooltip (tap, hover or focus; Ben).
- [x] **Bug:** a footer button's own request (Back from a form) left the dialog's title and footer
  stale, `htmx:oobErrorNoTarget` because the footer was cleared before the OOB swap; `modals.js`
  now marks the slot stale before the swap and clears it only if no OOB footer replaced it.
- [x] **Bug (review):** `data-confirm-ok` (5 in base, carried into the new macros) is not an
  attribute the confirm dialog reads, so those confirms said "Confirm"; now `data-confirm-label`.
  Growth rule: `test_confirm_attributes.py` derives the read set from the two JS readers and
  fails on any other `data-confirm-*` a template writes.

**Deviations from the NCAR brand / Unity:** the XRAS footer's buttons are 0.8125rem (the house
`.modal-footer .btn` is 1rem, sized for two buttons); `.xras-section .badge` one size page-wide.

**Tried and dropped:**
- A negative-margin "flush" footer inside the borrowed modal body (Ben: a hack); the footer slot
  replaced it.
- Child rows for the activation drawer's deliveries and the Pending Users drawer's actions: each
  lists a different entity in its own columns, so it stays a drawer (now a list / a small table).
- `user_link` for the Pending Users usernames: only the rare Reactivation row links, so it must
  not inherit the cell color; the `btn-entity` button stays.
- Pending Users' Queue column on `account_request_bits.status_line`: that macro takes the admin
  card's view object (tickets, digest stamp); the colors are aligned instead.

**Open from this sweep:**

- [x] Smoke on samuel-dev against XRAS dev (`sha-a17340d`, NCAR4086 + NCAR4081, each value
  restored): page and cards, dialog, inline amount (save, Esc, "with a comment" + Back), title,
  comments, Re-check, not-found, compact-figure tooltip (NCAR4052), footer pinned on a phone; no
  console errors at desktop-light or phone-dark. Every write is a `verified` row in
  `xras_remediation_event` under the operator. Found the Back footer bug above.
- [ ] Dates write on NCAR4081: XRAS dev refused `allocationDateId=240823 not found in
  actionId=371320` (404), although its own read lists that date on that action. The pairing and
  handler predate this sweep; the refusal rendered inline. An XRAS-side question, not a UI one.
- [x] The small badge size could go app-wide (Ben liked it): sweep 35.
- [ ] Still Submission-bound: entry 12's list, and flash -> `showToast` for the editors' success.
- [ ] The XRAS log's facet chips and filter panel are page-tier while the cards are card-tier;
  the log has no `facet_clear_all` (its form also carries the age and request fields).
- [ ] The person sheet (`xras_person_detail`) breaks a long hyphenated email mid-word in a narrow
  column (the XRAS user dialog at lg).

## 23. 2026-10-12: area sweep, the Accounts queue and XRAS Pending Users

**Mode:** area, planning input for one feature (the two lists of people who need an account
for XRAS work), base `origin/staging` (`726a0e0c`), branch `account-queue-parity`. Refactor
commits first, then the feature, in one PR.

**Why:** the feature would have made a third copy of the action-date fallback, a sixth
"which codes are projects" lookup, a second spelling of the `projcode_result`/`request_number`
pair, a fifth worklist pipeline and a third username lookup, and relabeled two group
renderers (the digest regrouped in Jinja). The two cards also hand-copied the queue buttons.

**Done, on `account-queue-parity`:**

- [x] `report_entry_date` / `report_activity_date` / `pending_in_window` in
  `sam/queries/xras_accounts.py` (from preflight, xras_requests and the webapp's `_submitted_since`).
- [x] `project_ids_by_code` / `project_codes` in `sam/queries/projects.py` (five sites);
  `project_ids_for_actions` in `sam/queries/xras_actions.py` reads `_PROJCODE_COLUMNS`.
- [x] `assemble_worklist`: the card, the CLI and the identity strip; the CLI now windows Feed B.
- [x] `users_by_username_ci`, `requests_by_xras_username`, `AccountRequest.xras_key`.
- [x] `PURPOSE_*` / `PURPOSE_LABELS`, `ORIGIN_LABELS` beside their constants.
- [x] `group_by_event` returns kind/label/key; the digest loops `sections`.
- [x] `queue_actions` / `queue_state` macros on both cards; the Accounts card on the table
  conventions, now covered by `test_admin_table_conventions` with rows.

**Open:**

- [ ] `_shared` `ORIGIN_PLACEHOLDER/KNOWN/MERGEABLE` is an identity bucket; rename `IDENTITY_*`.
- [ ] Bare `'reports'` / `'action_log'` literals beside `SOURCE_*` (sweep, card, CLI display).
- [ ] The XRAS Needs column hard-codes `_ACCOUNT_REMEDY_LABELS`' words.
- [x] "Project Invitations" also headed XRAS rows once their project existed: they are now
  one "XRAS Fulfillment" group (Ben, 2026-10-12).
- [ ] Accounts card child rows have no `.cell-child`; its Note cell keeps an inline `pre-wrap`.
- [ ] `_account_cells.html` (the mail env) keeps its own queue-state wording.
- [ ] `merged_away_usernames` filters Feed A only; Feed B is fresh from XRAS, so moot unless
  a snapshot outlives a merge.

## 24. 2026-10-12: area sweep, XRAS request documents

**Mode:** area, planning input for one feature (PI documents on XRAS requests), base
`origin/staging` (`d5d23e32`), branch `xras-request-documents`. Picks landed as commits on
the feature branch.

**Done, on `xras-request-documents`:**

- [x] `documents_from_action` in `sam/queries/xras_requests.py`: one reader for the modal
  and the card count; the count spans the family (`request_index_entry(family=)`).
- [x] `xras_bits.icon_count`: the re-check count in `xras_table.html` and the card's
  paperclip; its title through `fmt_plural`.
- [x] `XrasApiConfig.interactive()` replaces `_read_client`'s hand-rolled `replace`.
- [x] `_XrasTransport._send_get` under `_get` and the new capped `_get_bytes`.
- [x] Grants table on the table conventions beside the Documents table.

**Open:**

- [x] `remediation.py`'s validate path builds `XrasAdminClient` on `interactive()` (review,
  2026-10-12).
- [x] `webapp/utils/downloads.py`: `file_response` (the CSV and xlsx exports, names quoted by
  `send_file`) and `document_response` (the proxy's sniff, disposition and `no-store`); one
  `.preview-frame` in `components.css` for the mail previews and the PDF (review, 2026-10-12).
- [ ] `db_browser`'s `_no_store` and `file_response(no_store=)` are the two `private, no-store`
  writers; the XRAS user modal (PII) sets none.
- [x] Chrome's PDF viewer renders the inline PDF under the app CSP (`object-src 'none'` on
  the response); verified on samuel-dev 2026-10-12, no per-route CSP needed.
- [x] In-modal preview (`xras_document_preview`, an unsandboxed same-origin iframe in the
  dialog body): renders, Back, new tab, Download and the phone-width hide verified in Chrome
  on samuel-dev 2026-10-12.

## 25. 2026-10-13: area sweep, the XRAS sweep's windows and cadence (ticket groundwork)

**Mode:** area, a stress test of one plan, base `origin/staging` (`172a5651`), branch
`xras-sweep-open-ended-window`. The 04:00 full pass had filed ten Accounts-queue rows
from deleted and 2015-2018 requests, because `overlaps_window` read a missing `endDate`
as open. The plan fixed that, read the newest `status=Approved` on light runs (`active=true`
omits not-yet-pushed requests) and moved the sweep to quarter-hours in business hours, as
groundwork for one NUSD ticket per approved request (`XRAS_REQUEST_TICKETS.md`).

**Done, on `xras-sweep-open-ended-window`:**

- [x] `live_pending_numbers` in `sam/queries/xras_requests.py`: one pending set for the
  sweep's count and the Remediations index, neither counting deleted requests.
- [x] `live_lines`: the index build, the post-write refresh (which could patch a deleted
  request back onto the card) and the re-check (which judged the primary line alone) read
  live lines; `iter_candidate_actions` skips a deleted request.
- [x] Light runs dedup payloads by `requestId` (the two passes overlap).
- [x] Opportunity discovery stays on the windowed list. Tried and dropped: reading the
  whole enumeration surfaced 17 historical opportunities on samuel-dev and the run wrote
  16 map rows, a write the sweep never made before (2026-10-13).
- [x] "Hourly" prose across the sweep, cache, config, templates, values.yaml,
  cirrus_watch.sh and the watch skills.
- [x] Light runs record `detail['window_days']` too (review F1): the window applies in
  both modes, and the card had read "0d lookback" on every light snapshot.

**Open:**

- [ ] One recency helper (finding 2): `pending_in_window`, `remediation._in_window`,
  `overlaps_window`'s open-ended branch and `_waiting_since` each decide "how recent"
  their own way; `_waiting_since` never reads `entry_date`.
- [x] `live_pending_numbers` reads a pushed request as pending until XRAS rewrites its
  `requestNumber` (hours to weeks); consult `xras_action_log` (`XRAS_REQUEST_TICKETS.md` § 7).
  Done in sweep 26.
- [ ] `waiting_days` (two meanings) and `activity_date` (entryDate vs updateDate) naming.
- [ ] `is_pending_work` silently depends on the 120-day preflight lookback.
- [ ] Ticket-side comments say the refresh is hourly; it runs every 15 minutes.
- [ ] Open sweep rows for a request that drops out never close (dismissed by hand on
  2026-10-13).

## 26. 2026-10-13: area sweep, XRAS request identity (requestNumber vs requestId)

**Mode:** area, a census of one concept ahead of a plan, base `origin/staging` (`1526d856`),
branch `xras-closed-loop`. SAM was about to rename XRAS requests (`NCAR####` -> projcode,
`XRAS_CLOSED_LOOP.md`). Ben asked whether everything keyed on the request number had to be
re-keyed on `requestId` first.

**Finding:** no structural re-key. XRAS's own model is "family = number"
(`reports/request_numbers/<n>` is the only family read), so the Remediations card's 25
`<path:request_number>` routes stay number-keyed. They fail closed: every write re-resolves
the id live. The history tables (`xras_action_log`, `xras_remediation_event`) carry both
keys. The sweep's pending set, preflights and worklist rebuild from live data each run.
Three things broke under a rename, and each is fixed where SAM knows both numbers:

**Done, on `xras-closed-loop`:**

- [x] Post-write checks read by number, so a rename always read unverified:
  `get_request_by_id` (`reports/requests/<rid>`) and a verb verified by id.
- [x] The card index is rebuilt only at the 04:00 full slot, and a refresh by the old number
  dropped the row: the rename patches the old-keyed row with the new number's entry.
- [x] `XrasRequestOverride` is keyed on the number, so an `ignore_contract` waiver went
  silent after a rename: `XrasRequestOverride.rekey`.
- [x] Sweep 25's `live_pending_numbers` item.

**Open:**

- [ ] A rename SAM does not see (a hand rename in the admin app) still leaves the override
  and the card row behind. Whether that path is still used is the admin-app side quest
  (`XRAS_CLOSED_LOOP.md` § 3.4).
- [ ] `delete_request`'s verify reads by number: a rename between the write and its re-read
  reads as a verified delete. Move it to the by-id read.
- [ ] Review of #819 (2026-10-13): `resolve_project` runs up to three times per post
  (`select_service`, `dispatch_action`, the route's 422 label), one derivation with three
  consumers; the `xras_rename` task retries a refused candidate hourly for 14 days, an audit
  row each hour (skip on a newest `rejected` event, if one is ever seen); `already_renamed`
  moves the overrides but not the card row.
- [ ] `tests/api/test_xras_access.py` posts one fixed `actionId` from 14 tests while the route
  commits outside the savepoint, so two xdist workers can refuse each other as duplicates
  (the "11 failures as one selection"). `TestRenameAfterReply` mints ids via `next_seq`
  (`9539b336`); the rest of the file should follow.

## 27. 2026-10-14: area sweep, XRAS soft-deleted records

**Mode:** area, one concept, base `origin/staging` (`50bda35a`), branch
`xras-primary-line-deleted`, PR #823. Started from review finding F6 on #822 (`primary_line` did
not skip soft-deleted lines). Read every place SAM walks an XRAS family, line or `actions[]`, and
whether it filters `isDeleted` at both levels.

**Finding:** lines were filtered almost everywhere (`live_lines`); actions almost nowhere, and
the rule had no helper. Measured on XRAS-dev (`XRAS_DEV_PROBES.md` § 6.2; probe action 372892): XRAS
accepts resource, comment and date writes to a soft-deleted action, validates and submits it,
and the admin app then 404s it. So SAM is the only guard.

**Done, PR #823:**

- [x] F6: `primary_line` ranks live lines by live actions; an all-deleted family still answers.
- [x] Finding 1: `live_actions(line)` in `sam.queries.xras_accounts`, used by
  `actions_from_payload` (the card stopped offering Resubmit on an aborted action),
  `primary_line`, `report_activity_date`, `_report_action_type` and preflight.
- [x] Finding 2: `_live_action` and `_editor_target(request_number, action_id)` refuse a write to
  a deleted action before XRAS; the detail modal draws no editor on one.
- [x] Finding 3: the withdraw modal's action count is live actions only.

**Checked, no change:** the sweep's window and accounts feed (`overlaps_window` drops deleted
requests before any `account_request`), the index and remediation ops (`live_lines`), the rename
task's sibling pass, `_find_document`, and the verify-by-id reads (`admin_client._actions`,
`comments.find_action`), which must see deleted actions to verify a delete.

**Tried and dropped:** a `HELPER_BYPASS` pattern for raw `actions[]` walks. Most remaining walks
are legitimate (by-id verifies, SAM-built rows), so it would ratchet noise.

**Open:**

- [ ] Finding 4, deferred on #823: `request_family` (the request modal's family tree and
  `sam-admin xras --family`) shows deleted lines unmarked and, after finding 1, drops deleted
  actions; a history view could show both with a muted "deleted" tag.
- [ ] Finding 5: `rename_plan` (`sam/manage/xras_remediation.py`) reads a line by id without
  checking `isDeleted`; a processed New whose line was later deleted would be renamed. Unseen.
- [ ] `xras_action_form.html`: the resubmit copy says a resubmit lands "Under Review"; XRAS-dev
  lands `Submitted` (`XRAS_DEV_PROBES.md` § 6.1); say "Submitted or Under Review".
- [ ] Documents on a deleted action stay listed: `_family_documents` and `_find_document` filter
  lines, not actions, while each action's `document_count` now counts live actions only, so the
  two can disagree on a request with an aborted upload. Kept on purpose (the file is real);
  cosmetic.
- [ ] An action both submitted and deleted (the § 6.2 end state) cannot be withdrawn from SAM
  any more, since the withdraw modal refuses deleted actions; the admin app 404s it, so it
  blocks nothing. If one appears in production, clear it through the API as the PI:
  `DELETE /v1/requests/<rid>/actions/<aid>/submit` under `submit`, as the probe was cleaned up.

## 28. 2026-10-15: area sweep, the quota reconcile's output and fileset ownership

**Mode:** area, one command, base `origin/staging` (`034fff4a`) via `acct-quota-columns` (#836),
branch `acct-quota-reconcile`. Started from Ben's question while wiring hdig's new quota columns
into `sam-admin accounting --reconcile-quotas`: why does this command have no JSON?

**Findings and done** (one commit each on the branch):

- [x] S1, drift: the reconcile classified into tuples of `QuotaEntry` and called the rich
  display directly, against `src/cli/README.md` principles 2-3. It now builds one
  `quota_reconcile` dict that the display, the writes and `--format json` all read. JSON with
  a write flag is refused. Rich output byte-identical on the real `cs_usage.json`.
- [x] S3, consolidate: two rules decided which project owns a fileset (the ingest's path, label,
  sibling chain; the reconcile's name, then path). One `FilesetResolver`
  (`src/cli/accounting/fileset_resolver.py`) now serves both. Ingest dry runs byte-identical on six
  real acct files; the reconcile moved no row on real data.
- [x] S2, gap: the reconcile walked allocations, so a fileset whose project has no active
  allocation appeared nowhere: 148 of 683 Campaign_Store quota filesets, about 4 PiB. New
  categories `quota_after_expiry` (end date and days since), `quota_without_allocation`,
  `unlinked_directory` and `known_unowned`, all report-only.

**Tried and dropped:** merging the two `_KIB` constants and the two resource-keyed reader
registries. Small, and tests patch the registries.

**Open:**

- [ ] The ingest skips `/gpfs/csfs1/ral/nral0041` (about 11 TiB) as known unowned, because its
  unix group is `root`. The reconcile now falls back to the fileset name; the ingest does not,
  so NRAL0041 is not charged for it. Changing that changes charges: Ben's call. When made,
  move the fallback from the reconcile's call site into `FilesetResolver` behind a flag, so
  the two callers cannot drift again (review F2 on #838).
- [ ] acct reports list only filesets holding data, so from acct an allocation on an empty
  fileset reads `allocation_without_quota` (149 on 2026-10-14). Ask hdig for one zero-usage
  `total` row per empty fileset.
- [ ] The rich titles still say Mismatched, Orphaned and Unmapped while JSON says
  `quota_mismatch`, `allocation_without_quota` and `no_project`.

## 29. 2026-10-16: area sweep, the directory client (PR #841, from the air)

**Mode:** area, one PR read as one design: the directory client's groups, panels, CLI views
and nightly report, built that morning in seven commits on `directory-client` (base
`origin/staging` `78742660`). Ben asked for the sweep before his own review of the PR, with
"anything that's not a pedantic nit" landed on the same branch.

**Findings and done** (one commit each, `4c1ad359`..`b098173c`):

- [x] S1, round trips: the project view loaded the lead and the admin `User` objects to read
  two upids, 11 of its 20 statements (their selectin collections). One id-to-upid query, and
  the panel hands the project or group it holds to `snapshot_from_group`. Pinned at <= 8.
- [x] S2, consolidate: `GroupSnapshot` was assembled four ways; the adhoc panel path resolved
  upids itself while the sweep used the sync's `groups()`. `groups(session, group_id=)` is
  scoped like `project_groups(project_id=)` and `group_snapshot_from_row` serves every site.
- [x] S3, test: `UCARDirectory.records` and its paged helpers, the nightly task's real path,
  were proven only by live runs. `FakeConnection` (now in the factories, answering
  `paged_search`) pins paging, the limit, the person join and the inverted managers search.
- [x] S4, lift: `_apply_active_transition` and `_state_prov_id` imported across modules are
  public names in `sam.manage.ldapsync`.
- [x] S5, lift + delete: one record-load prelude in `directory_panel.py` (was four), one
  reader accessor shared with the routes, two dead names gone.
- [x] S6, consolidate: one `_apply` body for the three Apply POSTs.
- [x] S7, legibility: `directory_state` macro for the unconfigured / unreadable / absent
  states in both shapes (alerts inline, facts rows in the dialogs), was four copies.
- [x] S8, consolidate: the group panel's report-only note authored once (`REPORT_NOTES`).
- [x] S9, lift: `directory_unreadable` / `directory_drift` into `cli/core/display_utils.py`.
- [x] S10, lift + bypass: `refuse_json_write` for the write-under-JSON envelope (five sites);
  `HELPER_BYPASS` learns the literal.
- [x] S11, prose: the two plans say `sam-admin directory report` and the landed group panels.
- [x] S12 (with S3): the fake reader's kind-to-store map once.

**Tried and dropped:** nothing; every finding was cheap enough to land.

**Open:**

- [ ] A generic `DirectoryReader.read(kind, key)` would remove the per-kind `reads` dict in
  `reconcile_from_directory`; the sweep's own kind tables are SAM-side and stay.
- [ ] `_flag` is defined in both `compare.py` (a bool to text) and `ucar.py` (an attribute to
  bool); different jobs under one name.
- [ ] The inline `style=""` attributes the inventory lists on `user_card.html` and
  `group_card.html` predate the PR and sit outside its sections.

## 30. 2026-10-23: window sweep, the XRAS validate-only lookups (after #861)

**Mode:** window, PR #861 read with the production watch beside it. End commit
`origin/staging` `bfb58fd8`. On prod, after #861, `xras_pending_fragment` fell from 685 to
7-27 statements, but `xras_accounts_fragment` (Pending Users) only fell from 367 to 275 /
2.2 s. The cause was not lazy relationships. `records_from_action_log(validate=True)` runs
`dispatch_action(validate_only=True)` per action, and handler code written for one post
re-read the same keyed rows each time; a keyed `.filter(...).first()` never hits the
identity map. #861's perf test seeded only Extensions and so never measured the New path.

**Findings and done** (one commit each, PR on `xras-validate-lookups`):

- [x] V1, consolidate + round trips: `sam/xras/lookups.py` (`batch_lookups`, `cached`,
  `seed`, `find_project`), open only on the validate-only path. It replaces
  `_found_once`, which could not keep a miss, and every New is a distinct miss. It now
  covers the resource key, opportunity map, allocation-type pair, area of interest,
  request overrides, the roster's users and the projcode. Live posts open no memo.
- [x] V2, round trips: the worklist parses first, then validates inside one memo seeded
  from one batched query each (projects, overrides, users via `users_by_username_ci`).
  Misses are seeded only when every found row maps back to a wanted key.
  10 / 50 / 97 actions: 103 / 463 / 1310 -> 23 / 23 / 139 statements. Verdicts hash
  identically on MySQL and Postgres.
- [x] V3, ratchet: `test_xras_worklist_preflight_is_flat_in_projects` seeds News and asserts
  50 actions cost at most 5 more than 10; baseline 140 -> 30 (measured 23).

**Tried and dropped:** nothing.

**Open:**

- [ ] `sam/xras/preflight.py` (the sweep's push-readiness loop over Feed B) gets the
  one-action memo but not a cross-action one. It runs on the sweep's session under a
  SAVEPOINT with an opportunity-mapping write pending, so a batch memo there needs care.
- [ ] The 97-action remainder is per distinct key or per resolvable PI: the mnemonic by
  institution (`best_institution`, `MnemonicCode.build_lookup`) and the per-grant
  contract reads (`Contract.get_by_number`, `contract_candidates`). They are batchable the
  same way if a real worklist grows them.
- [ ] `resolve_project`'s `logged_projcode` read stays per action, for a project-scoped
  number that is not a projcode (not seen in the measured windows).

## 31. 2026-10-29: window sweep, XRAS submission sprint 1 (#874) and impersonation

**Mode:** window, `bfb58fd8..origin/staging` (`5cf3eebe`, four squash commits, 110 files,
+8,464 lines; nearly all #874). **End commit:** `5cf3eebe`. The window added nine `_private`
cross-module imports (the submission modules borrowing the remediation service's helpers) and
wrote its upload reader, limit check, step-status query and newest-log query twice each.
Three findings were on the default route: the operator's Add-action already opens
`xras_submission` rows on production under the write lever, and that row carried a Discard
no lever checked and a Resume that would have submitted it; a step whose audit write failed
read as "never sent" to the flow (the UNVR0027 re-send) and as "sent" to the page; and,
read across the whole webapp at Ben's ask, session impersonation had an impersonate button
dead since 2026-06 (its form was gone), a key no logout or login cleared (the next login on
that browser could "stop impersonating" into the admin's account), and an audit actor that
named the impersonated user. Ben decided: Resume and Discard stay open under impersonation
(an admin corrects a stuck submission), so the record must name the admin.

**Done** (one commit each, PR on `sweep-xras-submission-2026-10`):

- [x] S1, drift: `step_statuses` + `documents_to_reattach` on `sam/integration/xras_submission.py`;
  a step recorded with no event id is `UNKNOWN_STEP`, which stops a resume like an unverified add.
- [x] D1, default route: the row records `submit`; `resume_submission(submit=None)` honors it;
  `abort_submission(door=)` refuses the PI door with the lever off; the page hides Resume and
  Discard from a PI whose type is not armed; SPRINT1 § 3 names the admin door's lever.
- [x] S13, drift: `SamRefs.user_id` / `admin_user_id` filled by `request_action` (the dead
  `(user_id, state)` index indexes rows now).
- [x] I2, security: `webapp/auth/impersonation.py` owns the key; logout and both logins `end()` it.
- [x] I3, drift: `acting_username()`; the audit line reads `user=<admin> as=<target>` while
  impersonating; 23 `actor= / operator= / created_by=` sites use it; `xa_user` stays the PI.
- [x] I1 + I5: `action_buttons.impersonate_button` replaces three forms and the dead JS branch.
- [x] S2, S3, S7, S8, S12: `audited_write` / `admin_client` / `refresh_index_entry`,
  `cached_required_fields` / `cached_document_types`, `clean_text` / `XRAS_*_MAX` /
  `strip_or_none`, `AllocationTypeResourceLimit.check_bounds`, `as_json_text`: public, in place.
- [x] S6 + W12, lift: `sam.dates.add_months` / `end_of_month` / `first_of_next_month` (two route
  copies and `_snap_to_end_of_month` folded, unit-tested); `format_ymd` / `parse_wire_date`
  replace `_iso` / `_from_iso` / `_wire_date`.
- [x] W2, lift: `webapp/utils/xras.py` (`session_factory` with its 2026-08-25 WARNING restored,
  `interactive_config`, `read_client`, `admin_client`, `requests_index`); `_shared` aliases.
- [x] W3 + W10, consolidate: the New form inherits `form_input`, `_check_limits`, `_assemble`,
  `_refuse_unless_armed`; `_read_upload` serves the review and the resume; the dead 404 went.
- [x] S4, S10, S11, S14: `latest_action_logs` (three copies), `resource_label` (three, one short a
  step), `parse_action_types` (two levers, one grammar; `PICKER_ACTION_TYPES` derives),
  `can_advance` / `OPEN_STATES` (three restated tuples).
- [x] W11: `register_typeahead(permission=None)`; the mnemonic picker registers like its peer.
- [x] S5b, delete: `lookup_submission_by_request_id`, `open_submissions_for_user` (no callers).
- [x] T1, tests: `tests/xras_commit_helpers.py` (`tracking_factory`, `write_result`) for the
  three suites that commit for real.
- [x] W4, propagate: `xras_bits.agreement`, `eula.agreement_problem` / `accepted`,
  `XrasAgreementFields`; the Add-action and the review share all three.
- [x] W6a (the Renewal review's hardcoded grant list, now `GRANT_INPUTS`), W6b (`document_field`,
  `attach_note`, `r.yes_no` set once, `form_errors_panel` on the two red-text pages), W8 (the
  limits forms' `bounds_row` partial, `fmt_input` for the four `'%.15g'`).
- [x] W5 + W7: `request_title` for the seven dialog headers; `xras_bits.outcome` in the two
  message dialogs (My Requests loads `xras.css`); the verdict icons match `_VERDICTS`.
- [x] Prose: the admin client's privilege note and docstring (`get_draft` reads by id as a
  role-holder), both plans' Status lines, the abort row, the probe table's External row,
  `REQUEST_TYPES` deleted, `NSF_FUNDING_AGENCY_NAME` beside its id.
- [x] Plans: `ADMIN_TABLE_POLISH`, `CHART_HOVER_LAYER` (step 4 not planned) and
  `JOBHIST_WRITER_ROLE` (Status was stale) to `implemented/`; `SAM_LDAP_SYNCD_REFERENCE` stays.

**Tried and dropped:** W1 as proposed (refuse Resume and Discard under impersonation): Ben
keeps them open on purpose; I3 is what that needs.

**Open:**

- [ ] I4: "am I impersonating" is still read three ways (`requests_routes._refuse_unless_armed`,
  `_page_context`'s field, `base.html`'s `session.impersonator_id`); a context processor
  exposing `impersonator` would fold them.
- [ ] S5a: the second-open guard has two scopes (routing: any active row on the project;
  service: `(request_id, action_type, created_by)`), so an operator's Add-action passes while
  a PI's row is open. Likely intended; decide if it bites.
- [ ] A4: `XRAS_SUBMIT_ACTION_TYPES` unset or empty means every type; the prod pin is the only guard.
- [ ] A5: with the lever off a lead's project card still links "Request time" to a picker
  offering nothing; gate it on `submit_configured`.
- [ ] A6: `award-lookup` and `mnemonic-suggest` are login-only, so any user can drive NSF reads.
- [ ] Untested flow branches: the admin door with the lever off (the autouse `armed` fixture
  forces it on), abort whose delete fails, abort with no `action_id`, resume of a non-open row.
- [x] W9: the limits card gates on `SYSTEM_ADMIN` / `VIEW_SYSTEM_CONFIG` where its peers gate on
  domain permissions, and sits on the read-only Configuration page. Closed by sprint 3 (#884):
  the limits and the guide are edited on Allocations > XRAS > Configuration under `MANAGE_XRAS`.
- [ ] W13: the ownership rule (`created_by` or `xa_user` or `MANAGE_XRAS`) is in
  `_owned_submission` and `my_requests.html`; a per-row flag.
- [ ] S15: `_same_value` vs `_read_text` normalisation in the admin client's grant verify.
- [ ] `htmx-config.js`: six `_reloadAdminCard` listeners, one per admin card; a table.
- [ ] Browser proof: the request dialogs (W4-W7) need the submit lever and XRAS, which the local
  stub server does not have; they were proven by the rendered-HTML tests and want a look on
  samuel-dev after the roll.

## 32. 2026-10-31: window sweep, the My Requests UX pass (#877)

**Mode:** window, `786d3473..origin/staging`: one squash, PR #877 (`dfef6f6f`, 47 files,
+1,427). **End commit:** `dfef6f6f`. Read as one design, #877 holds: every new route (the
inline offers, the XRAS comments drill, the admin suggest) has real tests behind it, not a
route-map pin alone; the relabeled statuses and renamed fields left no stale prose; the Python
side added no duplicate bodies, and the inventory's three shared names (`_load`, `_parse_date`,
`_search_mnemonic_codes`) are different concepts or one-line local wrappers. #877 moved no
whole-tree count. The drift is at the seams: the site showed a busy button three ways, wired a
submit gate two ways, and said who a user is in a picker two ways; six older FK fragments still
carried an inline cursor style the new one replaced with a class. The #877 review's F2 and F3
stand; F4 is the gate and picker pair below.

**Done** (one commit each, PR #878 on `sweep-32-my-requests`):

- [x] F3, delete: `edit_project.html` imported `render_fk_search_results` from a fragment with no
  macro; Jinja resolves a missing import to Undefined silently (checked).
- [x] F2, drift: `.fk-search-result { cursor: pointer }`; seven inline cursor styles gone, the
  filter sidebar's clear link and the mnemonic target list on the `cursor-pointer` utility.
  Inline styles 116 to 109. Proof: the FK row's computed cursor is `pointer` on the merge
  commit and the branch, the attribute gone on the branch.
- [x] F1, propagate: the three directory checks (user, project and group cards), the directory
  Apply and the server-card Refresh drop their per-row spinner id and `hx-indicator` for
  `.busy-spinner` / `.busy-icon`; htmx puts `htmx-request` on the button itself. Visual change on
  purpose: busy shows the spinner alone (before: beside the icon); at rest identical, by element
  shot on both servers.
- [x] F7 (entry 31's I4), consolidate: `impersonation.context_processor` exposes `impersonating`;
  `base.html`'s banner and `base_user.html`'s tab label read it; `_page_context` drops the field.
- [x] F5 (entry 31's A4), default route: `parse_submit_action_types` is fail-closed: unset, empty
  or `none` arms nothing, `all` is the opt-in. `XRAS_ACTIONS_ENABLED` keeps its grammar. Behavior
  change for `XRAS_SUBMIT_ENABLED=1` with no types; nothing ships that way.
- [x] F10a, legibility: `.xras-section-label` and `.xras-action-label` share one rule (jscpd
  188-196 / 275-283). F10b (entry 31's open item): `ADMIN_CARD_RELOADS` binds the six
  admin-card reload listeners from one table.
- [x] Tooling: `template-dead-imports` (a `{% from %}` naming what its source never defines,
  Jinja comments blanked first; fixture test; the tree reads zero). Skill: the id'd-spinner tell
  and the picker-order decision.

**Decided, no change:** the admin user pickers stay name-first (`user_search_results_fk_htmx`,
the impersonate and add-member lists); only My Requests leads with the username, where a role
account must read as itself (Ben, 2026-10-31).

**Tried and dropped:** F10c, folding `request_bits.html:72`'s two-way "posted before" test onto
the `amounts_present` input alone: the tests post amounts by hand without the hidden input, so
the fallback is the contract for a hand-built post. F8, one home for the two submit gates
(`register.js` `wireGate`, `form-helpers.js` `gateForm`): never on one page, 15 lines each, and
a shared file would put the public `/register` gate behind dashboard code; not picked. F9, the
two `_private` cross-module imports (`_page_context` within the user package, `_preflight_rollup`
into the sweep task): not picked. F6, one guard for the three login-only helper endpoints
(`admin-suggest` answers nothing unless a New may be filed; `mnemonic-suggest` and
`award-lookup` answer any logged-in user, entry 31's A6): a behavior change Ben did not take.

**Open:**

- [ ] F6 / A6 as above, if it bites: gate `award-lookup` on `submit_configured` and the mnemonic
  search like the admin one.
- [ ] F8: the two submit gates, if a third `data-gate-*` consumer appears.
- [ ] S5a (two scopes on the second-open guard), W13 (the ownership rule in `_owned_submission`
  and `my_requests.html:75`; a `mine` flag stamped per row in the route), S15 (`_same_value`
  falling through to `_read_text` for text): unchanged from entry 31.
- [ ] Untested flow branches (entry 31): the admin door with the lever off, abort whose delete
  fails, abort with no `action_id`, resume of a non-open row; no test was added in the window.
- [ ] A5: with the lever off My Requests says requests are not enabled and shows where each
  project's go, so the card link lands somewhere useful. (W9 closed by sprint 3, #884.)
- [ ] The #877 review's F3: a submit landing inside the hourly own-filings refresh for the same
  number can append the Remediations row twice until the 04:00 rebuild; not worth a lock.
- [ ] Two local-only test failures seen while running the suites: the Flask-Login loader tests in
  `test_access_control_decorators.py` (py3.15 env, CI passes) and
  `test_nhd_env_layers` `test_after_a_signal_to_the_process_group[15]`.
- [ ] `plans-stale` lists `LDAPSYNC_DIRECTORY_AFFILIATIONS.md` beside the kept syncd reference;
  its Status is a direction agreed, not a build, so it stays.
- [x] Browser proof of the request dialogs on samuel-dev (entry 31), done 2026-10-31 on
  `sha-8165c97` (the #878 squash) with a captured OIDC session replayed by Playwright, light
  and dark, 1200 and 390 px: the Extension form, its review with the agreement unticked (the
  gate reads "To submit, accept the terms." and Submit is disabled; no error panel, as the
  gate now precedes the post), and the refusal dialog for a staff-routed project (the
  outcome block). No stopped row on dev, so the resume dialog is still unshot. One hit: at
  390 px the footer's gate hint sat beside Back and pushed Submit onto a line of its own
  (Back at y 363, Submit at 417). Fixed in the follow-on PR: an empty hint takes no room, and
  under 576 px it takes its own line (`components.css`), after which Back and Submit share
  one line (both at 392), proven by injecting the rule into the live dialog.

## 33. 2026-10-31: window sweep, XRAS submission sprint 2 and its neighbors (#878-#882)

**Mode:** window, `dfef6f6f..origin/staging` (`283fe47c`: five squashes, #878 sweep 32, #879 the
footer rule, #880 sprint 2, #881 the blob and fstree parity, #882 the docs cleanup; 252 files,
+5,081). **End commit:** `283fe47c`. Read as one design: the seam `SWEEP_32_HANDOFF.md` worried
about held (`NewRequestForm` names its override points; the visitor's class overrides those and
`draft`, copying nothing), and the drift landed in the register package instead, where `/request`
was built as a copy of `/register` (the terms and institutions views three times byte for byte,
accept/submit/pending/verify near-copies, seven `_private` gate and rate helpers borrowed across
modules; every new private import in the window). On the default route: the visitor's review
dialog carried the submit-gate and busy markup but its page loaded none of the script that
drives it (only `dashboards/base.html` did), and an aborted visitor row's "Start it again"
stopped every refile at `create_person`, because abort deletes the line, never the person. #882
had already retired both sprint plans; a dozen docstrings still described the step before.

**Done** (one commit each, PR on `sweep-33-sprint2-window`):

- [x] A1, default route: `submit-gate.js` (the gate, busy and a hint-borne failure message
  lifted out of `form-helpers.js`), loaded by `dashboards/base.html` and the visitor's
  `request_draft.html`; sweep 32's F8 condition (a third gate consumer) was met.
  `test_every_request_shell_host_loads_the_submit_gate` pins the hosts of `#xrasRequestModalBody`.
  Proof: headless Chromium on the review footer, disabled until ticked, hint text, recovery
  after a 500.
- [x] A2, default route: the visitor door asks XRAS for the placeholder first; an unreconciled
  hit (ours, from the earlier filing) skips the person step, a reconciled one still refuses.
  Flow tests: abort then refile succeeds with one `create_person`; a reconciled hit stops.
- [x] A3, drift: the review's expected refusal is the exact `pi_not_in_database` text, as the
  release hook reads it (a message merely naming the placeholder fails the review).
- [x] D5, drift: the guide card's SAM type is a select of the active types; `AUDIENCE_LABELS`
  is the one audience vocabulary (schema, form, `public_guides`).
- [x] B1, lift: the gate key and the five gate and rate helpers public in `register/common.py`;
  the comments say `/register` and `/request` share the gate (one EULA) and the global bucket
  (Ben, 2026-10-31). Private imports 60 to 53.
- [x] B2, consolidate: `common.terms_page` / `expired`, `tokens.verify_ttl_hours` / `_seconds`,
  `VerifyCodeForm.BAD_FORMAT` / `WRONG`, `read_flag` for `sent`. Helper-bypass 7 to 6.
- [x] B3, consolidate: `register_typeahead(guard=)`; the visitor's letters picker registers
  through it on the anonymous tier (flask-limiter resolves 30 per minute on `ip_key`, as for
  `/request/terms`); `mnemonic_code_search` and `message_fragment` public.
- [x] B4, drift: `NewRequestForm` public; `_RequestForm._sessions()` is the one session seam;
  the no-op `template` override gone; the base docstring names `draft`.
- [x] C1, consolidate: `submissions_for_registration` behind the three by-registration queries.
- [x] C2, lift: `sam.dates.format_iso` for the two identical `_iso` helpers (legacy payloads
  unchanged: `isoformat()` as before); `format_ymd` for the third.
- [x] C3, lift: `split_error_messages` public. C4: `active_holders`, the roster's rule in one place.
- [x] Prose: `xras_rename`'s two false locks, the "webapp only" lever, "hourly" (it is every 15
  minutes), `is_held`, `xras_activation`, `institution_options`, `webapp.register`,
  `merges_since_refusal` (an operator's merge earns the comment too); the two rule files; the
  `XRAS_SUBMISSION.md` § 5 rows and the placeholder shape; the retired sprint-2 record's "as
  built" line (inline cards, no receipt mail, help desk on a stopped row) and both records'
  `implemented/` links.
- [x] Skill: the hosted-dialog script tell and the abort-then-retry trace.

**Tried and dropped:** C5, `paste_roster` for the activation invites: the two loops share
`invite_user` but differ in source, note, event and return shape (rows, not addresses); folding
them grows `paste_roster` for one caller. C6 (one query per due row in `merge_fulfilled_visitors`,
one `session.get` per row in `invite_activated_roster`, `public_guides` re-read per visitor step):
rows are few; recorded, not built.

**Decided:** `/register` and `/request` keep one gate key and one global POST bucket (B1a).
W9 stays open, leaning to a page of their own under Allocations for the request limits and the
guide (Ben, 2026-10-31).

**Open:**

- [ ] D1: the lazy admin card block (header, `active_switch`, `hx-get … load once`, spinner)
  three times on `admin/configuration.html` and 13 placeholders on 8 pages; a
  `_config_macros.lazy_card` macro.
- [ ] D2: `request_new_htmx.html:43-52` hand-writes the roster picker (no results `max-height`,
  so 15 rows grow the form); `request_roster_results_htmx.html` copies
  `request_admin_results_htmx.html`; `fk_search_field(append_to=)` and one user-results fragment.
- [ ] D3: two roster pastes (`request_new_htmx.html`, `project_members/fragments/roster_form_htmx.html`)
  with disagreeing help; a `roster_field` macro carrying the parser's forms.
- [ ] D4: `.cursor-pointer` and `.fk-search-result` are one rule; `register.css` repeats its
  heading, muted-small and bordered-box blocks; `.type-card-cadence` (request-types.css, sprint 3)
  is a fourth pill beside `xras_bits.tag`.
- [ ] D6: `(request_urls or {}).get('x') or url_for(...)` seven times across the request
  fragments; the handler fills the dict. (Sprint 3 retired `fixed_opportunity`: both doors fix
  the type, and `names_sam_users` gates the SAM-user pickers.)
- [ ] D7: inline styles 109 to about 100 (`base.html:211` z-index Bootstrap already sets,
  `w-auto`, `stats-two-col` + `align-content-start` on the group card, a `.text-pre-wrap` utility
  for seven `white-space:pre-wrap`).
- [ ] D8, tests: `/request/accept` never driven; `award-lookup` 404-only (sprint 3 dropped the
  guide and limit delete routes: the edit form's Active box retires a row);
  roster `ROSTER_MAX`, own address and admin dropped, `_in_xras(unsure=False)`.
- [ ] A4: `_release_after_refusal` commits the release, then files the ticket; a filing failure
  leaves the row released with no ticket and nothing retries until XRAS reposts. Not built.
- [x] W9 as decided above: closed by sprint 3 (#884). S5a, W13, S15 from entry 31 unchanged.
- [ ] `tests/api/test_xras_access.py::TestDispatchArms` fails three or four tests under `-n 4`
  on `origin/staging` itself (two runs on a clean worktree) and passes serially: a parallel-order
  flake, not read further.

## 34. 2026-11-01: area sweep, navigation (the menu, the trail, sign-in and Back)

**Mode:** area, the navigation chrome. These are the nav registry (`webapp/utils/nav.py`), the
navbar and drawer, breadcrumbs, the login page, the public forms' entry points, and dialog
history. **End commit:** `af62e41d`. Ben's four reports were all one shape: each feature was
wired right on its own, and nothing joined it to the way in.

- My Requests was a tab and not a nav item.
- `/register` and `/request` linked only to themselves.
- The sunburst's handoff to a quick-view kept no record.
- The login lost its target twice. The unauthorized handlers built no `next`, and the login
  page's forms and SSO link dropped any `next` they were given. The register gates' docstring
  promised the round trip, and their test checked only the first hop.

**Done** (one commit each, #887 on `nav-polish`):

- [x] N1, default route: `webapp/auth/redirects.py` builds and checks `next`.
  - For htmx, the target is the page in `HX-Current-URL`, not the fragment.
  - `/\host` is refused.
  - The handlers and the four register gates use it, and the login forms and SSO link keep it.
  - A signed-in `/auth/login?next=` follows it, and `oidc_login` drops a stale `oidc_next`.
- [x] N2, gap: My Requests is a registry item, and the drawer has My Dashboard.
  `test_every_section_tab_is_in_the_nav` fails on a strip tab the registry cannot locate.
- [x] N3, gap: `nav.public_entry_points()` covers each public form that serves a visitor here:
  mounted, not login-gated, and for `/request` the XRAS visitor lever on. It drives the login
  page's "New to NCAR?" block and a signed-out "Get access" menu. Nothing renders in production
  yet.
- [x] N4, friction: the expanded sunburst comes back.
  - Closing a quick-view opened from it reshows it, unless another dialog took over.
  - `?expand=<opener key>` reopens it on load and on Back.
  - The reopen fetches with `htmx.ajax`, because a just-swapped opener clicked before htmx bound
    it opened an empty dialog (job history).
  - Pinned by `e2e/test_chart_expand_return.py`, which fails on staging.
  - N8 replaced this commit's mechanism; the behavior stays.
- [x] N5, legibility:
  - A registry item's `active_endpoints` may be a mapping that names each sub-page's crumb:
    Configuration's three panels, Mnemonic Codes, Last seen and XRAS Configuration.
  - One `aria-current` per trail.
  - Manage Project has one trail per viewer and no Back button.
  - `?from=admin` resource trails are only for viewers who can open Admin.
- [x] N8, friction: Back and Forward walk the view dialogs (`modal-history.js`).
  - The quick-views and the expanded chart (`data-dialog-history`) get one entry each, naming
    the GET that filled them. Back, Forward, a reload and a return make the page match.
  - The close button steps back, so a chain unwinds. Form dialogs take no entry.
  - The popstate listener runs before htmx's and stops its snapshot restore between dialog
    entries.
  - This replaced N4's in-memory return and `?expand` marker. Ben chose the symmetric design
    after the first prototype left a dead Back press and a Forward trap (2026-11-01).
- [x] Skill: the Findability heuristic.

**Tried and dropped:**

- The status-history trails' Derecho fallback. Node-type history accepts only Casper, and queue
  history's fallback fires only on a URL nothing links to.
- The add-member hint's "email help@ucar.edu". Production has invitations on, so the hint already
  links the Invitations tab.

**Open:**

- [ ] N6: the job and directory explorers open in a new tab (`target="_blank"`) with no trail.
- [ ] N7: page titles in six formats; one `X — SAM` through a block in `base.html`.
- [x] `test_chart_fingerprints` failed on clean staging on 2026-11-01, the DST change: the
  dual-panel charts labelled their time axis with today's zone (`fmt.local_tz_label()` read
  `now`). They now name the plotted window's zone ('MST/MDT' across a change), and the snapshot
  says MST for the March fixture whatever the date.
- [ ] Tab and pill state lives only in localStorage on the job-history, disk-scan and allocation
  cards, so those views cannot be linked to.
- [ ] Resource details for staff reached through a quick-view says "My Accounts" for a project
  that is not theirs.
- [ ] `/dev/gallery` has no inbound link (dev only).
- [ ] Logging in from the navbar's Login link returns to the role default, not the page. That is
  deliberate for now: a status-page visitor most likely wants their dashboard.

## 35. 2026-11-01: area sweep, badge size and count badges

**Mode:** area, `css` + `templates`, every `.badge` in the app. **End commit:** `32972b63`.
Sweep 22 gave the XRAS page a small badge and left "app-wide" open. The global `.badge` was
0.75rem bold in 6px x 12px padding, 26px tall; Ben: "comically large". Sweep 21 had ruled row-label
counts noise, but `group_count` still put one on 11 group rows.

**Done** (one commit each, #891 on `badge-size-sweep`):

- [x] B1, legibility: one badge size app-wide, the XRAS one (0.6875rem semi-bold, 0.15rem/0.4rem,
  17.8px tall). The XRAS override and `state-tag`'s copy go. Outliers fold: `status_badge(small=)`
  and two inline 0.7em styles, a no-op `small`, two `fs-6`, the FK picker's `py-1 px-2` (17 sites).
- [x] B2, delete: count badges that repeat what is on screen.
  - 11 group and tree rows. Each counted the child rows shown on expand; the toolbar carries
    the totals.
  - The Allocations tree's sat beside a Count column holding a different number.
  - The Organizations one counted `g.areas` unfiltered under Active only (a bug, gone with it).
  - 8 bare header totals over the list below them.
  - Invitations' "N enrolled" is plain text.
  - `group_count` and `tree_label_cell(count=)` go.
- [x] B3, ratchet: `test_no_count_badges_in_rows` (rendered admin cards and the accounts queue);
  it fails on staging's templates. Skills: wire-dashboard §7, and the Counts heuristic here.

**Proof:** `utils/profiling/badge_sweep/measure.py` (untracked) measured badge heights and WCAG
contrast on staging (5053) and the branch (5052), both themes. Every hue went from 26 to 17.8px.
Contrast was unchanged, since only size moved. The XRAS page measured identical. The by-eye pairs
are 18 pages x 6 states, from `ui_snapshots.py`.

**Deviations from the NCAR brand / Unity:** sweep 22's "one badge size page-wide" is now app-wide.

**Tried and dropped:**

- Derecho's Online/Offline `.status-badge` pills at badge size (54 to 18px). Ben, after a side by
  side: keep them big, a tile's headline value. They render only when per-node login data is
  missing.
- Dropping the worded header status lines (XRAS `queue_badges`, the Account Requests line,
  "N waiting") and the tab and pill counts. These say what the rows do not, or describe a pane
  not on screen (Ben).

**Open:**

- [ ] `state-tag` in light measures 3.81:1 (11px text on `--surface-tertiary`), under 4.5:1. This
  predates the sweep; it was already 11px on XRAS.
- [ ] `get_aoi_groups_with_areas` still `selectinload`s `areas`, which nothing on the
  Organizations card reads now.
- [ ] Badges carry redundant ink utilities (`text-dark`, `text-light`) that the muted palette's
  `!important` overrides; 7 FK-picker callers.

## 36. 2026-11-04: area sweep, `templates`, tables without sort or chips

**Mode:** area, `templates`, every `<table>` with no facet chips. **End commit:** `03fdc1af`.
Ben: the Roles & access Grants table (the Configuration tile's "Details »") had no sort and no
chips. A census of the ~80 table templates found one other browse table that needed both.

**Done** (one commit each, on `table-chips-sweep`):

- [x] T1, propagate: Grants gets `FacetSet` chips (Subject, Holds, Facility), `filter_search` and
  server sort; the state lives in a hidden form outside `#grantsCard`. Facet names avoid the add
  form's fields, which the card renders from `request.args`.
- [x] T2, legibility: client sort on Abandoned users (Expirations).
- [x] T3, legibility: client sort on the Roles card (ten-odd rows, no chips).
- [x] T4, propagate: All Contracts (2,262 rows) gets NSF-program and Ends chips and sort within each
  source. A chip drops sources with no match and opens the rest, since filtering inside closed
  groups looked like nothing happened. `_reloadAdminCard` carries a section's `data-facet-form`.

**Left alone, on purpose:** Transactions and Adjustments (page filter panel via `audit_filters`,
which the inventory grep missed), the resource and organization trees (grouped already), the
status tables, events, rate limits, and the per-person lists (My Requests, My Events, members,
invitations).

**Tried and dropped:** a State chip (active / revoked) for Grants. An absent chip would mean
"include revoked", changing the default; Show revoked stays a View switch, as on Account requests.

**Open:** none.

## 37. 2026-11-05: area sweep, the XRAS tree (after #920 and #922)

**Mode:** area, the XRAS tree named in `docs/plans/XRAS_SWEEP_37_HANDOFF.md`. **End commit:**
`8ea42a3f` (#922 as merged). PR 1 of the handoff (#922, the stale placeholder) preceded this; the
census that opened it is in the handoff. Lens: every XRAS surface answers "what is this request's
state and who is on it" from two feeds, and the sweep read each surface for what it showed that the
request index already contradicted.

**Done** (one commit each, on `xras-sweep-37`):

- [x] 1, **behavior**: `close_stale_placeholders` also dismisses a fulfilled placeholder row whose
  placeholder XRAS still holds but no roster names (`off_roster`); six prod rows were "kept"
  forever at one XRAS read and one cap slot each per run. The index names the pending cohort
  only, so the person's own roles report decides, read only for a row the index would dismiss
  (review F1); an empty index decides nothing (F2).
- [x] 2, consolidate: `RequestIndex` beside `PendingFeed`, one `load_request_index()` for the four
  readers that unpacked `rows` + `generated_at` with four guard styles; `assemble_worklist(index=)`.
- [x] 3, lift: `rosters_by_number` is the one roster walk (`drop_stale_pushes` and
  `request_numbers_by_username`; #922 review F4).
- [x] 4, **behavior**: the identity strip and `--identity-report` read pushes from the sweep's
  window, derived from the pending snapshot (`PendingFeed.window_start`). No prod row moves today.
- [x] 5, drift: the Waiting band words and the 30 / 90 bounds live once (`WAITING_BAND_LABELS`,
  `waiting_note`; #920 review F3).
- [x] 7, lift: five cross-module private names made public (`preflight_rollup`, the readiness
  modal trio, `window_control_context`, `XrasTransport` / `unwrap`, `LATEST_ACTION_ORDER`): 52 / 65
  -> 44 / 56.
- [x] 8, delete: `sam/queries/xras_remediations.py`, tests-only since entry 12.
- [x] 9, consolidate: the editors' six outage fallbacks and four identical GET routes on
  `_live_or` and `_editor_form` (-30 lines; entry 12 guessed -250, the handlers differ for real).
- [x] 14, legibility: `test_xras_remediations.py` (3,371 lines) split by surface into four files
  with `_remediations_support.py`; 293 collected before and after.
- [x] A pre-existing flake: the #922 gone-placeholder test shared `kmerk-user-92wap` across xdist
  workers (1 run in 5 at `origin/staging`); it names a sequenced placeholder now.

**Tried and dropped:**
- 6, the preflight batch "derived twice" (`manage/xras_remediation._preflight_verdicts` and
  `tasks/xras_sweep._run_preflights`): the verdict is already one function
  (`sam.xras.preflight.preflight_action`); the shared remainder is ~20 lines of loop plumbing
  (candidates, `log_seen_for`, the maps, the try/except) against a pinned `detail['preflight']`
  shape. Not worth the callback.
- 11, the parser layering (both HTTP clients import `line_by_id`, `primary_line`,
  `roster_from_payload`, `resolve_pi` from `queries/xras_requests.py`): the four need
  `is_placeholder`, `iter_roster_entries`, `role_in_window` (`queries/xras_accounts`) and
  `PI_ROLE_TYPE_ID` (`xras_api.vocabulary`, which `sam/xras` may not import), so no home both
  sides can reach exists today. A neutral wire package would be its own plan.

**Open from this sweep:**

- [ ] 10, `admin_client.py`'s write tails: 18 `verify read failed` tails, 23 `XrasWriteResult(`
  constructions, `_act` covers two. ~-120 lines, but every XRAS write verb moves and Part C was
  never live-probed. If ever, the five stage verbs `test_xras_api_client.py` pins first.
- [ ] 12, `xras.css`: `.xras-footer-start/-end` (= `.type-config-preview`) and `.xras-deliveries li`
  (= `.type-card-pick-head`) are Bootstrap utilities (`d-flex flex-wrap align-items-center gap-2`
  + `me-auto`; `align-items-baseline row-gap-1 column-gap-2`); 7 template sites, -12 CSS lines,
  needs the `--styles` / `--compare` proof.
- [ ] 15, over-budget prose, for the doc-slimming plan: `integration/xras.py` 44%,
  `xras/extractors.py` 47%, `queries/xras_actions.py` 41%, `queries/xras_accounts.py` 35%,
  `api/xras/actions.py` 42%, `tasks/xras_sweep.py` 39%, `xras_api/client.py` 47%,
  `xras/errors.py` 51%, `xras/roster.py` 52%, `xras_api/cache.py` 51% (`src/cli` 21.5%).
- [ ] `xras_views.py`: six ORM view classes with no `src/` caller beyond `sam/__init__`; they mirror
  DB views and the integration test reads them. Keep unless the views go.
- [ ] Census item 6 (handoff): the request dialog's index preflights can name a person the live
  roster dropped for up to a day. No row seen; recorded only.
- [ ] `window_control_context` is public in the allocations blueprint now; the three-copies item
  under entry 12 (jobs, disk scans) stands.

## 38. 2026-11-10: area sweep, the XRAS loop end to end (action log, sweeps, Remediations)

**Mode:** area, read from the air after #924, #929/#930, #934 and #935. **End commit:** `148676cb`
(#935 as merged). PR #937. Lens: #935 found the Remediations queue and the action log did not
reference each other, and its review found a Re-check row read as a landed push; this sweep asked
where else one surface's record is read by another under a rule the writer never promised. Three
maps (the log's writers and readers, the sweep tasks' shared state, the surfaces' cross-links) were
read against each other; every finding was traced in code before ranking.

**Measured on prod (2026-11-10):** 493 log rows (processed 389, failed 97, rechecked 3, manual 2,
duplicate 1, unmapped 1); 7 Re-check rows (3 `rechecked`, 4 `failed`), all inside the roster
feed's 90-day window, none naming a live project; 1 `duplicate` row newer than the processed post
it repeated; 0 activation events with Re-check provenance; 0 Re-checks left at `received`.

**Done** (one commit each, on `xras-sweep-38`):

- [x] 1, **behavior**: a Re-check is not a post, for every reader. #935 F1's rule lived in
  `latest_action_logs` alone; `XrasActionLog.is_post` (hybrid, `source_action_id IS NULL`) now
  also gates the activation worklist's newest action and `get_latest_xras_action_id` (a re-check
  of a failed Supplement on a live project demoted the New's Activate button and stood in as
  Notify's and the activation event's provenance), the tickets' `_refused()` (a failed re-check of
  a New was a refusal dated at the click: a fresh episode inside the 30-day window), Feed A
  `records_from_action_log` (a re-check row was its own roster record, which put a refused push
  of any age back inside the window `ready_to_merge` reads) and `_other_live_post` (a re-check
  row at `received` refused XRAS's real re-post as a duplicate; `recheck_action` now closes its
  row as `failed` on any exception). `cirrus_watch.sh` shows `recheck_of` and leaves re-checks
  out of its non-2xx count.
- [x] 2, **behavior**: a refused repeat is not an outcome. A `duplicate` row (source NULL) won
  `latest_action_logs` over the processed post it repeated: a red receipt opening the refusal,
  "awaiting post" on My Requests for an applied action, and in the race (A in flight, B refused,
  A then fails) a push that read as landed. `latest_action_logs` skips `duplicate`; one positive
  `LANDED_LOG_STATUSES = ('processed',)` beside the catalog replaces the sweep's `_applied`
  (`== 'processed'`) and the queue's negative `UNLANDED_LOG_STATUSES`, which disagreed on it
  (`TestOneLandedRule`). A snapshot stamped `duplicate` before the deploy reads as owed until its
  next pre-flight.
- [x] 5, findability: XRAS Logs can be pointed at. `?view=logs&request_number=<n>` opens the card
  filtered (the page read only `?view=`; the Request # box took no URL value); the request dialog
  links there; the Request # filter matches `request_number` or `projcode_result`, so a projcode
  finds the New that minted it; the details modal says "Log #" (the card's and the toast's word)
  and shows the XRAS action and request ids; the re-check toast names its row the same way. Deleted
  the `projcode` and `replays_only` query options (no caller).
- [x] 9, delete: prose describing an earlier step. The status catalog comment (`replayed`, no
  `rechecked`/`duplicate`); "processed is unvalidated"; a `replays` relationship (it is `rechecks`)
  and "Replay" through the CLI's `--show`; the `received` tooltip ("legacy still applies them");
  the sweep's "the only write this task performs"; the card's Request facet comment (the "Show in"
  round trip removed in #462); "what XRAS was told in the 422 body" (the reply adds the ticket line
  and the pointers); the host pins' "reached only from xras.html".

**Tried and dropped:**
- The `ignore_contract` lead (the index-row branch of `contract_targets` skips the override the
  payload branch checks): a waived miss is a warning, never an unresolved grant
  (`handlers/_fields.py:316-321`), so the index never carries one. The docstring's claim holds.

**Open from this sweep** (unpicked, with file lines as of `148676cb`):

- [ ] 3, drift: a pushed New still named by its token gets a project link to a project that does
  not exist. `live_pending_numbers` subtracts `pushed_request_numbers` (sweep 26), so
  `pending_push=False` before the rename lands; the card's else branch is
  `project_link(row.request_number)` (`xras_remediations_card.html:395-407`) and its WARNING says
  this cannot happen. Seconds normally; up to 14 days when the rename task is refused. Record
  `projcode` on the entry and link that, or a "renaming" tag.
- [ ] 4, legibility (#935 F2): beside the receipt the row is still the snapshot; `with_landed_pushes`
  stamps action pre-flights only, so `pending_push`, `preflight_rollup` and `blockers` keep the
  pre-push verdict ("no project", a red "Would fail") until the next rebuild. `_stamp_landed`
  could clear them on the render copy when the landed status is processed.
- [ ] 6, findability: a Logs row for a New opens the request by its dead token (`request_link`
  by `request_number`, which on a New is `NCAR####`); the row carries `request_id` and
  `get_request_by_id` exists. Inferred, not seen live.
- [ ] 7, gate: `request_link` in the Logs table (`xras_table.html:66`) and Pending Users
  (`xras_accounts_card.html:180,204-208,294`) renders the dialog button on `configured` alone
  while the routes need `MANAGE_XRAS` (`modals.py:313`, `:580`): a view-only operator gets a 403
  inside the modal. The details modal gates correctly. Pending Users' "On the Accounts queue"
  link also drops the `?request=<id>` deep link (`:266`).
- [ ] 8, drift (entry 25's `is_pending_work` item, grown): the full and light builds pre-flight
  actions entered in the last 120 days (`xras_sweep.py:778,933`); `recheck_readiness` and
  `refresh_index_entry` pre-flight every action (`xras_remediation.py:280`); the next light rebuild
  of an unsettled row strips the operator's older verdicts and writes it as a change. One constant.
- [ ] 10, drift: the status vocabulary spelled as literals in ~20 places (`xras_accounts.py:72`,
  `xras_sweep.py:423,615-623`, `xras_my_requests.py:35-40`, `xras_request_tickets.py:149,183`,
  `xras_actions.py:233,263,275`, `xras_activation.py:187`, `actions.py:429,436,449`,
  `lifecycle_routes.py:519-523`, the templates, the watch-prod skill); the pre-flight verdict
  reuses `rechecked` / `failed` / `manual` with another meaning. `RECHECK_STATUSES` beside the
  catalog, Python sites import.
- [ ] `XrasSubmission` has no exit but `applied`: a SAM filing XRAS rejects or withdraws stays
  `submitted`, refreshed for 90 days (`xras_sweep.py:680`), then abandoned; My Requests reads the
  live status, so only the row lies.
- [ ] Sweep-filed `account_request` rows carry no request key (`xras_username` + `project_id`),
  so a request that drops out never closes them (entry 25, still open; needs a column).
- [ ] `_stamp_tickets` joins by the primary line's `request_id` (`remediation.py:757-770`); tickets
  key on the posted row's. Multi-line families only; inferred.
- [ ] Contracts the sweep creates leave no provenance on the row (task `detail` only).
- [ ] Twelve recency helpers (entry 25, grown); `xras_rename` retries a refused candidate hourly
  for 14 days (entry 26). `Episode.latest_log_id` and Pending Users' `latest_action_log_id` are
  computed and unused; a note's `values.links` is stored and never rendered.
- [ ] `action_readout` reads a pre-repoint Approved action with no log row as "Approved" while
  the card counts its New as owed: pre-2026-08-24 only. One Accounts-queue row reads "sent" on
  Pending Users and "open" on the Accounts queue. Light-merge picks are sorted by number and capped
  at 100, so the same first rows win every hour.

## 39. 2026-11-11: area sweep, `templates` + `js`, expanded rows across a reload

**Mode:** area, every collapse that `nav-view-persistence.js` remembers. **End commit:** `e5398e99`.
Ben, on prod `/admin/resources`: with HPC > Derecho open to edit its six facility fair-share
overrides, every Save closed Derecho, five times over. The script keys an open collapse on its
id; the facility rows open together by a class target and had none, so the card reload after
each Save brought them back closed. The census then looked for ids that name a position.

**Done** (one commit each, PR #945):

- [x] C1, bug: a collapse persists under `data-collapse-persist-id` when several rows open as
  one group; the Derecho facility rows carry `res-fs-<rid>`. Smoked on a local server: Save and
  Unset keep all six rows open, chevron down, `scrollY` unchanged; closed stays closed through a
  reload; open survives a full page reload.
- [x] C2, ratchet: `test_every_collapse_has_a_persist_key` (static, 67 collapses, 0 offenders):
  an id, a group key, or `data-no-persist` on purpose.
- [x] C3, drift: the XRAS Accounts drawer was `xras-acct-<loop.index>`, so a sort or a refreshed
  queue reopened a neighbor's drawer. Keyed on the username (the feeds merge on it) through a new
  `dom_id` filter (`webapp/utils/template_filters.py`), since `#a.b` would select a class.
- [x] C4, drift: the jobs usage panel's persisted `lazy_drill_row` was keyed on the rank, so a
  reload reopened, and re-fetched, whoever now held that rank. Keyed on the user or projcode.
- [x] Review F1: the disk-scans distribution was the one `owner_tier` caller without
  `persist=false`, so its owner drawers reopened by rank and re-ran the directories query.
  Opted out like its two jobs siblings.
- [x] Review F2: the gate's key pattern took any `-id=` attribute as a persist key; tightened.

**Left alone, on purpose:** positional ids that do not persist (`_alloc_tree_table.html`,
`calendar.html`, the jobs timeline and histogram bands and owner tiers); the Remediations group
id, positional only when the opportunity id is null.

**Open:** a detector for a persisted collapse whose id is built from `loop.index` (four found by
grep; the gate cannot see Jinja expressions).

## 40. 2026-12-01: window sweep, #939 to #998, and the fix-later lists

**Mode:** window, `e5398e99..origin/staging` (`102e717e`; 37 PRs, 273 files, +13,840 lines: XRAS
submission go-live, "More time or resources", the award audit and repost-wait, the ingress
stopgaps, durable logs, Postgres timeouts, the storage quota drift sprint). **End commit:**
`102e717e`. Ben asked for a cats-and-dogs PR over the fix-later items the sprints had parked
(`SAMUEL_PRESENTATION.md` section 14, `STORAGE_QUOTA_DRIFT.md`, this ledger's open lists, session
notes). Read as one design the window holds: every new route and command has behavioral tests and
the right decorators. The lists were stale in both directions: of about sixty items checked
against the tree, three were already fixed, several counts were wrong, and two bugs were on no list.

**Done** (one commit each, PR #999):

- [x] **bug**: the gunicorn access-log filter raised `TypeError` on a request with no path.
- [x] **bug**: `sam-admin xras --award-audit` had no empty-catalog guard, so it reported every
  award `resource_unmapped` where the API answers 503; one `award_resource_keys` for both.
- [x] **drift**: `ProductionConfig.validate` read two flags against its own truthy list, without
  `on`; it could warn that mail was off while mail was sending.
- [x] **tests**: a `tests/unit/tasks` file run alone with `-n 0` failed (`FLASK_ACTIVE` was set
  after that directory's conftest imported the status models).
- [x] **drift, visible**: My Requests printed XRAS's raw unit ("TB") where the `/request` receipt
  prints the house label; `is_yes_no` lifted from two copies.
- [x] **drift**: the Configuration card showed task-filed ticket kinds with the webapp's defaults
  (the #998 review's item); `TASK_KINDS`, pinned to `tasks.env` by a gate.
- [x] **delete / propagate**, seven small ones: the dead `_perms_with_action` re-export;
  `ticket_handle()` for a hand-written `SAM-AR-`; `start_of_today()` at five sites; `strip_or_none`
  for `_clean_note`; the Organizations card's unused `selectinload` (sweep 35's open item);
  `Project.is_active` in `list_projects`; one CSS rule for two pointer-cursor classes.
- [x] **consolidate**: one `--last` parser (three grammars), one status-DB session helper (three
  spellings), storage and XRAS display counts and dates through the shared helpers.
- [x] **lift**: `post_comment` beside `file_once` for the post-and-record core both ticket tasks
  repeated.
- [x] **consolidate**: `digest_context` moved beside `_action_row` (shared `_tib`, `_day`,
  `_fileset_rows`), `BYTES_PER_TIB`, one `item_rows` closure; `TestTheDigestContext` pins a
  builder the goldens never exercised.
- [x] **lift**: `MnemonicLookup` and the user dashboard's `page_context` are public (entry 33's F9).
- [x] **tests**: the `test_nhd_env_layers` signal flake, open since 2026-11-05. The fake's `sleep`
  could miss the group signal and hold the lane's pipes; the test waits on the lane instead.
  Record: `docs/plans/implemented/NHD_ENV_LAYERS_SIGNAL_FLAKE.md`.
- [x] **docs**: about 45 stale statements in code comments, the rules and skills, `CLAUDE.md`,
  the READMEs, `docs/` and the plans; `STALE_PLACEHOLDER_ROWS.md` retired.

**Tried and dropped:**

- A shared ticket-writer guard, `armed()`, and one cap exception for the two ticket tasks: a
  line or two each, and the cap exceptions' `task_detail` keys (`items`, `opens`) are the data.
  The first estimate for this group was about 65 lines removed; the honest lift was about 10.
- The storage task's `already_sent` check inside `post_comment`: deliberate there (keys minted at
  write time, the ledger finishes rows after a lost status-DB write), and the XRAS task asks
  the ledger in its planner.
- `parse_wire_date` in `webapp/jobs/routes.py` (sweep 4's item): `fromisoformat` and the helper's
  `strptime` accept different strings; five lines would become four.
- `directory/compare.py` `_day` onto `fmt.date_str`: a one-line local helper with seven callers.
- Hoisting the lazy `from sam import fmt` in `cli/xras/display.py`: the import is deferred on purpose.
- `rd['items']` and `DriftItem.as_dict` onto the shared row: different keys, precision and readers.
- Inline `--depth` styles on the Resources card: the house pattern (20 sites).

**Not picked (Ben, 2026-12-01):**

- [ ] `GET /api/v1/users/` returns `total` as the page length and `?search=` skips paging;
  `GET /api/v1/projects/?facility=` skips paging. Fixing either changes response bodies.
- [ ] Page titles in six formats (entry 34's N7; 39 templates). Badge ink utilities the muted
  palette overrides (entry 35; 11 tokens, 7 files). The "Loading..." card placeholder written
  out seven times (entry 33's D1 shrank from "three blocks" to one macro's worth).
- [ ] `reject_unknown_args` in `api/helpers.py`: Ben declined on #996 until a second endpoint
  wants it.

**Open:**

- [ ] Comma-split parsers have no home (about 15 definitions); `sam-admin storage drift --facility
  UNIV,WNA` and `accounting --reconcile-quotas --facility` match nothing on a comma, where
  `sam-search allocations --facility` splits.
- [ ] Each task spells its Mountain clock its own way (`_TZ`, `TZ`, `DEFAULT_TZ`, `SCHEDULE.tz`);
  `sam.dates.SERVER_TZ` exists.
- [ ] The staff XRAS pages print XRAS's raw unit strings (`xras_request_detail.html`,
  `xras_resource_form.html`); decide whether staff should see the house label too.
- [ ] `logarchive`: a container status with an empty `state` reads as started and not finished,
  and would retry.
- [ ] From `SAMUEL_PRESENTATION.md` section 14, still open: P0-13 (staging Terraform), unused
  `JUPYTERHUB_API_URL`, the old cron directories, the last-seen tab versus route permission,
  `directory_access` without `al.deleted`, the Slurm commands in the collectors guide.
- [ ] Comments that still say the dispatcher wakes hourly (it wakes every 15 minutes):
  `system_status/queries/task_runs.py`, `scheduling/runner.py`, `scheduling/schedules.py`,
  `scheduling/tasks/expiration_notices.py`. Prose only; no threshold was found resting on it.
- [ ] Flakes seen under xdist, each once (Ben, 2026-12-01: wait for a recurrence): `account_user`
  deadlocks; `test_fstree_queries.py::TestExpiredNodeRosterHonorsMembershipWindow`;
  `test_task_unix_group_masks.py::TestSweep::test_disagreement_...` counted two re-asserted
  masks, the second (`zz-mask-test` on `csg`) a row another worker had committed.

**Review** (pr-review, 2026-12-01, at `cebeccd9`): sound. Four picks landed: hours are opt-in
in `parse_duration_days` (the fold had let `masks open --until 1h` mean "until tomorrow"), the
accounting `--last` help, the card's "keys learned hourly" mode string, and a pin on the award
audit's 503 body. Noted: `sam-admin xras --last 0d` and a malformed value are a usage error
(exit 2) where they were an empty window and a traceback.

## Untriaged: first whole-tree inventory, 2026-10-03

Surfaced by the first run of `scripts/sweep_inventory.py`. Each item belongs to an area sweep;
nothing here has been read for intent yet.

- **py:** the first inventory's py items were read and closed by sweep 4; its leftovers are on
  that entry's open list.
- **docs:** `plans-stale --gh` on 2026-10-03 found no retirement candidates among 22 top-level
  plans. `ADMIN_TABLE_POLISH.md` and `ALLOCATIONS_SUNBURST.md` said "implemented, in review"
  after their PRs merged; sweep 11 corrected both Status lines. They pass the 14-day idle bar
  on 2026-10-17.
- **templates:** sweeps 5–9 took inline `style=""` from 404 to 216 (`sweep_inventory.py --area
  templates`).

## Propagation candidates

Shared pieces a window introduced that an older surface could adopt. The canonical example is the
sunburst, which started on the allocations page and then moved to job history.

- [ ] `data-xras-queue` prev/next (#920, sweep 37): the only other opener carrying
  `data-request-number` is `request_link` (the Accounts card's request chips, the admin
  account-requests card). One attribute on the Accounts table would adopt it, but its rows are
  people and a person chips several requests, so stepping would walk chips, not rows. The Activity
  card's dialogs (action details, notify, dismiss, history) key on `action_log_id` and would need
  their own footer nav. Neither built.
- [ ] `RequestIndex` / `load_request_index()` (sweep 37): the raw-payload readers that need only
  rows (`_shared._entry`, `_filtered_rows`, My Requests' `requests_index()`) still read
  `webapp.utils.xras.requests_index`; the feed object is for the readers that need the build stamp.

- [x] `collapse.drill_toggle` and `clipboard.copy_button` on a `.cell-path` cell (sweep 13):
  the jobs and disk-scans drilldowns (sweep 15).
- [ ] `path_breaks` (sweep 17): the other bare path renders, none converted. In a card:
  `admin/fragments/project_directories_card.html:113`, `project_linked_elements_htmx.html:300`,
  `bulk_deactivate_project_directories_preview_htmx.html:32,37`,
  `disk_root_directories_section.html:55`, `configuration_card.html:608` (`AUDIT_LOG_PATH`) and
  the Postgres URLs on the same card; `disk_scans/_disk_scans_macros.html:33` and
  `user/resource_details_disk.html:57,129,339` (a fileset name). The `.cell-path` cells
  (`disk_scans_directories.html:187`, `resource_details_disk.html:165`) truncate at 12rem
  instead, a different idiom.
- [ ] `collapse.lazy_drill_row` / `owner_tier` (sweep 15): `_resource_details_macros.jobs_collapse_row`
  stays a two-level shape (`outer_tr_collapse_id` + an inner `div.collapse`, `data-no-persist`), and
  Resource Details' user and day subtrees load as whole `tr.collapse` rows; neither was converted.
- [ ] The `.ctl-w-*` filter widths (sweep 15): `audit_filters.html`, `allocations/projects.html`
  and `admin/projects.html` still size fields inline, which is why the phone rule keeps its
  `!important`.
- [x] (sweep 40) `sam.dates.start_of_today()`: the `datetime.now().replace(hour=0, ...)` expression still
  appears in `xras/card_routes.py`, `sam/xras/handlers/_allocations.py` and
  `sam/resources/machines.py` (sweep 4).
- [x] (sweep 40: dropped, the parsers differ) `sam.dates.parse_wire_date`: `webapp/jobs/routes.py:1104` parses its window bounds with an
  inline `fromisoformat` try block (sweep 4).
- [x] (sweep 40) `sam.text.strip_or_none`: `samuel_roles._clean_note` is `strip_or_none(note, _NOTE_MAX)`
  (sweep 4).
- [x] A guarded read of the request index (#806, `admin/account_requests_routes.py`
  `_stamp_request_numbers`): `load_requests_index()` returns `None` with no backend, but a Redis
  that went away after the adapter was built raises from the read (`sam/caching/redis_ttl.py`
  has no `RedisError` handling on `__contains__` / `__getitem__`). The five other readers are
  bare: `allocations/xras/_shared.py` `_index`, `sam/manage/xras_remediation.py` (two),
  `cli/xras/commands.py` (three). Either lift the guard into the cache (a `None` that then
  also means "unreachable", which the Remediations card renders as "no sweep yet") or guard
  the Remediations card.
- [x] Resize traps on the allocation tree (the #808 review): a pool member not linked to the
  node being resized gets no cascade and reads as a carve-out once the amounts differ; a
  carve-out equal to the new amount reads as a pool member (`is_pool_member`'s fallback).
  Reclaim had both guards inline; `_refuse_resize_traps` (`sam/manage/allocations.py`) now
  serves reclaim, allocate-down's bump path and both exchange endpoints. The #809 review
  added the view from above, for exchange only: `_refuse_endpoint_traps` refuses an endpoint
  that is itself an unlinked equal-amount pool member (two of NRAL0001's Casper members
  over-carved it by 20,000) or that lands on its parent's amount. `_refuse_over_carve` keeps
  exchange inside the residual reclaim and allocate-down already respect: FROM may not drop
  below its own carve-outs (NCGD0036 FY27 Derecho, 8M under NCGD0040's 8.9M), and a cousin
  exchange may not push TO's parent further over its amount.
- [ ] A ticket close for `xras_request_tickets` (#828, `XRAS_REQUEST_TICKETS.md` § 11): when
  XRAS deletes a request with an open ticket, close it with a note. Three parts, none built: a
  deletion signal the task can read (an XRAS read per open ticket, or a mark the sweep leaves),
  a `TicketProvider.close(key, resolution)` beside `comment`, and its own Jira smoke. Deferred
  on purpose; post-then-delete is rare. Build it when one shows up.
- [x] One batched usage build over many projects (#900, `_exchange_candidates`): two callers
  still looped `Project.get_detailed_allocation_usage` per project, so each project paid its own
  read-model lookup (a stale tree re-projects once per project) plus job-statistics queries.
  Found 2026-11-03; done 2026-11-04 on `usage-loops-batched`.
  - `usage_by_resource` (`sam/queries/dashboard.py`) is the one keyed batch;
    `get_detailed_allocation_usage` and `_exchange_candidates` use it too.
  - `build_expiration_messages`: one usage build and one roster load
    (`Project.member_ids_by_project`, Users without their project cascades). Local MySQL, a
    229-project end-date cluster: 5,068 statements to 43 (8.3 s to 0.35 s). The roster was the
    larger half, 2,972.
  - `_serialize_dashboard_format`: 216 to 75 for a 14-project user.
  - Parity: exact on MySQL; on Postgres within 1e-9, since its float sums move between two runs
    of the same code. Perf pins `build_expiration_messages{,_read_model}` (one gate lookup) and
    `users_me_projects_dashboard_route`.
  - Left alone: `sam/queries/xras_notices.py:240`, one project per call, a handful per run.
