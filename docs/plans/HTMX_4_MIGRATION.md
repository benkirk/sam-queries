# htmx 4 migration

**Status: parked 2026-12-02. Decision: stay on htmx 2.x. Not scheduled; reopen
when the signals below say 4.x has settled.**

The webapp vendors htmx 2.0.11 (`src/webapp/vendor_assets.py`). htmx 4.0.0
shipped 2026-08-28, and 4.0.2 is current. The 4.x line is a rewrite (`fetch()`
instead of XHR, explicit inheritance, renamed events and config). This file
records why we are not migrating yet, what in our tree a migration touches, and
what would make us start.

## Why not yet (evidence as of 2026-12-02)

- **The maintainers say there is no rush.** The 4.0.0 announcement says 2.x
  "will continue to be supported indefinitely so don't feel any pressure to
  upgrade". The announcement also says npm `latest` stays on 2.x "until some point
  in early 2027"; the registry has `latest: 2.0.11`, `next: 4.0.2`. 2.x still gets
  fixes and backports (2.0.11, 2026-11-01, backported `<hx-partial>`).
  Sources: https://four.htmx.org/announcements/2026-08-28-htmx-4.0.0-is-released,
  https://registry.npmjs.org/-/package/htmx.org/dist-tags
- **4.x patch releases still break defaults.**
  - 4.0.1 broke every swap on Chrome 124-145, and users confirmed it in
    production (htmx#4182, fixed in 4.0.2).
  - 4.0.0 stopped sending the clicked submit button's name and value (htmx#4073).
  - The compat path's `implicitInheritance` also inherited verbs and triggers in
    4.0.0 (htmx#4104).
  - 4.0.2 removed the legacy `sse-*` / `ws-*` attributes in a patch release.
- **Open at the time of this decision:**
  - htmx#4187: an `hx-on` handler blocks native submit and navigation, and
    cmd/ctrl-click on links does nothing.
  - htmx#4240: settling strips attributes set during the swap, a regression
    from 2.x.
  - htmx#4202: OOB inside `<hx-partial>` swaps in place.
- **Few have moved.** Last week's npm downloads were about 82% 2.x and 9.5% 4.x
  (https://api.npmjs.org/versions/htmx.org/last-week). The migration write-ups
  found are small or hobby apps; none are production-scale. `flask-htmx` has no
  htmx 4 support, and django-htmx offers 4 as opt-in only.

## What a migration touches here

Source for the 4.x behavior: the official guide,
https://four.htmx.org/migration-guide-htmx-4/. Our surface is about 1,400
`hx-*` attributes in `src/webapp/templates/`, 15 files under
`src/webapp/static/js/` that listen for htmx events, and server helpers in
`src/webapp/utils/htmx.py`.

| 4.x change | Where it lands in our tree | Risk |
|---|---|---|
| The `htmx-config` keys `allowEval` and `selfRequestsOnly` are removed or renamed (`mode`); eval-based features need the `hx-csp` extension | the hardening meta tag in `src/webapp/templates/dashboards/base.html` and `src/webapp/templates/register/base_register.html` (`docs/plans/implemented/CSP.md`) | **Highest.** Left alone, the hardening quietly stops applying. Rewrite it first, and prove it with a browser test. |
| 4xx/5xx responses swap by default (2.x does not swap them) | about 48 server sites return 4xx to htmx; the error toast in `src/webapp/static/js/htmx-config.js` assumes no swap | Error HTML lands inside targets. Set `noSwap` to cover 4xx/5xx, or a per-status `hx-status`. |
| `fetch()` replaces XHR, so `evt.detail.xhr` is gone | three `detail.xhr` reads: `htmx:responseError` in `src/webapp/static/js/htmx-config.js` (`evt.detail.xhr.status`), `src/webapp/static/js/modal-history.js` and `src/webapp/static/js/nav-view-persistence.js` | The toast breaks. The other two guard the read, so they go quiet instead: a dialog's reopen URL and a persisted selector stop being recorded. |
| Inheritance is explicit (`:inherited`); `hx-disinherit` is removed | `src/webapp/templates/dashboards/fragments/modal_form.html` and three `request_*_htmx.html` fragments use `hx-disinherit`, so parent attributes are relied on elsewhere | Silent: children stop picking up `hx-target`, `hx-include` and so on. |
| Every event is renamed (`htmx:config:request`, `htmx:before:swap`, `htmx:after:swap`, `htmx:after:process` …); `targetError`, `sendError` and `timeout` fold into `htmx:error` | the 15 JS files, including `layout-axis.js`, `modals.js`, `modal-history.js`, `tooltip-init.js` and `submit-gate.js` | Mechanical, but missing one fails silently. The modal-shell contract's reasoning (`targetError` asymmetry) needs re-deriving. |
| `hx-disabled-elt` becomes `hx-disable` (after the old `hx-disable` becomes `hx-ignore`) | 11 templates | Mechanical; the order of the two renames matters. |
| History drops the localStorage cache and back re-fetches the page | `hx-push-url` in `chart_bits.html` and the notification template picker; `modal-history.js` | Behavior change on back navigation. |
| `defaultSettleDelay` goes from 20 ms to 1 ms; `timeout` defaults to 60 s | layout and settle timing in `layout-axis.js` and `htmx-config.js` | Timing-sensitive code may shift. |

The `HX-Trigger` *response* header our helpers send is unchanged in 4.x. We read
only `HX-Current-URL` from requests (`src/webapp/auth/redirects.py`,
`src/webapp/dashboards/status/blueprint.py`). The template lint already forbids
`hx-on`, so htmx#4187 and the `hx-on` eval path do not reach us.

## Signals that reopen this

Revisit when most of these hold:

1. npm `latest` moves to 4.x.
2. Two consecutive 4.x releases with no default-behavior regression.
3. htmx#4187, htmx#4240 and htmx#4202 closed in a release.
4. The `htmx-2-compat` extension documents what it covers, including error
   swapping and config keys.
5. Migration reports from production-scale apps, not hobby projects.

The `update-vendored-assets` pass checks these each time it reports the htmx
major, so they get re-checked without starting the research over.

## First steps when we go

1. Run the official `upgrade-check` CLI over `src/webapp/templates/` and
   `src/webapp/static/js/`, and diff its findings against the table above.
2. Rewrite the hardening config for 4.x (`mode`, `hx-csp`). Add an e2e test that
   proves eval stays disabled and only same-origin requests are allowed. Prove it
   bites first: it should fail with the config removed.
3. Decide error swapping globally (`noSwap` covering 4xx/5xx), then port the
   `htmx:responseError` toast to the 4.x error event.
4. Convert inheritance: mark the parents we rely on with `:inherited`, rather
   than turning `implicitInheritance` on.
5. Do the event and attribute renames file by file, with the e2e suite
   (`e2e/test_console_sweep.py`, `e2e/test_pr378_regressions.py`,
   `e2e/test_facet_chips_multiselect.py`, `e2e/test_chart_expand_return.py`) after
   each.
6. Run it as its own sprint on its own branch, with a samuel-dev soak before the
   staging merge.
