"""``GET /api/v1/storage/actions``: auth, parameters, the usable gate, the actions and the schema.

The route reads through Flask-SQLAlchemy's ``db.session``: reports go into the SQLite status
tier and commit; SAM rows are committed snapshot rows. Ticket keys are covered in
``tests/unit/queries/test_storage_drift.py``, where the plan can be built by hand.
"""
import base64
from datetime import datetime, timedelta

import bcrypt
import pytest

from sam.queries import storage_drift as sd
from sam.schemas.storage_actions import (
    StorageActionSchema, StorageActionsSchema, StorageExpiryProbeSchema, StorageFilesetSchema,
    StorageHiddenSchema, StorageResourceSchema,
)
from sam.security.permissions import Permission
from sam.security.rbac_catalog import GrantDef, RoleDef, build_catalog
from webapp.utils import api_auth, rbac

URL = '/api/v1/storage/actions'
NOW = datetime.now().replace(microsecond=0)
RES = 'Campaign_Store'


def _basic(username, password):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()}


def _expired(projcode, facility, days, dirs, *, limit_tib=4.0):
    return {'projcode': projcode, 'facility': facility, 'fileset': projcode.lower(),
            'path': f'/gpfs/csfs1/univ/{projcode.lower()}', 'limit_bytes': int(limit_tib * 1024 ** 4),
            'usage_bytes': 1024 ** 4, 'files': 9, 'last_end_date': (NOW - timedelta(days=days)).isoformat(),
            'days_since_end': days, 'expired_dirs': dirs}


def _store(status_session, *, day=NOW, expired=(), hidden_active=(), **extra):
    from system_status.queries.quota_reports import upsert_report
    body = {'kind': 'quota_reconcile', 'resource': RES, 'source_key': sd.TRUSTED_SOURCES[RES],
            'snapshot_date': day.isoformat(), 'generated_at': day.isoformat(),
            'expiry_probe': {'prefix': '.expired-', 'probed': 3, 'unreadable': 1},
            'categories': {'quota_after_expiry': list(expired),
                           'hidden_while_active': list(hidden_active)}, **extra}
    body['counts'] = {k: len(v) for k, v in body['categories'].items()}
    upsert_report(status_session, {**body, 'snapshot_date': day, 'generated_at': day}, body)
    status_session.commit()
    return body


def _one(resp):
    assert resp.status_code == 200, resp.get_data(as_text=True)
    [r] = resp.get_json()['resources']
    return r


EXPIRED = [_expired('UPLN0001', 'UNIV', 200, []), _expired('UHID0001', 'UNIV', 200, ['.expired-2026-10-15']),
           _expired('UUNR0001', 'UNIV', 200, None), _expired('NPLN0001', 'NCAR', 300, []),
           _expired('UGRC0001', 'UNIV', 20, [])]


class TestAuth:

    def test_no_credentials_is_401(self, client):
        assert client.get(URL).status_code == 401

    def test_a_session_without_the_permission_is_403(self, non_admin_client):
        assert non_admin_client.get(URL).status_code == 403

    def test_a_session_holding_it_is_200(self, auth_client, status_session):
        assert auth_client.get(URL).status_code == 200


class TestDbMode:

    @pytest.fixture
    def keys(self, app, monkeypatch):
        h = bcrypt.hashpw(b'pw', bcrypt.gensalt(rounds=4)).decode()
        monkeypatch.setitem(app.config, 'API_KEYS', {'dasg': h, 'ssg': h})
        monkeypatch.setitem(app.config, 'RBAC_SOURCE', 'db')
        monkeypatch.setitem(app.config, 'RBAC_DB_TTL', 60)
        monkeypatch.setattr(rbac, '_DB_CACHE', {'at': None, 'catalog': None})
        monkeypatch.setattr(rbac, '_load_db_catalog', lambda: build_catalog(
            [RoleDef('api_systems_integration', frozenset({Permission.VIEW_PROJECTS}))],
            [GrantDef('apikey', 'ssg', role='api_systems_integration'),
             GrantDef('apikey', 'dasg', permission=Permission.VIEW_STORAGE_ACTIONS)],
            source='db'))
        api_auth._DB_KEY_CACHE.update(at=None, map={})
        api_auth._VERIFY_CACHE.clear()
        yield
        api_auth._DB_KEY_CACHE.update(at=None, map={})
        api_auth._VERIFY_CACHE.clear()

    def test_a_key_without_the_grant_is_403(self, client, keys):
        assert client.get(URL, headers=_basic('ssg', 'pw')).status_code == 403

    def test_the_granted_key_reads(self, client, keys, status_session):
        resp = client.get(URL, headers=_basic('dasg', 'pw'))
        assert resp.status_code == 200 and resp.get_json()['kind'] == 'storage_actions'


class TestParameters:

    def test_an_unknown_resource_is_400_naming_the_legal_ones(self, auth_client):
        resp = auth_client.get(URL, query_string={'resource': 'Glade'})
        assert resp.status_code == 400
        assert resp.get_json()['resources'] == sorted(sd.TRUSTED_SOURCES)

    def test_every_trusted_resource_by_default(self, auth_client, status_session):
        data = auth_client.get(URL).get_json()
        assert [r['resource'] for r in data['resources']] == list(sd.TRUSTED_SOURCES)

    def test_the_default_facilities_are_the_lever(self, auth_client, status_session, monkeypatch):
        monkeypatch.setenv(sd.FACILITIES_ENV, 'UNIV,WNA')
        _store(status_session, expired=EXPIRED)
        resp = auth_client.get(URL, query_string={'resource': RES})
        data = resp.get_json()
        assert (data['facilities'], data['facility_source']) == (['UNIV', 'WNA'], 'default')
        assert {a['projcode'] for a in _one(resp)['actions']} == {'UPLN0001'}

    def test_all_and_an_explicit_list(self, auth_client, status_session, monkeypatch):
        monkeypatch.setenv(sd.FACILITIES_ENV, 'UNIV,WNA')
        _store(status_session, expired=EXPIRED)
        every = auth_client.get(URL, query_string={'resource': RES, 'facility': 'all'})
        assert (every.get_json()['facilities'], every.get_json()['facility_source']) == ([], 'all')
        assert {a['projcode'] for a in _one(every)['actions']} == {'UPLN0001', 'NPLN0001'}
        ncar = auth_client.get(URL, query_string=[('resource', RES), ('facility', 'ncar')])
        assert ncar.get_json()['facility_source'] == 'request'
        assert [a['projcode'] for a in _one(ncar)['actions']] == ['NPLN0001']

    def test_facilities_is_an_alias(self, auth_client, status_session, monkeypatch):
        monkeypatch.setenv(sd.FACILITIES_ENV, 'UNIV,WNA')
        _store(status_session, expired=EXPIRED)
        ncar = auth_client.get(URL, query_string={'resource': RES, 'facilities': 'NCAR'})
        assert (ncar.get_json()['facilities'], ncar.get_json()['facility_source']) == (
            ['NCAR'], 'request')
        assert [a['projcode'] for a in _one(ncar)['actions']] == ['NPLN0001']

    def test_an_unknown_parameter_is_400_naming_the_legal_ones(self, auth_client):
        resp = auth_client.get(URL, query_string={'resource': RES, 'facilty': 'NCAR'})
        assert resp.status_code == 400
        assert 'facilty' in resp.get_json()['error']
        assert resp.get_json()['parameters'] == ['resource', 'facility', 'facilities']


class TestTheUsableGate:

    @pytest.mark.parametrize('kind', ['missing', 'stale', 'filtered'])
    def test_a_refused_report_lists_nothing(self, auth_client, status_session, kind):
        if kind == 'stale':
            _store(status_session, day=NOW - timedelta(days=sd.STALE_DAYS + 2), expired=EXPIRED)
        elif kind == 'filtered':
            _store(status_session, expired=EXPIRED, facilities=['UNIV'])
        r = _one(auth_client.get(URL, query_string={'resource': RES, 'facility': 'all'}))
        assert (r['usable'], r['reason']) == (False, kind)
        assert (r['actions'], r['hidden']) == ([], [])
        assert set(r['counts'].values()) == {0}


class TestTheActions:

    def test_expire_needs_the_probes_no(self, auth_client, status_session):
        _store(status_session, expired=EXPIRED)
        r = _one(auth_client.get(URL, query_string={'resource': RES, 'facility': 'all'}))
        assert r['usable'] is True and r['expiry_probe'] == {
            'prefix': '.expired-', 'probed': 3, 'unreadable': 1}
        assert [(a['action'], a['projcode']) for a in r['actions']] == [
            ('expire', 'NPLN0001'), ('expire', 'UPLN0001')]
        assert [h['projcode'] for h in r['hidden']] == ['UHID0001']
        assert r['hidden'][0]['hidden_on'] == '2026-10-15'
        assert (r['counts']['expire'], r['counts']['hidden'], r['counts']['unverified']) == (2, 1, 1)
        assert {row['resource'] for row in r['actions'] + r['hidden']} == {RES}
        up = next(a for a in r['actions'] if a['projcode'] == 'UPLN0001')
        assert (up['target_tib'], up['current_tib'], up['usage_tib'], up['days_since_end']) == (
            None, 4.0, 1.0, 200)

    def test_restore_for_an_active_projects_hidden_fileset(self, auth_client, status_session,
                                                           session):
        from sam.accounting.allocations import Allocation
        alloc = (session.query(Allocation).filter(Allocation.is_active,
                                                  Allocation.parent_allocation_id.is_(None))
                 .order_by(Allocation.allocation_id.desc()).first())
        projcode = alloc.account.project.projcode
        _store(status_session, hidden_active=[{
            **_expired(projcode, 'UNIV', 0, ['.expired-2026-03-26']),
            'allocation_id': alloc.allocation_id, 'account_id': alloc.account_id,
            'allocation_projcode': projcode}])
        r = _one(auth_client.get(URL, query_string={'resource': RES, 'facility': 'all'}))
        [a] = r['actions']
        assert (a['action'], a['projcode'], a['target_tib']) == ('restore', projcode, None)
        assert (a['hidden_on'], a['expired_dirs']) == ('2026-03-26', ['.expired-2026-03-26'])
        assert r['counts']['restore'] == 1


class TestTheSchema:
    """The schema is the wire contract: every key build_actions makes is declared, and back."""

    @pytest.fixture
    def payload(self):
        item = sd.DriftItem(resource=RES, category='quota_after_expiry', projcode='UX', state='past_grace',
                            hidden=False, filesets=[{'path': '/p', 'projcode': 'UX', 'limit_tib': 1.0}])
        hid = sd.DriftItem(resource=RES, category='quota_after_expiry', projcode='UY', state='hidden',
                           hidden=True, filesets=[{'path': '/q', 'projcode': 'UY', 'limit_tib': 1.0}])
        drift = sd.ResourceDrift(resource=RES, source='glade-json',
                                 status=sd.report_status({'snapshot_date': NOW.isoformat()}, NOW.date()),
                                 body={'expiry_probe': {'prefix': '.expired-', 'probed': 1,
                                                        'unreadable': 0}},
                                 items=[item, hid])
        return sd.build_actions([drift], frozenset(), facility_source='all', now=NOW)

    @staticmethod
    def _same(schema, row):
        assert set(schema().fields) == set(row), set(schema().fields) ^ set(row)

    def test_every_level_is_declared(self, payload):
        self._same(StorageActionsSchema, payload)
        [res] = payload['resources']
        self._same(StorageResourceSchema, res)
        self._same(StorageExpiryProbeSchema, res['expiry_probe'])
        self._same(StorageActionSchema, res['actions'][0])
        self._same(StorageFilesetSchema, res['actions'][0]['filesets'][0])
        self._same(StorageHiddenSchema, res['hidden'][0])

    def test_the_counts_name_every_action(self, payload):
        assert set(payload['resources'][0]['counts']) == set(sd.ACTIONS) | {'hidden', 'unverified'}
