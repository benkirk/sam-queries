---
name: unplanned-city-sweep
description: >-
  A retrospective sweep for the duplication, drift and cruft that only shows
  once a run of related PRs has landed: helpers to lift to a common home,
  concepts implemented three ways, dead or tangled CSS and JS, and new shared
  pieces an older surface should adopt. Load after a series of merges (window
  mode) or to sweep one area of the tree (area mode). Produces a ranked report
  for Ben to pick from, then one PR with a commit per picked finding, and
  updates the ledger.
---

# Unplanned-city sweep

A city that grew without a plan works street by street and makes no sense from the air. A run
of PRs does the same: each was right alone, and the drift is between them. This sweep reads them
from the air.

The output is a **ranked report first**. Ben picks; the picked findings become one PR with a
commit each; the rest go to the ledger, `docs/plans/UNPLANNED_CITY_LEDGER.md`. "Nothing worth
doing" is an acceptable report.

## 1. Pick the mode

- **Window.** Read everything merged since the ledger's newest end commit, or the PRs Ben names.
  Find the range with `git log --oneline --merges <end>..origin/staging` (after a squash
  promotion: `gh pr list --state merged --base staging`), then read each PR body and the combined
  diff (`git diff <end>..origin/staging`). A fix-later list is a lead: check each item against the tree.
- **Area.** One of `py`, `js`, `css`, `templates`, read across the whole tree. Start from the
  ledger's untriaged list for that area.

Branch from `origin/staging` before changing anything.

## 2. Read as one design

Apply the unplanned-city litmus to the window as a whole, not per commit:

- prose (docstrings, runbooks, comments, CLAUDE.md) still describing an earlier step's behavior
- a later step putting a silent or untested path on the default route
- the one branch a later step's assumptions rest on being the untested one
- a new route or view covered only by a route-map pin

## 3. Run the inventory

```bash
scripts/sweep_inventory.py --since <end-commit> --top 30   # window mode
scripts/sweep_inventory.py --area css --top 40             # area mode
scripts/sweep_inventory.py --area js --jscpd               # add jscpd clones (npx)
scripts/sweep_inventory.py --area docs --gh                # plans ready to retire (gh: merged PRs)
```

Every detector is a lead, not a verdict. Read the code before reporting anything it lists.
For `js` and `css`, always add `--jscpd`: in the js sweep the jscpd clone led to the bug, while
`js-dup`'s shared names were mostly short local helpers (`has`, `sync`). `js-dead` reports
`window.*` exports nothing else names and actions registered or used on one side only. jscpd
prints every pair; one whose lines straddle a `/* ==== */` banner is still banner noise. A class
styled on purpose before anything uses it goes in `CSS_KEEP` with its reason, not in a deletion.
Record the whole-tree totals line in the ledger's metrics table at the end of the sweep.

## 4. Heuristic passes

Run each pass and collect findings. The examples are real.

- **Lift.** A `_private` helper imported from another module wants a public home in the layer
  both callers can reach (`private-imports`). So does the same helper written twice
  (`dup-functions`, jscpd). Helpers too small for `dup-functions` (env readers, date parsers)
  show as one name defined in several modules (`py-dup-names`). Example: the rolling-window
  builders imported from `rolling_usage.py` into fstree, folded into `batch_charges` in #712.
- **Consolidate.** Three or more implementations of one concept go behind one facade, even at
  real refactor cost. The exception is when layer rules forbid it. Example: the bucketed caches
  behind `webapp.caching`; the usage cache was the last single-dict holdout.
- **Convention drift.** Several idioms for one thing: the leaf-versus-subtree rule exists in
  three query modules, and date arguments are parsed several ways. Pick the house idiom and
  move the others to it. Grep the idiom across the layer before proposing.
- **Bypassed helper.** A lifted helper fixes nothing until its call sites use it, and the sites
  that still hand-roll the idiom are invisible to every duplicate detector: each copy is one
  line. After any Lift, grep the raw idiom across the layer and add its pattern to
  `HELPER_BYPASS` (`helper-bypass`). Example: the filters sweep found 21 `getlist`
  comprehensions with no helper at all, and 11 flag, sort and page reads beside `read_flag` /
  `read_sort` / `read_page`, which already existed.
- **Delete.** Dead CSS classes (`css-dead`, held at zero by `test_css_dead.py`), JS functions nothing calls
  (`js-dead`), compatibility shims whose callers are gone, and options no caller passes. A
  `{% from %}` that imports a macro its source never defines is silent: Jinja hands back
  Undefined and nothing fails until a call (`template-dead-imports`; sweep 32 found one).
- **Retire plans.** A top-level `docs/plans/*.md` whose PRs have merged and that nobody has
  touched lately moves to `docs/plans/implemented/` (`plans-stale`). The detector holds back
  any plan whose `**Status:**` line says unbuilt, deferred, brainstorm, sketch or in progress,
  and it is only a lead: read the plan, and flip a stale "in review" Status line to what
  shipped. `git mv`, then fix every reference. The docs gate catches back-ticked paths in docs
  outside `docs/plans/`; grep the basename for the rest, including `.env.example`,
  `scripts/sql/*.sql`, `tests/perf/baselines.json` and other plans (the #641 triage). Run
  window mode right after the merge that lands a plan.
- **Legibility.**
  - CSS: a feature section that has outgrown its shared file, `!important`, repeated
    declaration blocks (`css-shape`), inline `style=""` (`inline-styles`), and Bootstrap 4
    class names that style nothing under 5.3 (`bs4-classes`; `thead-light` was 15 silent no-ops).
  - JS: the same function in several files, and htmx listeners spread across files (`js-dup`).
    A jscpd clone between two JS files can be two modules binding the *same markup*: grep the
    templates for the selector before calling it duplication (the js sweep's admin-card sort
    ran twice per click). Also look for `toISOString()` used as a local calendar date.
  - Prefer moving a feature's rules into its own file, as `allocations.css` did, over adding
    another section to `dashboard.css`.
  - Counts: a count badge on a row label, or over the list it heads, repeats what is on
    screen. Keep a count that describes a pane not shown (a tab, a pill) or needs action;
    a count that matters is a column (sweep 35 dropped 19).
  - Tables: a header wider than its column's figures (measure the label against the widest
    cell with a `Range`, never by eye). `.col-num` / `.col-shrink` headers wrap at their spaces
    by default, so anything that must not lead a line (a sort icon, `#`) joins its word with
    `&nbsp;`. `scripts/ui_snapshots.py --headers --layout desktop --layout mobile` over every
    page is the proof (wire-dashboard-feature §7).
  - Text: a word split across two lines marks a column narrower than its longest word
    (Bootstrap's `.card` sets `word-wrap: break-word`). Fix the layout, not the text: a nested
    card keys off its own width (`@container`), a fixed table raises its floor, a path gets
    `<wbr>` at its slashes (`path_breaks`). `ui_snapshots.py --midword --pages wraps --width 360`
    is the proof; a token with no break point (a DB URL) is the one legal hit.
  - Expanded rows: `nav-view-persistence.js` reopens a collapse after a reload only by a stable
    key. A group of rows opened by a class target needs `data-collapse-persist-id` (held by
    `test_every_collapse_has_a_persist_key`); an id built from `loop.index` reopens whichever row
    now holds that position, so key it on the entity through `dom_id` (sweep 39).
  - Modals: an alert per fact, prose restating a glossary term beside its own icon, a read-only
    pair restating the title (`modal-alerts`, ratcheted). Facts go in `.modal-facts`, help in
    `tip=` / a term, identity in `modal_title`. Open the opener first: two "modals" in the
    sweep had none (an orphan is a deletion). Prove it with `ui_snapshots.py --recipes`
    heights before and after. A dialog borrowing another page's shell, whose body IS the
    `.modal-body`, cannot have a footer: give it its own `modal_scaffold(footer_id=)` (entry 22).
- **Propagate.** List the shared pieces the window introduced: macros, chart families, JS
  modules, query helpers. For each, find an older surface doing the same job the old way. The
  sunburst started on the allocations page and then moved to job history; that is the shape to
  look for. Record candidates in the ledger even when nobody picks them. A new CSS state rule
  has the same tell: a button that mints a spinner id per row and points `hx-indicator` at
  it is hand-rolling `.busy-spinner` (`grep -n 'hx-indicator="#' templates`; sweep 32 found
  five). Two surfaces that render the same row in opposite orders (the user pickers:
  name-first on the admin forms, username-first on My Requests) are a decision for Ben, not
  a fold; present a before/after of one and record the answer.
- **Default route.** When a later step records state in an existing column or file, trace
  the *default* configuration's path through it: a lever that ships off must not clear the
  record on its way past. Example: #773's reactivation hook cleared `users.deactivate`, the
  undo's key, whether or not `LDAPSYNC_RESTORE_ON_REACTIVATE` had restored anything (sweep 19).
- **Another pod's environment.** A config card prints its own pod's env: a key set only in
  `tasks.env` shows as this pod's default (sweep 40's ticket kinds). Gate the split (`TASK_KINDS`).
- **Hosted dialogs.** A fragment is only as good as the scripts its host page loads. When a
  window puts a dashboard fragment on a page outside `dashboards/base.html` (the visitor's
  `/request` draft page hosts the My Requests review), list the `data-*` vocabularies the
  fragment uses (`data-gate-*`, `data-busy`, `data-action`) and grep the host's `<script>` list
  for each one's driver; a gate like `test_every_request_shell_host_loads_the_submit_gate` pins
  the hosts once found. And when a page offers to start an aborted flow again, trace the retry
  against every write the abort left behind: sweep 33's abort deleted the request line and left
  the minted person, so every refile stopped at `create_person`.
- **Findability.** A page nothing links to cannot be reached, and every check that passes
  can still miss that.
  - Every full-page GET route needs an inbound link from the nav registry or a template. A
    section's tab strip must not name a page the registry lacks
    (`test_every_section_tab_is_in_the_nav`).
  - A public form needs a way in from where a stranger lands: the login page and the signed-out
    navbar. It must appear only where it serves them (`nav.public_entry_points`).
  - A redirect to login must survive the second hop, which means following the login page's own
    form, not just the first 302. Sweep 34 found every login form dropping `next`.
  - A dialog that hands off to another (the sunburst to a project quick-view) must come back on
    close and on Back.
  - History must be symmetric: Forward reopens what Back closed. Walk every press after
    leaving from inside a dialog and after a reload; no press may land on a stale entry.
    Sweep 34's first prototype left a dead Back press and a Forward trap.
- **Round trips.** On a surface that runs far from its database (the CLI on Casper: ~4.5 ms per
  statement), count statements per command with a `before_cursor_execute` counter and attribute
  them to source lines before reading code. A property that loads ORM objects to answer a count
  multiplies by every `lazy='selectin'` on the loaded class. Example: sweep 20's 141 statements
  for `sam-search project`, 110 of them from `get_user_count`. Run the counts with the target
  host's environment: on HPC, `NCAR_HOST` turns on a provisioning check that walked the same
  members again, and it was invisible locally until the post-deploy re-time.
  A keyed `.filter(...).first()` never hits the identity map, so code written for one item
  and run per item in a loop re-reads the same rows, and `selectinload` cannot reach it.
  Scope a memo to the batch and seed it with one query per key kind (sweep 30,
  `sam/xras/lookups.py`).
- **Second row kind on a shared key.** When a table gains a second kind of row under a key
  another reader groups by (the action log's operator Re-check rows and `duplicate` refusals
  share the post's `action_id`), list every reader of that key and ask which kinds each one
  meant to count; a fix in one reader (#935 F1) is the lead, not the end. Sweep 38 found four
  more readers taking a Re-check as the outcome and every reader taking a `duplicate` as one.
  The fix is one predicate on the model (`XrasActionLog.is_post`) and one positive list
  (`LANDED_LOG_STATUSES`), never a per-reader literal.
- **Ratchet.** Where a fix is cheap to pin, add an equality ratchet so the city does not regrow.
  Models: `tests/unit/gates/test_css_tokens.py` (raw colors) and
  `tests/unit/gates/test_no_fstring_sql.py`. Only ratchet a count that is going down.

## 5. Report

One ranked list. For each finding, give:

| field | content |
|---|---|
| category | lift, consolidate, drift, delete, legibility, propagate, ratchet |
| where | `file:line` for each site |
| proposal | the target home or shape, in one sentence |
| cost | files touched; whether a snapshot or baseline moves |
| risk | whether output, markup or a legacy API could change |

Rank by value over cost. Mark anything that changes behavior. Then stop and let Ben pick.

## 6. Do the picked work

- One branch and one PR against `staging`, with a commit per finding. Each commit passes its own
  tests.
- **If output could move**, capture it before and after and compare: a parity capture of the
  affected functions on both MySQL and Postgres. Keep throwaway capture scripts untracked under
  `utils/profiling/`. #712's capture found a real backend inconsistency that no test covered.
- **Front-end changes** get the same before/after, in a browser. Serve the old code from a
  worktree with `scripts/dev_server_alt.sh <worktree> <port>` (outbound off, own Redis DB; never
  copy a running server's env by hand) and the branch on another port. A change meant to look
  the same has two proofs, by what it does to the DOM:
  - *DOM kept* (a class swap, a CSS move): `ui_snapshots.py --styles` on both, then `--compare
    before after`: zero captures differ. A custom property that differs alone is counted, not
    failed (`--strict` fails it). A live page (status charts, a clock label) needs
    `--px-tolerance 0.05` and still differs where its content moved; leave it out or say so.
  - *DOM restructured* (markup moved onto a macro): every element path shifts, so `--compare`
    is noise. Shoot the component with `--element SELECTOR` on both, then `--compare-pixels`.

  Pin time with Playwright's `page.clock.install` for date logic. Load
  `wire-dashboard-feature` for its smoke and gates.
- **An aesthetic sweep** changes looks on purpose, so `--compare` cannot be its proof. Shoot
  `ui_snapshots.py` before and after in all six states and review them by eye. Measure contrast
  (WCAG ratio computed in the page, both themes) and spacing (`getBoundingClientRect`) rather
  than judging a scaled screenshot. Name every departure from the NCAR brand or Unity in its
  commit and in the ledger entry's deviations list.
- **Measure before claiming a speedup**, with repeats, on both backends. A change that measures
  flat is dropped and recorded, not shipped.
- Run the gates the change touches: route-map parity, chart fingerprints, CSS tokens, docs, and
  the perf tier when query counts can move.

## 7. Close out

- Add a ledger entry: mode, range or area, end commit (in area mode, the `origin/staging` commit
  the branch started from), done (with the PR), tried and dropped
  (with numbers), open items, and a metrics row from a whole-tree inventory run.
- Move the unpicked findings onto the entry's open list or the untriaged list.
- **Growth rule:** when a sweep meets a new class of problem, add the heuristic here, or a
  detector to `scripts/sweep_inventory.py` with a fixture test in
  `tests/unit/gates/test_sweep_inventory.py`, in the same PR.

## Boundaries

- The legacy-compat API blueprints (`directory_access`, `project_access`, `fstree_access`,
  `queue`, `wallclock_exemption`) take additive changes only, and their response bytes do not
  change.
- Layer rules hold: `sam` never imports `webapp`; nothing under `src/scheduling/` imports Flask,
  Click or rich; chart helper modules stay free of matplotlib
  (`tests/unit/gates/test_chart_module_boundaries.py`).
- Do not build for failures nobody has seen. A sweep removes code more often than it adds it.
- A refactor may change visuals, but say so in the commit, and regenerate chart fingerprints in
  that same commit.
- Follow the comment budget in CLAUDE.md §12. A lifted helper keeps a one-line docstring.
