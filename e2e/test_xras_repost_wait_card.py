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
