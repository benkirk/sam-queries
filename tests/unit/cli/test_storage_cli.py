"""CliRunner tests for `sam-admin storage drift`: a report file, the filters, the stored path."""
import json
from datetime import datetime, timedelta

import pytest

from cli.cmds.admin import cli as admin
from cli.storage import commands as cmd_mod
from factories import make_account, make_allocation, make_project, make_resource, next_seq
from factories.projects import make_allocation_transaction

NOW = datetime.now().replace(microsecond=0)


@pytest.fixture
def report(mock_db_session, tmp_path):
    """A report file with one recent and one old missing-quota allocation."""
    res = make_resource(mock_db_session, resource_name=next_seq('SQCLI'))
    allocs = []
    for days in (10, 400):
        acct = make_account(mock_db_session, project=make_project(mock_db_session), resource=res)
        a = make_allocation(mock_db_session, account=acct, amount=5,
                            start_date=NOW - timedelta(days=days), end_date=NOW + timedelta(days=90))
        make_allocation_transaction(mock_db_session, allocation=a, transaction_type='NEW',
                                    transaction_amount=5, creation_time=NOW - timedelta(days=days))
        allocs.append(a)
    body = {'kind': 'quota_reconcile', 'resource': res.resource_name, 'source_key': 'glade-json',
            'snapshot_date': NOW.isoformat(),
            'categories': {'allocation_without_quota': [
                {'projcode': a.account.project.projcode, 'allocation_id': a.allocation_id,
                 'sam_tib': 5.0, 'directories': []} for a in allocs]}}
    path = tmp_path / 'report.json'
    path.write_text(json.dumps(body))
    return str(path), allocs


def _run(runner, *args):
    result = runner.invoke(admin, ['--format', 'json', 'storage', 'drift', *args])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


class TestStorageDrift:
    def test_a_report_file_lists_every_item_with_its_state(self, runner, report):
        path, (recent, old) = report
        data = _run(runner, '--report', path)
        assert data['kind'] == 'storage_drift'
        [r] = data['resources']
        states = {i['projcode']: i['state'] for i in r['items']}
        assert states == {recent.account.project.projcode: 'ticket',
                          old.account.project.projcode: 'review'}
        assert sum(r['counts']['ticket'].values()) == 1

    def test_the_state_filter(self, runner, report):
        path, (recent, _) = report
        [r] = _run(runner, '--report', path, '--state', 'ticket')['resources']
        assert [i['projcode'] for i in r['items']] == [recent.account.project.projcode]

    def test_the_facility_filter(self, runner, report):
        path, _ = report
        [r] = _run(runner, '--report', path, '--facility', 'NO_SUCH')['resources']
        assert r['items'] == []

    def test_the_rich_view_renders(self, runner, report):
        path, _ = report
        result = runner.invoke(admin, ['storage', 'drift', '--report', path])
        assert result.exit_code == 0, result.output
        assert 'Items by state and facility' in result.output

    def test_the_stored_path_carries_open_tickets_and_a_missing_report(
            self, runner, report, monkeypatch, mock_db_session):
        from sam.queries import storage_drift as sd
        path, (recent, _) = report
        body = json.load(open(path))

        def stored(self, now, only):
            drift = sd.drift_from_body(mock_db_session, body, now=now, source='glade-json')
            drift.plan.tickets = {recent.account_id: 'RC-77'}
            return [drift, sd.ResourceDrift(resource='Destor', source='desc1-json',
                                            status=sd.report_status(None, now.date()))]
        monkeypatch.setattr(cmd_mod.StorageDriftCommand, '_stored', stored)
        data = _run(runner)
        stored, missing = data['resources']
        assert {i['ticket'] for i in stored['items']} == {'RC-77', None}
        assert missing == {'resource': 'Destor', 'source': 'desc1-json', 'missing': True}

    def test_a_fresh_full_report_is_neither_stale_nor_filtered(self, runner, report):
        path, _ = report
        [r] = _run(runner, '--report', path)['resources']
        assert (r['stale'], r['filtered'], r['age_days']) == (False, None, 0)

    def test_a_filtered_or_old_report_says_so(self, runner, report, tmp_path):
        path, _ = report
        body = json.load(open(path))
        body.update(facilities=['UNIV'], snapshot_date=(NOW - timedelta(days=9)).isoformat())
        old = tmp_path / 'old.json'
        old.write_text(json.dumps(body))
        [r] = _run(runner, '--report', str(old))['resources']
        assert r['filtered'] == {'facilities': ['UNIV'], 'projects': []}
        assert (r['stale'], r['age_days']) == (True, 9)
        rich = runner.invoke(admin, ['storage', 'drift', '--report', str(old)])
        assert 'Filtered report (UNIV)' in rich.output and 'Report 9 days old' in rich.output

    def test_an_unreadable_report_is_an_error(self, runner, tmp_path):
        bad = tmp_path / 'bad.json'
        bad.write_text('{nope')
        result = runner.invoke(admin, ['storage', 'drift', '--report', str(bad)])
        assert result.exit_code == 2

    def test_a_closed_or_superseded_ticket_is_not_shown_open(
            self, runner, report, monkeypatch, mock_db_session):
        """The Ticket column is the plan's: open keys only, ``pending`` mid-filing."""
        from types import SimpleNamespace

        from sam.queries import storage_drift as sd
        path, (recent, old) = report
        body = json.load(open(path))

        def stored(self, now, only):
            drift = sd.drift_from_body(mock_db_session, body, now=now, source='glade-json')
            rows = [SimpleNamespace(account_id=recent.account_id, target_tib=5.0,
                                    ticket_key='RC-CLOSED', projcode='P', status='filed'),
                    SimpleNamespace(account_id=old.account_id, target_tib=3.0,
                                    ticket_key='RC-OLD', projcode='P', status='filed')]
            drift.plan = sd.plan_resource(drift.items, rows, closed_tickets={'RC-CLOSED'},
                                          matched_projcodes=set(), scope=frozenset())
            return [drift]
        monkeypatch.setattr(cmd_mod.StorageDriftCommand, '_stored', stored)
        [r] = _run(runner)['resources']
        assert {i['ticket'] for i in r['items']} == {None}

    def test_a_report_for_another_resource_is_an_error(self, runner, report):
        path, _ = report
        name = json.load(open(path))['resource']
        result = runner.invoke(admin, ['storage', 'drift', '--report', path,
                                       '--resource', 'Destor'])
        assert result.exit_code == 2
        assert f'the report is for {name}, not Destor' in ' '.join(result.output.split())

    def test_the_stored_path_reads_the_status_db(self, runner, report, monkeypatch,
                                                  status_session):
        """The default route: the real `_stored`, a plain Session on the status engine."""
        from sam.queries import storage_drift as sd
        from system_status.models import QuotaDriftItem, QuotaReport
        from system_status.queries.quota_reports import upsert_report
        path, (recent, old) = report
        body = {**json.load(open(path)), 'counts': {'allocation_without_quota': 2}}
        upsert_report(status_session, {**body, 'snapshot_date': NOW}, body)
        status_session.add(QuotaDriftItem(
            resource=body['resource'], account_id=recent.account_id, projcode='P',
            category='allocation_without_quota', target_tib=5.0, status='filed',
            ticket_key='RC-77', first_seen=NOW, last_seen=NOW))
        status_session.commit()
        monkeypatch.setattr(sd, 'TRUSTED_SOURCES', {body['resource']: 'glade-json'})
        monkeypatch.setattr('system_status.session.create_status_engine',
                            lambda *a, **k: (status_session.get_bind(QuotaReport), None))
        [r] = _run(runner)['resources']
        assert (r['resource'], r['source'], r['stale']) == (body['resource'], 'glade-json', False)
        assert {i['projcode']: i['ticket'] for i in r['items']} == {
            recent.account.project.projcode: 'RC-77', old.account.project.projcode: None}

    def test_hidden_active_rows_are_listed_and_filterable(self, runner, report, tmp_path,
                                                          mock_db_session):
        from cli.storage import builders
        from sam.queries import storage_drift as sd
        path, (recent, _) = report
        body = json.load(open(path))
        projcode = recent.account.project.projcode
        body['categories']['hidden_while_active'] = [{
            'projcode': projcode, 'facility': 'UNIV', 'path': '/gpfs/csfs1/univ/x',
            'limit_bytes': 1024 ** 4, 'usage_bytes': 0, 'files': 1,
            'expired_dirs': ['.expired-2026-10-15'], 'allocation_id': recent.allocation_id,
            'account_id': recent.account_id, 'allocation_projcode': projcode}]
        body['categories']['quota_after_expiry'] = [{
            'projcode': 'UHID0001', 'facility': 'UNIV', 'path': '/p', 'limit_bytes': 1024 ** 4,
            'last_end_date': (NOW - timedelta(days=200)).isoformat(),
            'expired_dirs': ['.expired-2026-03-26']}]
        hid = tmp_path / 'hidden.json'
        hid.write_text(json.dumps(body))
        [r] = _run(runner, '--report', str(hid), '--state', 'hidden_active')['resources']
        assert [(i['projcode'], i['hidden_on']) for i in r['items']] == [(projcode, '2026-10-15')]
        [r] = _run(runner, '--report', str(hid), '--state', 'hidden')['resources']
        assert [i['projcode'] for i in r['items']] == ['UHID0001']
        plain = runner.invoke(admin, ['storage', 'drift', '--report', str(hid)])
        assert 'hidden_active' in plain.output and 'UHID0001' not in plain.output
        # Review F2: the covering account's digest ticket is never shown on its restore row.
        rows = builders.resource_entry('R', 's', sd.report_status(body, NOW.date()),
                                       sd.derive(mock_db_session, body, now=NOW),
                                       {recent.account_id: 'RC-77'})['items']
        assert {(i['category'], i['ticket']) for i in rows if i['projcode'] == projcode} == {
            ('allocation_without_quota', 'RC-77'), ('hidden_while_active', None)}
        verbose = runner.invoke(admin, ['storage', 'drift', '--report', str(hid), '--verbose'])
        assert 'UHID0001' in verbose.output and 'hidden 2026-03-26' in ' '.join(verbose.output.split())
