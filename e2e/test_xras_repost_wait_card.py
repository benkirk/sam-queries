"""The XRAS Re-post Wait card, in a real browser.

Complements `tests/unit/xras/test_xras_repost_wait_card.py`: those assert what the
response carries, this asserts the collapsed section opens, its fragment loads without
console or htmx errors, and the card holds together at a phone width.

WARNING: The card is legitimately empty on a stack with no refused-then-applied posts,
so content assertions skip rather than fail there. Nothing here asserts on a request
number, a name or a count: the action log can hold real data and this file is committed.
"""

from __future__ import annotations

import pytest

SECTION = '#xras-section-repostwait'
CARD = '#alloc-xras-repost-wait'


def _open(page):
    response = page.goto('/allocations/xras')
    assert response is not None and response.status == 200
    page.click(f'button[aria-controls="{SECTION.lstrip("#")}"]')
    page.wait_for_selector(f'{CARD} .card', state='visible', timeout=30_000)
    return page.locator(CARD)


def test_the_section_is_collapsed_until_opened(page):
    page.goto('/allocations/xras')
    assert page.locator(f'{SECTION}.show').count() == 0
    assert page.locator(f'{CARD} .card').count() == 0


def test_opening_it_loads_the_card_cleanly(page, errors):
    card = _open(page)
    assert 'Re-post Wait' in card.locator('.card-header').inner_text()
    assert not errors.console, errors.console
    assert not errors.exceptions, errors.exceptions
    assert not errors.htmx(), errors.htmx()


def test_the_card_does_not_overflow_a_phone(page):
    page.set_viewport_size({'width': 390, 'height': 900})
    card = _open(page)
    if card.locator('table').count() == 0:
        pytest.skip('no refused posts in the window on this stack; nothing to measure')
    overflow = page.evaluate(
        '() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
    assert overflow <= 1


FRAGMENT = 'xras_repost_wait_fragment'
PILL = '#alloc-xras-window button[data-field="days"]'


def _counting(page):
    hits = []
    page.on('request', lambda r: hits.append(r.url) if FRAGMENT in r.url else None)
    return hits


def _click_other_pill(page):
    pills = page.locator(PILL)
    pills.first.wait_for(state='visible', timeout=15_000)
    inactive = page.locator(f'{PILL}:not(.active)').first
    inactive.click()
    page.wait_for_timeout(800)


def test_a_closed_section_never_fetches(page):
    hits = _counting(page)
    page.goto('/allocations/xras')
    page.wait_for_load_state('networkidle')
    _click_other_pill(page)
    assert hits == []


def test_an_open_section_fetches_once_then_refreshes_on_a_window_change(page):
    hits = _counting(page)
    _open(page)
    assert len(hits) == 1
    _click_other_pill(page)
    assert len(hits) == 2


def test_a_change_made_while_closed_is_fetched_at_the_next_open_only(page):
    hits = _counting(page)
    _open(page)
    page.click(f'button[aria-controls="{SECTION.lstrip("#")}"]')
    page.wait_for_selector(f'{SECTION}:not(.show)', state='attached')
    before = len(hits)
    _click_other_pill(page)
    assert len(hits) == before
    page.click(f'button[aria-controls="{SECTION.lstrip("#")}"]')
    page.wait_for_timeout(1000)
    assert len(hits) == before + 1


def test_the_open_state_is_not_remembered_across_loads(page):
    hits = _counting(page)
    _open(page)
    del hits[:]
    page.goto('/allocations/xras')
    page.wait_for_load_state('networkidle')
    assert page.locator(f'{SECTION}.show').count() == 0
    assert hits == []
