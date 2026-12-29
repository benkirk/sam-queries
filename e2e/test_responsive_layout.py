"""Every dashboard page holds its layout on a phone and a small desktop.

Per width the sweep asserts what a squeezed viewport breaks first: the document does not scroll
sideways and the primary navigation can still be reached (the row of section links from 768px
up, the menu button and its drawer below). Console errors belong to test_console_sweep.py, and
dark mode renders the same layout, so the sweep is light only. Pages come from the pinned route
map. One test per width walks every page and reports all failures together.

Tolerance: 1px of horizontal overflow (sub-pixel rounding of a scaled layout); nothing else.
A table or tab strip that scrolls inside its own box is not page overflow and is not counted.
"""
import pytest

from conftest import PLUGIN_GATED, dashboard_page_routes

PAGE_ROUTES = dashboard_page_routes()
OVERFLOW_TOLERANCE_PX = 1
MD = 768   # Bootstrap's md: the navbar's section links show from here up

# A phone and a small desktop: the two ends where a layout breaks. 768 and 1280 are in the
# targeted checks below.
WIDTHS = [360, 1024]

_MEASURE = """() => {
  const de = document.documentElement;
  const vis = (e) => !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0;
  const links = [...document.querySelectorAll('.navbar-wrapper .menu > li > a.nav-link')];
  return {
    scroll: de.scrollWidth, client: de.clientWidth,
    links: links.filter(vis).map(a => {
      const r = a.getBoundingClientRect();
      return {left: r.left, right: r.right};
    }),
    toggler: vis(document.querySelector('#menuIcon')),
    shell: !!document.querySelector('header nav.navbar'),
  };
}"""


def _problems(page, route, width):
    m = page.evaluate(_MEASURE)
    found = []
    if m['scroll'] > m['client'] + OVERFLOW_TOLERANCE_PX:
        found.append(f'{route}: page scrolls sideways, scrollWidth {m["scroll"]} > {m["client"]}')
    if not m['shell']:   # a standalone page (invite terms, the agreement) has no site navbar
        return found
    if width >= MD:
        off = [lk for lk in m['links'] if lk['left'] < -1 or lk['right'] > m['client'] + 1]
        if not m['links'] or off:
            found.append(f'{route}: navbar section links missing or off-screen '
                         f'({len(m["links"])} visible, {len(off)} off)')
    elif not m['toggler']:
        found.append(f'{route}: no menu button below {MD}px')
    else:
        page.click('#menuIcon')
        try:
            page.wait_for_selector('#mobileNav.show .accordion-button', state='visible', timeout=5_000)
        except Exception:
            found.append(f'{route}: the menu drawer opened with no section button')
        else:
            page.click('#mobileNav .btn-close')
            page.wait_for_selector('#mobileNav.show', state='detached', timeout=5_000)
    return found


@pytest.mark.parametrize('width', WIDTHS)
def test_pages_hold_their_layout(page, width):
    page.set_viewport_size({'width': width, 'height': 900 if width >= MD else 800})
    problems = []
    for route in PAGE_ROUTES:
        response = page.goto(route)
        assert response is not None, f'no response for {route}'
        if response.status == 404 and route in PLUGIN_GATED:
            continue
        assert response.status == 200, f'{route} returned HTTP {response.status}'
        try:
            page.wait_for_load_state('networkidle', timeout=15_000)
        except Exception:
            pass
        problems += _problems(page, route, width)
    assert not problems, f'{width}px:\n' + '\n'.join(f'  {p}' for p in problems)


@pytest.mark.parametrize('route', ['/allocations/transactions', '/allocations/adjustments'])
def test_a_wide_table_scrolls_inside_its_own_box_at_small_desktop(page, route):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.goto(route)
    page.wait_for_selector('.main-content .table-responsive > table.table')
    box = page.evaluate("""() => {
      const w = document.querySelector('.main-content .table-responsive');
      return {overflowX: getComputedStyle(w).overflowX,
              page: document.documentElement.scrollWidth, view: document.documentElement.clientWidth};
    }""")
    assert box['overflowX'] == 'auto', box
    assert box['page'] <= box['view'] + OVERFLOW_TOLERANCE_PX, box


@pytest.mark.parametrize('width', [768, 1024, 1280])
def test_a_tab_strip_is_marked_and_in_view_only_when_it_overflows(page, width):
    page.set_viewport_size({'width': width, 'height': 900})
    page.goto('/admin/facilities')
    page.wait_for_load_state('networkidle')
    page.wait_for_function("document.fonts.status === 'loaded'")
    box = page.evaluate("""() => {
      const s = document.querySelector('.nav-tabs');
      const sr = s.getBoundingClientRect(), a = s.querySelector('.nav-link.active').getBoundingClientRect();
      return {over: s.scrollWidth > s.clientWidth, marked: s.hasAttribute('data-overflows'),
              left: a.left - sr.left, right: sr.right - a.right};
    }""")
    assert box['over'] == box['marked'], box
    assert box['left'] >= -1 and box['right'] >= -1, box
    if box['over']:
        assert _fade_at_ends(page, '.nav-tabs') == ('set', 'none')


_FADE_AT_ENDS = """(sel) => {
  const s = document.querySelector(sel);
  const mask = () => getComputedStyle(s).maskImage;
  s.scrollLeft = 0;
  return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => {
    const start = mask();
    s.scrollLeft = s.scrollWidth;
    requestAnimationFrame(() => requestAnimationFrame(() => r([start, mask(), s.scrollWidth - s.clientWidth])));
  })));
}"""

# A strip scrolled fully right has nothing beyond it, so the fade must not cover its last tab.
def _fade_at_ends(page, sel):
    start, end, over = page.evaluate(_FADE_AT_ENDS, sel)
    assert over > 1, f'{sel} does not overflow ({over}px)'
    return ('set' if start != 'none' else 'none'), end


_HIDDEN_STRIP = """() => {
  const host = document.createElement('div');
  host.innerHTML = '<div class="tab-pane" id="e2e-hidden" style="display:none;width:300px">' +
    '<ul class="nav nav-tabs" id="e2e-strip" style="flex-wrap:nowrap;overflow-x:auto">' +
    Array.from({length: 12}, (_, i) => '<li class="nav-item"><a class="nav-link' + (i ? '' : ' active') +
      '" href="#">Long tab label ' + i + '</a></li>').join('') + '</ul></div>';
  document.querySelector('main, .main-content, body').appendChild(host);
}"""


def test_a_strip_that_starts_hidden_is_marked_when_it_is_shown(page):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.goto('/admin/facilities')
    page.wait_for_load_state('networkidle')
    page.evaluate(_HIDDEN_STRIP)
    assert page.evaluate("document.querySelector('#e2e-strip').hasAttribute('data-overflows')") is False
    page.evaluate("""() => {
      const pane = document.querySelector('#e2e-hidden');
      pane.classList.add('collapse', 'show'); pane.style.display = '';
      pane.dispatchEvent(new Event('shown.bs.collapse', {bubbles: true}));
    }""")
    assert page.evaluate("document.querySelector('#e2e-strip').hasAttribute('data-overflows')") is True
    assert _fade_at_ends(page, '#e2e-strip') == ('set', 'none')


_STRIP_HTML = ('<ul class="nav nav-tabs" id="e2e-strip2" style="flex-wrap:nowrap;overflow-x:auto;width:300px">' +
               ''.join(f'<li class="nav-item"><a class="nav-link{" active" if i == 0 else ""}" href="#">Long tab label {i}</a></li>'
                       for i in range(12)) + '</ul>')


@pytest.mark.parametrize('href', ['#GLADE_fs1_(Cheyenne)', '#', '#missing-pane'])
def test_shown_tab_with_a_non_css_id_does_not_throw_and_marks_the_strip(page, errors, href):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.goto('/admin/facilities')
    page.wait_for_load_state('networkidle')
    page.evaluate("""([href, html]) => {
      const host = document.createElement('div');
      host.innerHTML = '<a id="e2e-tab" href="' + href + '">t</a><div id="GLADE_fs1_(Cheyenne)">' + html + '</div>';
      document.body.appendChild(host);
    }""", [href, _STRIP_HTML])
    page.evaluate("document.querySelector('#e2e-tab').dispatchEvent(new Event('shown.bs.tab', {bubbles: true}))")
    page.evaluate("document.querySelector('#e2e-strip2').dispatchEvent(new Event('shown.bs.tab', {bubbles: true}))")
    assert page.evaluate("document.querySelector('#e2e-strip2').hasAttribute('data-overflows')") is True
    assert not errors.drain()


def test_a_strip_swapped_in_by_a_request_from_outside_its_target_is_marked(page, errors):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.route('**/e2e-strip-fragment*', lambda route: route.fulfill(
        status=200, content_type='text/html', body=_STRIP_HTML))
    page.goto('/admin/facilities')
    page.wait_for_load_state('networkidle')
    page.evaluate("""() => {
      const host = document.createElement('div');
      host.innerHTML = '<button id="e2e-load" hx-get="/e2e-strip-fragment" hx-target="#e2e-into">go</button>' +
                       '<div id="e2e-into"></div>';
      document.body.appendChild(host);
      htmx.process(host);
    }""")
    page.click('#e2e-load')
    page.wait_for_selector('#e2e-strip2')
    page.wait_for_function("document.querySelector('#e2e-strip2').hasAttribute('data-overflows')")
    assert not errors.drain()


def test_a_tab_strip_that_fits_keeps_its_last_tab_unfaded(page):
    page.set_viewport_size({'width': 1280, 'height': 900})
    page.goto('/allocations/projects')   # four section tabs in a 1280px page
    page.wait_for_load_state('networkidle')
    state = page.evaluate("""() => {
      const s = document.querySelector('.nav-tabs');
      return {over: s.scrollWidth > s.clientWidth, marked: s.hasAttribute('data-overflows'),
              mask: getComputedStyle(s).maskImage};
    }""")
    assert not state['over'] and not state['marked'] and state['mask'] == 'none', state


def test_the_search_box_fits_a_phone(page):
    page.set_viewport_size({'width': 360, 'height': 800})
    page.goto('/admin/users/last-seen')
    page.wait_for_selector('.filter-search')
    box = page.evaluate("""() => {
      const r = document.querySelector('.filter-search').getBoundingClientRect();
      return {right: r.right, view: document.documentElement.clientWidth};
    }""")
    assert box['right'] <= box['view'], box
