"""HTTP tier for the XRAS re-post wait card (Allocations -> XRAS, VIEW_XRAS, read-only)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

import pytest

from sam.queries.xras_repost_wait import wait_stats

URL = '/allocations/xras_repost_wait_fragment'
ROUTE = 'webapp.dashboards.allocations.xras.card_routes.repost_wait_report'


def _group(episodes=0, applied=0, a=(), b=(), c=()):
    td = [timedelta(hours=h) for h in c]
    return {'episodes': episodes, 'applied': applied,
            'a': wait_stats(timedelta(hours=h) for h in a),
            'b': wait_stats(timedelta(hours=h) for h in b),
            'c': wait_stats(td), 'waiting': episodes - applied,
            'waiting_age': wait_stats([])}


def _episode(n, kinds=('placeholder',), applied=True):
    return {
        'request_id': n, 'request_number': f'NCAR{9000 + n}', 'action_type': 'New',
        'action_ids': [n], 'refusals': 2, 'first_refused': datetime(2031, 3, 2, 9),
        'last_refused': datetime(2031, 3, 2, 10), 'cleared_at': datetime(2031, 3, 3, 9),
        'applied_at': datetime(2031, 3, 4 + n % 20, 9) if applied else None,
        'applied_log_id': n, 'linked_by': 'action_id', 'projcode': None,
        'ticket_key': None, 'ticket_opened': None, 'repost_asked': None,
        'blockers': [{'kind': k, 'subject': 'secret-subject', 'cleared_at': None,
                      'source': None} for k in kinds],
        'hours': {'a': 24.0, 'b': 12.5, 'c': 36.5, 'age': None, 'since_cleared': None},
    }


def _report(episodes=(), waiting=()):
    applied = [e for e in episodes if e['applied_at']]
    return {
        'since': datetime(2031, 3, 1), 'until': datetime(2031, 4, 1),
        'overall': _group(len(episodes) + len(waiting), len(applied),
                          a=[24] * len(applied), b=[12.5] * len(applied),
                          c=[36.5] * len(applied)),
        'by_action_type': {'New': _group(len(episodes), len(applied), a=[24], b=[12.5], c=[36.5])},
        'by_blocker': {'placeholder': dict(
            _group(len(episodes), len(applied), a=[24], c=[36.5]),
            blockers=len(episodes), blockers_cleared=len(applied),
            blocker_a=wait_stats([timedelta(hours=24)]),
            sources={'merge_person': len(applied)})},
        'linked_by': {'action_id': len(applied), 'request_id': 0},
        'ticket': {'opened': 0, 'repost_asked': 0, 'asked_to_applied': wait_stats([])},
        'waiting': {'count': len(waiting), 'age': wait_stats([]),
                    'cleared_not_reposted': 0, 'since_cleared': wait_stats([]),
                    'oldest': waiting},
        'episodes': list(episodes) + list(waiting),
    }


def _stub(monkeypatch, report, seen=None):
    def fake(session, *, since, until=None, include_episodes=False, **_):
        if seen is not None:
            seen.update(since=since, until=until, include_episodes=include_episodes)
        return report
    monkeypatch.setattr(ROUTE, fake)


class TestAccess:
    def test_anonymous_is_redirected(self, client):
        assert client.get(URL).status_code in (302, 401)

    def test_without_view_xras_is_forbidden(self, non_admin_client):
        assert non_admin_client.get(URL).status_code == 403

    def test_view_only_may_read_it(self, view_only_client):
        """A read-only measurement: VIEW_XRAS is enough, like the neighboring cards."""
        assert view_only_client.get(URL).status_code == 200


class TestPage:
    def test_the_page_lazy_loads_the_card_in_a_collapsed_section(self, auth_client):
        body = auth_client.get('/allocations/xras').get_data(as_text=True)
        assert 'id="alloc-xras-repost-wait"' in body
        assert 'hx-get="/allocations/xras_repost_wait_fragment"' in body
        assert 'hx-trigger="xrasRepostWait"' in body
        assert 'hx-trigger="shown.bs.collapse' not in body
        assert 'id="xras-section-repostwait" class="collapse" data-no-persist' in body
        div = re.search(r'<div id="alloc-xras-repost-wait"[^>]*>', body).group(0)
        assert 'submit' not in div


class TestRender:
    def test_an_empty_window_says_what_it_cannot_see(self, auth_client, monkeypatch):
        _stub(monkeypatch, _report())
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'xras-empty-headline' in body
        assert 'No episodes first refused in this window.' in body
        assert 'still waiting' in body and 'does not mean nothing is waiting' in body
        assert '<table' not in body

    def test_populated_shows_phases_coverage_blockers_and_applied_rows(
            self, auth_client, monkeypatch):
        eps = [_episode(n) for n in range(1, 4)]
        _stub(monkeypatch, _report(eps))
        body = auth_client.get(URL).get_data(as_text=True)
        for text in ('Refused to cleared', 'Cleared to applied', 'Refused to applied',
                     'Cleared time known', 'By blocker', 'Applied episodes',
                     'placeholder', 'merge_person 3', 'NCAR9001', '12.5', '36.5'):
            assert text in body, text
        assert 'secret-subject' not in body

    def test_still_waiting_rows_are_listed_apart(self, auth_client, monkeypatch):
        waiting = [_episode(50, applied=False)]
        waiting[0]['hours'] = {'a': 24.0, 'b': None, 'c': None, 'age': 90.0,
                               'since_cleared': 66.0}
        _stub(monkeypatch, _report([_episode(1)], waiting))
        body = auth_client.get(URL).get_data(as_text=True)
        assert 'Oldest still waiting' in body
        assert 'first refused in the window only' in body
        assert 'NCAR9050' in body

    def test_applied_rows_are_capped_newest_first(self, auth_client, monkeypatch):
        monkeypatch.setattr('sam.integration.xras_api.xras_api_configured', lambda: False)
        eps = [_episode(n) for n in range(1, 41)]
        _stub(monkeypatch, _report(eps))
        body = auth_client.get(URL).get_data(as_text=True)
        found = re.findall(r'NCAR90\d\d', body)
        assert len(found) == 25
        latest = max(eps, key=lambda e: e['applied_at'])
        assert found[0] == latest['request_number']
        assert found == [e['request_number'] for e in sorted(
            eps, key=lambda e: e['applied_at'], reverse=True)[:25]]
        assert 'latest 25 of 40' in body

    def test_no_inline_script_style_or_handlers(self, auth_client, monkeypatch):
        _stub(monkeypatch, _report([_episode(1)]))
        body = auth_client.get(URL).get_data(as_text=True)
        assert '<script' not in body and '<style' not in body
        assert not re.search(r'\son[a-z]+=|hx-on', body)


class TestWindow:
    def test_default_window_is_the_shared_activity_window(self, auth_client, monkeypatch):
        seen = {}
        _stub(monkeypatch, _report(), seen)
        auth_client.get(URL)
        assert datetime.now() - seen['since'] == pytest.approx(timedelta(days=30), abs=timedelta(minutes=5))
        assert seen['include_episodes'] is True

    def test_days_and_custom_range_are_respected(self, auth_client, monkeypatch):
        seen = {}
        _stub(monkeypatch, _report(), seen)
        auth_client.get(URL + '?days=7')
        assert datetime.now() - seen['since'] == pytest.approx(timedelta(days=7), abs=timedelta(minutes=5))
        auth_client.get(URL + '?start_date=2031-03-01&end_date=2031-03-31')
        assert seen['since'] == datetime(2031, 3, 1)
        assert seen['until'].date().isoformat() == '2031-03-31'

    def test_the_scan_fallbacks_are_off_and_subjects_never_reach_the_page(
            self, auth_client, monkeypatch):
        seen = {}

        def fake(session, **kw):
            seen.update(kw)
            return _report([_episode(1)], [_episode(50, applied=False)])
        monkeypatch.setattr(ROUTE, fake)
        body = auth_client.get(URL).get_data(as_text=True)
        assert seen['scan_contracts'] is False
        assert 'secret-subject' not in body

    def test_an_open_ended_window_says_all_time(self, auth_client, monkeypatch):
        _stub(monkeypatch, _report())
        body = auth_client.get(URL + '?end_date=2031-03-31').get_data(as_text=True)
        assert 'first refusals up to' in body
        assert 'first refusals 1970' not in body

    def test_a_garbage_window_is_not_a_400(self, auth_client, monkeypatch):
        _stub(monkeypatch, _report())
        assert auth_client.get(URL + '?days=banana&start_date=zzz').status_code == 200


class TestRealRows:
    def test_refused_then_applied_rows_render_without_outbound(
            self, auth_client, app, committed_rows, monkeypatch):
        import requests
        from webapp.extensions import db
        from sam.integration.xras import XrasActionLog

        def no_network(*a, **k):
            raise AssertionError('the card must not call out')
        monkeypatch.setattr(requests.Session, 'request', no_network)

        rid = 8_800_000 + int(datetime.now().timestamp()) % 100_000
        now = datetime.now()
        with app.app_context():
            rows = []
            for when, status, http in ((now - timedelta(days=3), 'failed', 422),
                                       (now - timedelta(days=1), 'processed', 200)):
                row = XrasActionLog(
                    received_time=when, remote_actor='XRAS', raw_payload='{}', status=status,
                    http_status=http, action_type='New', request_number='NCAR8800',
                    action_id=rid, error_messages='Some unclassified refusal')
                row.request_id = rid
                db.session.add(row)
                rows.append(row)
            db.session.commit()
            for row in rows:
                committed_rows(row)
        response = auth_client.get(URL)
        assert response.status_code == 200
        assert 'Refused to applied' in response.get_data(as_text=True)
