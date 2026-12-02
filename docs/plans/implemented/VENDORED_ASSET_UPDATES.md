# Vendored asset updates

**Status: one pass run 2026-12-02. Bootstrap 5.3.9 and htmx 2.0.11 taken; Font
Awesome, Poppins and the EULA current; htmx 4 parked in
`docs/plans/HTMX_4_MIGRATION.md`.**

The webapp serves its own copies of its front-end libraries from
`src/webapp/static/vendor/`. The CSP allows `'self'` only, so there is no CDN
fallback (`docs/plans/implemented/CSP.md`). Those copies change only when we
bump them on purpose. A pass runs the `update-vendored-assets` skill
(`.claude/skills/update-vendored-assets/SKILL.md`) across every vendored asset;
this record adds to the skill where listed under "Additions to the skill", and is
the template for the next pass.

The mechanical file swap lives in `src/webapp/static/vendor/README.md`
§ "Bumping an existing asset".

## Outcome of the 2026-12-02 pass

| Asset | Shipped → candidate | Class | Fixes a workaround? | Breaks something we rely on? | Result |
|---|---|---|---|---|---|
| Bootstrap | 5.3.8 → 5.3.9 | Safe | no | No. twbs#43319 reads `data-bs-title` / `data-bs-content` as literal strings instead of coercing `"9.90"` or `"true"`, which our `help.html` macros feed: a small fix. No `--bs-*` token change beyond `--bs-modal-width` scoped to the new `.modal-xxl`. | taken |
| htmx | 2.0.10 → 2.0.11 | Safe | no | No. Fixes OOB target lookup when the context element is detached (17 templates and three Python-built badges use `hx-swap-oob`); adds the opt-in `<hx-partial>` tag. | taken |
| Font Awesome Free | 7.3.1 | current | | | none |
| Poppins | Google Fonts v24 | current | | | none |
| NWSC user agreement | blob `5c2cca1c` | current (blob SHA matches `NCAR/HPC-Docs` main) | | | none |
| htmx 4.x | 4.0.2 | High-risk (major) | | | parked: `docs/plans/HTMX_4_MIGRATION.md` |
| Bootstrap 6 | 6.0.0-alpha.2 | pre-release | | | ignored |

Both downloads are GitHub release assets checked against the release's published
sha256 digest, then compared byte for byte with the jsdelivr npm copy. No
workaround was retired, so there is no follow-up retirement PR.

Verification: the browser checkpoints ran against two `scripts/dev_server_alt.sh`
servers (the base on one port, the branch on another) instead of samuel-dev, so
before and after ran side by side on the same data. Results are in the PR.

## Scope

`VENDOR_ASSETS` in `src/webapp/vendor_assets.py` is the source of truth.

| Asset | Registry key(s) | Upstream to check | Read most closely for |
|---|---|---|---|
| Bootstrap | `bootstrap-css`, `bootstrap-js` | GitHub `twbs/bootstrap` releases | modal, collapse, tooltip and dark-mode token changes |
| htmx | `htmx` | GitHub `bigskysoftware/htmx` releases | event order, request params, error events |
| Font Awesome Free | `fontawesome-css` | GitHub `FortAwesome/Font-Awesome` releases (Free only) | renamed or retired icons, webfont family name |
| Poppins | `poppins` | Google Fonts (the `poppins/vNN` segment of the CSS API's font URLs) | family or weight changes |
| NWSC user agreement | none (`src/webapp/register/eula.md`) | `NCAR/HPC-Docs` | any wording change |

**htmx majors.** Only an in-major (2.x) bump belongs in a pass. A 2.x release
that touches a documented workaround (dangling-target errors, GET param dedupe,
`htmx:configRequest` on chart renders) is High-risk even as a patch. A new major
stops at the report; `docs/plans/HTMX_4_MIGRATION.md` holds the 4.x decision and
the signals that reopen it.

## How a pass runs

| Phase | Skill steps | Changes repo files | Ends with |
|---|---|---|---|
| A. Investigate | 1-4, plus the EULA check | no | a report per asset |
| B. Apply | 5-7 | yes, on a branch off `staging` | one commit per applied asset |
| C. Verify and hand off | 8-9 | no | gates green, before/after snapshots, PR on request |

A **Safe** bump goes straight on to Phase B. A **High-risk** bump, or any EULA
wording change, stops after Phase A for a decision.

### Phase A: investigate

1. Confirm the inventory against `VENDOR_ASSETS`.
2. Find each asset's latest release (`gh api repos/<owner>/<repo>/releases`);
   mark it **in-major** or **major**.
3. Read each changelog from the shipped version to the candidate, against the
   skill's workaround table and its step-3 `rg` sweep. For a Bootstrap minor,
   diff the compiled `--bs-*` custom properties of the two `bootstrap.min.css`
   files.
4. Classify: **Safe** (in-major, touches no workaround, CSP or icon-name
   surface) or **High-risk** (a major, or touches one of those).
5. EULA without touching the tree: compare `git hash-object
   src/webapp/register/eula.md` with the `sha` that `gh api
   repos/NCAR/HPC-Docs/contents/docs/getting-started/end-user-agreement.md`
   returns. Equal means current. Otherwise run `python scripts/update_eula.py`,
   report the diff and stop.
6. Record the baseline: checkpoint 1, below.

### Phase B: apply

Invariants:
- Download the publisher's artifact and put its URL in the commit message.
  GitHub release assets carry a `digest` (`gh api .../releases/tags/<tag> -q
  '.assets[]'`); check it with `shasum -a 256 -c`, never by reading a hash back
  by eye. cdnjs publishes sha512; the registry records sha384 of the same bytes.
- Use a version-pinned path, update `path` and `sha384` together, delete the old
  files in the same commit, and `git add` the new files before the docs gate
  (its cited-path check sees tracked files only).
- Update the version wherever prose names it: the vendor README table,
  `CLAUDE.md` (Bootstrap), the skill's "htmx (currently …)" line and the deck
  slide in `docs/presentations/samuel/_D-security.qmd`.
- Keep the relative layouts the CSS resolves: Font Awesome's `../webfonts/` and
  the Poppins `*.woff2` files.

**Font Awesome major.** Always High-risk. Majors rename or retire glyph classes
and can change default metrics; the webfont family name is versioned, so grep it
or the two pseudo-element glyphs in `src/webapp/static/css/dashboard.css` vanish.
Build any old→new class map from the release's `icons.json`, find files by the
`fas|far|fab` prefix as well as `fa-`, and sweep `tests/` too (skill step 4).

**Poppins** (only if weights, ranges or family change): skill step 6, including
the matplotlib TTF copy in `src/webapp/static/fonts/poppins/`.

**EULA** (only if a wording change is approved): never hand-edit `eula.md`;
commit the refresh alone with the blob SHA; review for raw HTML, mkdocs-only
syntax and relative links (`docs/plans/implemented/ACCOUNT_REGISTRATION.md` § 6.2).

Shape of the change: one commit per asset, so any bump reverts alone. A
workaround a bump makes unnecessary is removed in a separate follow-up. A
workaround that must work differently under the new version blocks that bump.

### Phase C: verify and hand off

Checkpoints 4 and 5 below. Open the PR (`--base staging`) only when asked. At
rollout, run `sam-admin cache --refresh` so cached pages stop pointing at the old
filenames.

## Testing

Two tiers (`docs/plans/implemented/FRONTEND_TEST_NET.md`): the unit gates in
`tests/unit/gates/`, and the Playwright suite in `e2e/` plus a short manual pass,
which sees console errors, rendering and interaction.

The e2e tier needs the `[e2e]` extra in the conda env (`pip install
'pytest-playwright>=0.7,<0.8'`, then `python -m playwright install chromium`).
Run it as `python -m pytest -c e2e/pytest.ini e2e --base-url
http://127.0.0.1:<port>`. For side-by-side runs, `git worktree add --detach` the
base and serve each tree with `scripts/dev_server_alt.sh <tree> <port>`, with
`RATELIMIT_AUTH_LOGIN='1000 per minute'` so per-test stub logins are not
rate limited; it needs the compose `cache` (Redis) service up.

### Checkpoints

| # | When | Runs | Why |
|---|---|---|---|
| 1 | Before any file moves, on the base | full `pytest`; e2e; `scripts/ui_snapshots.py --styles --out <dir>/before` | a later failure is then the bump's |
| 2 | After each asset commit | the common gates, plus that asset's unit row | each commit reverts alone, so each stays green alone |
| 3 | After each visible asset commit | that asset's e2e and manual rows; `ui_snapshots.py --styles --out <dir>/after`, then `--compare before after` | the browser tier sees what the gates cannot |
| 4 | Branch done, before the PR | full `pytest`; e2e against the branch | the whole branch, once |
| 5 | On the PR, then after the staging merge | `browser-smoke.yaml`; then samuel-dev via the `watch-dev` skill, both themes by eye | CI's clean stack, then the real deploy path with OIDC and the Redis page cache |

Common gates (checkpoint 2):

```bash
source etc/config_env.sh
pytest tests/unit/gates/test_vendor_assets.py tests/unit/gates/test_static_assets.py \
       tests/unit/gates/test_template_csp_lint.py tests/unit/gates/test_docs.py \
       tests/unit/webapp/test_csp.py tests/unit/webapp/test_security_headers.py
```

### Per asset

| Asset | Unit gates (add to the common set) | e2e (`e2e/`) | Manual smoke (3 layouts × 2 themes) |
|---|---|---|---|
| Bootstrap | `test_modal_shell_contract.py`, `test_collapse_trigger_rows.py`, `test_action_cells_nowrap.py`, `test_css_tokens.py` | `test_console_sweep.py`, `test_issue356_collapse_rows.py`, `test_dialog_back.py`, `test_pr378_regressions.py`, `test_dark_mode.py` | stacked modals; a toggle inside an open modal; tooltips after an htmx swap; pinch-zoom on a phone; table rows in dark mode |
| htmx | `test_modal_shell_contract.py` | `test_console_sweep.py`, `test_pr378_regressions.py`, `test_facet_chips_multiselect.py`, `test_chart_expand_return.py` | filter forms (no duplicated GET params); full-page chart render at each layout |
| Font Awesome | `test_action_cells_nowrap.py` | `test_phone_wraps.py`, `test_console_sweep.py` | the two `dashboard.css` glyphs; spinners; the icon inventory on `/dev/gallery` |
| Poppins | `test_chart_fonts.py`, `tests/unit/charts/test_chart_fingerprints.py` | `test_dark_mode.py` | headings, body text, charts; a moved fingerprint regenerates in the same commit (`CHART_FINGERPRINT_REGEN=1`) |
| EULA | `tests/unit/webapp/test_account_registration.py -k "Eula or Gate"` | none | the `/register` gate in both themes, after a restart (`eula_html()` is cached per process) |

### Retiring a workaround

The follow-up that removes a workaround first adds a browser test named for the
original bug, in the pattern of `e2e/test_issue356_collapse_rows.py`. Prove it
bites: it fails on the previous library version without the workaround and
passes on the bump.

### Rollback

Each asset is one commit with its old files deleted, so `git revert` of that
commit restores the previous version, hash included. Run checkpoint 2 after any
revert.

## Additions to the skill

| This record does | Skill says | Why |
|---|---|---|
| Starts a pass only on an explicit go-ahead | nothing about starting | a pass touches the network, the tree and a dev server |
| Baseline run before any change | gates after a bump only | a failure after the bump can be blamed on it |
| Extra unit gates (static assets, CSP lint, action cells, CSS tokens, docs, chart fingerprints, EULA) | vendor, CSP and header gates, plus modal, collapse and chart fonts | each covers a surface the matching library can change |
| Named `e2e/` tests per asset | a browser smoke by hand | the suite catches console errors a manual pass misses |
| One commit per asset | delete old files in the bump's commit | each bump reverts alone |
| EULA checked by blob SHA | run the script, then `git diff` | Phase A stays read-only |
