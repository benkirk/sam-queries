"""Every dashboard page holds its layout from a phone to a small desktop, in both themes.

Per width and theme the sweep asserts what a squeezed viewport breaks first: the document does
not scroll sideways, the console stays quiet, and the primary navigation can still be reached
(the row of section links from 768px up, the menu button and its drawer below). Pages come from
the pinned route map, as in test_console_sweep.py. One test per (width, theme) walks every page
and reports all failures together; a page that fails is named with its measurement.

Tolerance: 1px of horizontal overflow (sub-pixel rounding of a scaled layout); nothing else.
A table or tab strip that scrolls inside its own box is not page overflow and is not counted.
"""
import pytest

from conftest import (PLUGIN_GATED, THEMES, assert_theme_applied, dashboard_page_routes,
                      set_theme)

PAGE_ROUTES = dashboard_page_routes()
OVERFLOW_TOLERANCE_PX = 1
MD = 768   # Bootstrap's md: the navbar's section links show from here up

# Phone, portrait tablet, small desktop / landscape tablet, laptop.
WIDTHS = [360, 768, 1024, 1280]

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
    found = []
    m = page.evaluate(_MEASURE)
    if m['scroll'] > m['client'] + OVERFLOW_TOLERANCE_PX:
        found.append(f'{route}: page scrolls sideways, scrollWidth {m["scroll"]} > {m["client"]}')
    if not m['shell']:   # a standalone page (invite terms, the agreement) has no site navbar by design
        pass
    elif width >= MD:
        off = [lk for lk in m['links'] if lk['left'] < -1 or lk['right'] > m['client'] + 1]
        if not m['links'] or off:
            found.append(f'{route}: navbar section links missing or off-screen ({len(m["links"])} visible, {len(off)} off)')
    elif not m['toggler']:
        found.append(f'{route}: no menu button below {MD}px')
    else:
        page.click('#menuIcon')
        try:
            page.wait_for_selector('#mobileNav.show a.mobile-nav-link',
                                   state='visible', timeout=5_000)
        except Exception:
            found.append(f'{route}: the menu drawer opened with no reachable link')
        else:
            page.click('#mobileNav .btn-close')
            page.wait_for_selector('#mobileNav.show', state='detached', timeout=5_000)
    return found


@pytest.mark.timeout(400)
@pytest.mark.parametrize('theme', THEMES)
@pytest.mark.parametrize('width', WIDTHS)
def test_pages_hold_their_layout(page, errors, base_url, width, theme):
    page.set_viewport_size({'width': width, 'height': 900 if width >= MD else 800})
    set_theme(page, base_url, theme)
    problems = []
    for route in PAGE_ROUTES:
        errors.clear()
        response = page.goto(route)
        assert response is not None, f'no response for {route}'
        if response.status == 404 and route in PLUGIN_GATED:
            continue
        assert response.status == 200, f'{route} returned HTTP {response.status}'
        try:
            page.wait_for_load_state('networkidle', timeout=15_000)
        except Exception:
            pass
        assert_theme_applied(page, theme)
        problems += _problems(page, route, width)
        problems += [f'{route}: {entry}' for entry in errors.drain()]
    assert not problems, f'{width}px {theme}:\n' + '\n'.join(f'  {p}' for p in problems)


def test_a_wide_table_scrolls_inside_its_own_box_at_small_desktop(page):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.goto('/allocations/transactions')
    page.wait_for_selector('.main-content table.table')
    box = page.evaluate("""() => {
      const t = document.querySelector('.main-content table.table');
      return {overflowX: getComputedStyle(t).overflowX, scroll: t.scrollWidth, client: t.clientWidth,
              page: document.documentElement.scrollWidth, view: document.documentElement.clientWidth};
    }""")
    assert box['overflowX'] == 'auto', box
    assert box['page'] <= box['view'] + OVERFLOW_TOLERANCE_PX, box


def test_an_overflowing_tab_strip_opens_on_its_active_tab(page):
    page.set_viewport_size({'width': 1024, 'height': 900})
    page.goto('/admin/facilities')   # its active tab sits past the right edge
    page.wait_for_load_state('networkidle')
    box = page.evaluate("""() => {
      const s = document.querySelector('.nav-tabs');
      const sr = s.getBoundingClientRect(), a = s.querySelector('.nav-link.active').getBoundingClientRect();
      return {overflows: s.scrollWidth > s.clientWidth, left: a.left - sr.left, right: sr.right - a.right};
    }""")
    assert box['overflows'], box
    assert box['left'] >= -1 and box['right'] >= -1, box


def test_the_search_box_fits_a_phone(page):
    page.set_viewport_size({'width': 360, 'height': 800})
    page.goto('/admin/users/last-seen')
    page.wait_for_selector('.filter-search')
    box = page.evaluate("""() => {
      const r = document.querySelector('.filter-search').getBoundingClientRect();
      return {right: r.right, view: document.documentElement.clientWidth};
    }""")
    assert box['right'] <= box['view'], box
