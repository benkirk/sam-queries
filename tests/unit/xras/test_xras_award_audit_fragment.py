"""The request dialog's "Check award vs SAM" fragment: gates, outages, and what it renders.

The route reads SAM through ``db.session``, so the audited cases pick a committed snapshot
allocation on an XRAS-mapped resource. XRAS is a real client whose ``_get`` is patched on the
instance; nothing leaves the process.
"""
from __future__ import annotations

from datetime import datetime

import pytest

from sam.integration.xras_api import XrasApiClient, XrasSourceUnavailable
from sam.integration.xras_api.config import XrasApiConfig
from sam.fmt import number
from sam.queries.xras_award_audit import AuditRow, AwardAudit

from _remediations_support import (  # noqa: F401
    _cache, _detail_payload, _reader, armed, configured,
)
from webapp.dashboards.allocations.xras import modals

URL = '/allocations/xras_award_audit/{}'
RID = 4242


def _client(family=(), catalog=None, fail=False, calls=None):
    """A configured XRAS read client answering from memory."""
    client = XrasApiClient(XrasApiConfig(enabled=True, api_key='test-only'))

    def fake_get(path, **_):
        if calls is not None:
            calls.append(path)
        if fail:
            raise XrasSourceUnavailable('test: XRAS down')
        if path == '/v1/resources':
            return catalog
        if path.startswith('/v1/reports/request_numbers/'):
            return list(family)
        raise AssertionError(f'unexpected XRAS read {path}')

    client._get = fake_get
    return client


def _serve(monkeypatch, client):
    monkeypatch.setattr(XrasApiClient, 'from_environment', classmethod(lambda cls, *a, **k: client))


@pytest.fixture(autouse=True)
def no_catalog_cache(monkeypatch):
    """Keep the fake catalog out of the process-wide day-long bucket."""
    from sam.integration.xras_api import cache
    monkeypatch.setattr(cache, 'cached_resources', lambda compute: compute())


@pytest.fixture
def mapped_allocation(session):
    """A live snapshot allocation on an active, XRAS-mapped resource of an active project."""
    from sam.accounting.accounts import Account
    from sam.accounting.allocations import Allocation
    from sam.integration.xras import XrasResourceRepositoryKeyResource as KeyMap
    from sam.projects.projects import Project
    from sam.resources.resources import Resource
    now = datetime.now()
    row = (session.query(Allocation, KeyMap.resource_repository_key)
           .join(Account, Account.account_id == Allocation.account_id)
           .join(Project, Project.project_id == Account.project_id)
           .join(Resource, Resource.resource_id == Account.resource_id)
           .join(KeyMap, KeyMap.resource_id == Resource.resource_id)
           .filter(Project.is_active, Resource.is_active, Allocation.is_active,
                   Allocation.deleted.is_(False), Allocation.end_date.isnot(None),
                   Allocation.start_date >= Resource.commission_date, Allocation.start_date <= now)
           .order_by(Allocation.allocation_id).first())
    if row is None:
        pytest.skip('snapshot has no live allocation on an XRAS-mapped resource')
    return row


def _line(projcode, alloc, *, action_type='New', amount=None, dated=True):
    dates = [{'allocationDateType': 'Approved',
              'beginDate': alloc.start_date.date().isoformat(),
              'endDate': alloc.end_date.date().isoformat()}] if dated else []
    return {'requestId': 1, 'requestNumber': projcode, 'actions': [{
        'actionId': 1, 'actionType': action_type, 'actionStatus': 'Approved',
        'allocationDates': dates,
        'resources': [{'resourceId': RID, 'resourceName': 'Mapped', 'type': 'Approved',
                       'amount': alloc.amount if amount is None else amount,
                       'resourceUnits': 'Core-hours'}]}]}


def _award(resource, xras, sam):
    return AuditRow(projcode='EXAM0001', xras_resource=resource, sam_resource=resource, issues=[],
                    xras_amount=xras, sam_amount=sam)


def _sam_only(resource, amount):
    return AuditRow(projcode='EXAM0001', xras_resource=None, sam_resource=resource,
                    issues=['sam_only'], sam_amount=amount)


def _synthetic(auth_client, monkeypatch, rows, **audit):
    """The fragment's body for an audit that is exactly *rows*."""
    _serve(monkeypatch, _client([{'requestNumber': 'EXAM0001'}],
                                [{'resourceId': RID, 'resourceRepositoryKey': 1}]))
    monkeypatch.setattr(modals, 'audit_awards', lambda *a, **k: AwardAudit(
        rows=rows, today=datetime.now().date(), **audit))
    return auth_client.get(URL.format('EXAM0001')).get_data(as_text=True)


def _audited(auth_client, monkeypatch, alloc, key, **line):
    projcode = alloc.account.project.projcode
    _serve(monkeypatch, _client([_line(projcode, alloc, **line)],
                                [{'resourceId': RID, 'resourceRepositoryKey': key}]))
    return auth_client.get(URL.format(projcode))


class TestGates:

    def test_anonymous_is_sent_to_login(self, client):
        assert client.get(URL.format('EXAM0001')).status_code in (301, 302, 401)

    def test_without_view_xras_is_403(self, non_admin_client):
        assert non_admin_client.get(URL.format('EXAM0001')).status_code == 403

    def test_view_xras_alone_is_403_like_the_dialog(self, view_only_client):
        assert view_only_client.get(URL.format('EXAM0001')).status_code == 403

    def test_manage_xras_is_admitted(self, auth_client, monkeypatch):
        _serve(monkeypatch, _client([], catalog=[{'resourceId': RID, 'resourceRepositoryKey': 1}]))
        assert auth_client.get(URL.format('EXAM0001')).status_code == 200


class TestOutages:

    @pytest.mark.parametrize('reason, words', [
        ('not_configured', 'not configured'),
        ('unreachable', 'not answering'),
        ('no_catalog', 'no resource catalog'),
    ])
    def test_each_reason_answers_200_with_a_warning(self, auth_client, monkeypatch, reason, words):
        if reason == 'not_configured':
            monkeypatch.delenv('XRAS_API_KEY', raising=False)
            monkeypatch.setenv('XRAS_OUTGOING_ENABLED', '0')
        elif reason == 'unreachable':
            _serve(monkeypatch, _client(fail=True))
        else:
            _serve(monkeypatch, _client([{'requestNumber': 'EXAM0001'}], catalog=[]))
        response = auth_client.get(URL.format('EXAM0001'))
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert words in body
        assert 'text-warning-emphasis' in body and 'Traceback' not in body

    def test_an_outage_is_logged_as_a_warning(self, auth_client, monkeypatch, caplog):
        _serve(monkeypatch, _client(fail=True))
        with caplog.at_level('WARNING'):
            auth_client.get(URL.format('EXAM0001'))
        assert any(r.levelname == 'WARNING' and 'award audit' in r.getMessage()
                   for r in caplog.records)

    def test_the_request_number_is_logged_escaped(self, auth_client, monkeypatch, caplog):
        _serve(monkeypatch, _client(fail=True))
        with caplog.at_level('WARNING'):
            auth_client.get(URL.format('EXAM0001%09FORGED'))
        audit_records = [r.getMessage() for r in caplog.records if 'award audit' in r.getMessage()]
        assert audit_records, 'the request never reached the log line'
        assert all('\t' not in m and '\\t' in m for m in audit_records)

    def test_an_unexpected_failure_is_a_danger_message_with_200(self, auth_client, monkeypatch):
        _serve(monkeypatch, _client([{'requestNumber': 'EXAM0001'}],
                                    [{'resourceId': RID, 'resourceRepositoryKey': 1}]))

        def boom(*a, **k):
            raise RuntimeError('boom')

        monkeypatch.setattr(modals, 'audit_awards', boom)
        response = auth_client.get(URL.format('EXAM0001'))
        body = response.get_data(as_text=True)
        assert response.status_code == 200 and 'text-danger-emphasis' in body
        assert 'boom' not in body

    def test_a_request_xras_does_not_know_is_a_200_message(self, auth_client, monkeypatch):
        _serve(monkeypatch, _client([], catalog=[{'resourceId': RID, 'resourceRepositoryKey': 1}]))
        response = auth_client.get(URL.format('NOPE9999'))
        assert response.status_code == 200
        assert 'not found' in response.get_data(as_text=True).lower()


class TestRender:

    def test_one_matching_award_reads_in_the_singular(self, auth_client, monkeypatch):
        body = _synthetic(auth_client, monkeypatch, [_award('Derecho', 10, 10)])
        assert 'The award matches SAM.' in body and 'text-success-emphasis' in body
        assert '<table' not in body

    def test_two_matching_awards_are_counted(self, auth_client, monkeypatch):
        body = _synthetic(auth_client, monkeypatch,
                          [_award('Derecho', 10, 10), _award('Casper', 5, 5)])
        assert 'All 2 awards match SAM.' in body

    def test_sam_only_rows_are_listed_and_never_counted_as_awards(self, auth_client, monkeypatch):
        rows = [_award('Derecho', 10, 10), _sam_only('Casper', 500), _sam_only('Gust', 700)]
        body = _synthetic(auth_client, monkeypatch, rows)
        assert 'text-success-emphasis' not in body
        assert 'The award matches SAM, but 2 SAM allocations have no XRAS award.' in body
        assert 'Casper' in body and 'Gust' in body and 'sam only' in body
        assert '500' in body and '700' in body

    def test_only_sam_allocations_is_the_empty_state_plus_the_list(self, auth_client, monkeypatch):
        body = _synthetic(auth_client, monkeypatch, [_sam_only('Casper', 500)])
        assert 'xras-empty' in body and 'Casper' in body
        assert 'current award' not in body

    @pytest.mark.parametrize('issue', ['project_inactive', 'renamed_pending'])
    def test_info_rows_are_listed_under_notes_with_their_tag(self, auth_client, monkeypatch, issue):
        note = AuditRow(projcode='EXAM0001', xras_resource='Casper', sam_resource='Casper',
                        issues=[issue], xras_amount=5, sam_amount=5)
        body = _synthetic(auth_client, monkeypatch, [_award('Derecho', 10, 10), note])
        assert 'Notes' in body and 'Also in SAM' not in body
        assert issue.replace('_', ' ') in body and 'Casper' in body

    def test_only_retired_awards_say_so_not_that_xras_holds_none(self, auth_client, monkeypatch):
        _serve(monkeypatch, _client([{'requestNumber': 'EXAM0001'}],
                                    [{'resourceId': RID, 'resourceRepositoryKey': 1}]))
        monkeypatch.setattr(modals, 'audit_awards', lambda *a, **k: AwardAudit(
            rows=[], today=datetime.now().date(), retired_skipped=2))
        body = auth_client.get(URL.format('EXAM0001')).get_data(as_text=True)
        assert 'Retired resources were skipped' in body
        assert 'holds no award for EXAM0001 to compare' not in body

    @pytest.mark.parametrize('skipped, words', [
        (0, None),
        (1, '1 award on retired resources was not compared.'),
        (2, '2 awards on retired resources were not compared.'),
    ])
    def test_a_match_says_what_it_skipped(self, auth_client, monkeypatch, skipped, words):
        body = _synthetic(auth_client, monkeypatch, [_award('Derecho', 10, 10)],
                          retired_skipped=skipped)
        assert 'The award matches SAM.' in body
        assert (words in body) if words else ('retired resources' not in body)

    def test_a_truncated_read_does_not_list_sam_only_rows(self, auth_client, monkeypatch):
        _serve(monkeypatch, _client([{'requestNumber': 'EXAM0001'}],
                                    [{'resourceId': RID, 'resourceRepositoryKey': 1}]))
        monkeypatch.setattr(modals, 'audit_awards', lambda *a, **k: AwardAudit(
            rows=[_award('Derecho', 10, 10), _sam_only('Casper', 500)],
            today=datetime.now().date(), complete=False))
        body = auth_client.get(URL.format('EXAM0001')).get_data(as_text=True)
        assert 'Incomplete check' in body
        assert 'Casper' not in body and 'sam only' not in body

    def test_a_mismatch_lists_xras_and_sam_amounts(self, auth_client, mapped_allocation,
                                                   monkeypatch):
        alloc, key = mapped_allocation
        response = _audited(auth_client, monkeypatch, alloc, key, amount=alloc.amount + 12345)
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert 'Amount differs' in body and '<table' in body
        assert 'match SAM' not in body
        assert number(alloc.amount + 12345, raw=True) in body
        assert number(alloc.amount, raw=True) in body

    def test_an_incomplete_read_is_a_banner_never_an_all_match(self, auth_client, mapped_allocation,
                                                              monkeypatch):
        alloc, key = mapped_allocation
        projcode = alloc.account.project.projcode
        _serve(monkeypatch, _client(catalog=[{'resourceId': RID, 'resourceRepositoryKey': key}]))
        monkeypatch.setattr(modals, 'fetch_award_lines',
                            lambda client, **kw: ([_line(projcode, alloc)], False))
        body = auth_client.get(URL.format(projcode)).get_data(as_text=True)
        assert 'incomplete' in body.lower()
        assert 'All awards match' not in body and 'match SAM' not in body

    def test_an_unknown_date_reads_as_a_dash_and_the_word_approximate(
            self, auth_client, mapped_allocation, monkeypatch):
        alloc, key = mapped_allocation
        # A Supplement on a resource no earlier action awarded: the handler picks the dates.
        response = _audited(auth_client, monkeypatch, alloc, key, action_type='Supplement',
                            amount=alloc.amount + 777)
        body = response.get_data(as_text=True)
        assert 'approximate' in body.lower()
        assert 'Begin differs' not in body and 'End differs' not in body
        assert '—' in body


class TestDialogOpen:

    def test_opening_the_dialog_offers_the_check_and_reads_no_audit(self, auth_client, armed,
                                                                    monkeypatch):
        client = _reader(monkeypatch, payload=_detail_payload())
        body = auth_client.get('/allocations/xras_request_detail/EXAM0001').get_data(as_text=True)
        assert 'Check award vs SAM' in body
        assert '/allocations/xras_award_audit/EXAM0001' in body
        client.get_resources.assert_not_called()
        tag = body.split('/allocations/xras_award_audit/EXAM0001', 1)[0].rsplit('<button', 1)[1]
        assert 'data-bs-toggle' not in tag and 'hx-trigger' not in tag
