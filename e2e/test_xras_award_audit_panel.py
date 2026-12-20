"""The request dialog's "Check award vs SAM" control, in a real browser.

The audit route reads LIVE XRAS, so every click here is answered by ``page.route``: no test
may let the request through. Needs a stack whose request dialog opens (a swept request and
outgoing XRAS configured); otherwise each test skips. Nothing asserts on a name, a request
number or a count: the local corpus is unscrubbed and this file is committed.
"""

from __future__ import annotations

import pytest

AUDIT = '**/allocations/xras_award_audit/**'
CONTROL = '#xrasModalBody button[aria-label="Check award vs SAM"]'

#: What the route answers for each outage reason: a 200 with the dialog-message markup.
OUTAGES = {
    'not_configured': 'The XRAS API is not configured on this server, so the award cannot be checked.',
    'unreachable': 'XRAS is not answering, so the award cannot be checked right now.',
    'no_catalog': 'XRAS returned no resource catalog, so its awards cannot be matched to SAM resources.',
}


def _message(text):
    return ('<h5 class="modal-title" id="xrasModalLabel" hx-swap-oob="true">Award check unavailable</h5>'
            '<div class="xras-outcome"><div><p class="xras-outcome-headline">' + text + '</p></div></div>'
            '<div class="modal-footer" id="xrasModalFooter" hx-swap-oob="true">'
            '<button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Close</button></div>')


def _open_dialog(page):
    """Open the first request's dialog from the Remediations card, or skip."""
    response = page.goto('/allocations/xras')
    assert response is not None and response.status == 200
    link = page.locator('[hx-get*="xras_request_detail"]').first
    try:
        link.wait_for(state='attached', timeout=20_000)
    except Exception:
        pytest.skip('no swept requests on this stack')
    link.click()
    page.wait_for_selector('#xrasModal.show', timeout=15_000)
    try:
        page.wait_for_selector(CONTROL, timeout=8_000)
    except Exception:
        pytest.skip('the request dialog did not render (XRAS not answering here)')


@pytest.fixture
def audit(page):
    """The audit route's calls, each answered with the not-configured outage."""
    calls = []

    def answer(route):
        calls.append(route.request.url)
        route.fulfill(status=200, content_type='text/html', body=_message(OUTAGES['not_configured']))

    page.route(AUDIT, answer)
    return calls


def test_the_control_is_inert_until_clicked(page, audit, errors):
    _open_dialog(page)
    page.wait_for_timeout(600)
    assert audit == [], 'the audit ran without a click'
    control = page.locator(CONTROL)
    assert control.get_attribute('data-bs-toggle') is None
    assert control.get_attribute('hx-trigger') is None
    control.click()
    page.wait_for_function('document.querySelector("#xrasModalBody .xras-outcome") !== null')
    assert len(audit) == 1
    assert not errors.drain(), errors.drain()


@pytest.mark.parametrize('reason', sorted(OUTAGES))
def test_an_outage_swaps_a_message_in_and_the_modal_stays_open(page, errors, reason):
    calls = []
    page.route(AUDIT, lambda route: (calls.append(1), route.fulfill(
        status=200, content_type='text/html', body=_message(OUTAGES[reason])))[1])
    _open_dialog(page)
    page.locator(CONTROL).click()
    body = page.locator('#xrasModalBody')
    body.locator('.xras-outcome-headline').wait_for(timeout=10_000)
    assert OUTAGES[reason] in body.inner_text()
    page.wait_for_timeout(500)
    assert page.locator('#xrasModal.show').count() == 1, 'the modal closed'
    assert page.locator('#xrasModal').is_visible()
    assert not errors.drain(), errors.drain()


@pytest.mark.parametrize('key', ['Enter', 'Space'])
def test_the_control_works_from_the_keyboard(page, audit, errors, key):
    _open_dialog(page)
    page.locator(CONTROL).focus()
    page.keyboard.press(key)
    page.wait_for_function('document.querySelector("#xrasModalBody .xras-outcome") !== null')
    assert len(audit) == 1
    assert page.locator('#xrasModal.show').count() == 1
    assert not errors.drain(), errors.drain()
