"""
Tests for System Status API endpoints with simplified schema-based POST.

Phase 4f port: refactored to use the `status_session` fixture (which
DELETEs all status tables on entry) instead of a per-test
`cleanup_database()` helper that opened its own engine. Both the POST
routes and the test fixture now route through Flask-SQLAlchemy's
`db.session` against the per-worker SQLite tempfile bound at
`SQLALCHEMY_BINDS['system_status']`.
"""

import json
from datetime import datetime

import pytest


from system_status import (
    DerechoStatus,
    LoginNodeStatus,
    QueueStatus,
    CasperStatus,
    CasperNodeTypeStatus,
    FilesystemStatus,
    UserProjQueueStatus,
    UserDef,
    UserLastSeen,
    ProjectCodeDef,
    QuotaReport,
)




# ============================================================================
# POST Endpoint Tests - Simplified with Nested Schema Loading
# ============================================================================

class TestDerechoPost:
    """Tests for POST /api/v1/status/derecho endpoint with nested loading."""

    def test_post_derecho_minimal(self, api_key_client, status_session):
        """Test posting minimal Derecho status data."""
        data = {
            'cpu_nodes_total': 100,
            'cpu_nodes_available': 80,
            'cpu_nodes_down': 5,
            'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10,
            'gpu_nodes_available': 8,
            'gpu_nodes_down': 0,
            'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800,
            'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0,
            'memory_allocated_gb': 20000.0,
            'running_jobs': 150,
            'pending_jobs': 30,
            'active_users': 50,
        }

        response = api_key_client.post(
            '/api/v1/status/derecho',
            json=data,
            content_type='application/json',
        )

        assert response.status_code == 201
        json_data = response.get_json()
        assert json_data['success'] is True
        assert 'status_id' in json_data
        assert 'timestamp' in json_data
        assert json_data['login_node_ids'] == []
        assert json_data['queue_ids'] == []
        assert json_data['filesystem_ids'] == []

    def test_post_derecho_with_nested_objects(self, api_key_client, status_session):
        """Test posting Derecho status with all nested object types."""
        data = {
            'cpu_nodes_total': 100,
            'cpu_nodes_available': 80,
            'cpu_nodes_down': 5,
            'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10,
            'gpu_nodes_available': 8,
            'gpu_nodes_down': 0,
            'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800,
            'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0,
            'memory_allocated_gb': 20000.0,
            'running_jobs': 150,
            'pending_jobs': 30,
            'active_users': 50,
            'login_nodes': [
                {
                    'node_name': 'derecho1',
                    'available': True,
                    'user_count': 10,
                    'load_1min': 2.5,
                }
            ],
            'queues': [
                {
                    'queue_name': 'main',
                    'running_jobs': 100,
                    'pending_jobs': 20,
                }
            ],
            'filesystems': [
                {
                    'filesystem_name': 'glade',
                    'available': True,
                    'capacity_tb': 20000.0,
                }
            ]
        }

        response = api_key_client.post(
            '/api/v1/status/derecho',
            json=data,
            content_type='application/json',
        )

        assert response.status_code == 201
        json_data = response.get_json()
        assert json_data['success'] is True
        assert len(json_data['login_node_ids']) == 1
        assert len(json_data['queue_ids']) == 1
        assert len(json_data['filesystem_ids']) == 1

    def test_post_derecho_with_queue_definitions(self, api_key_client, status_session):
        """The qstat -Q roster is upserted onto the queues lookup (not stored
        as snapshot rows) — covering routing queues that never hold jobs."""
        from system_status.models.lookups import QueueDef, System

        data = {
            'timestamp': '2026-07-20 12:00:00',
            'cpu_nodes_total': 100,
            'cpu_nodes_available': 80,
            'cpu_nodes_down': 5,
            'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10,
            'gpu_nodes_available': 8,
            'gpu_nodes_down': 0,
            'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800,
            'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0,
            'memory_allocated_gb': 20000.0,
            'running_jobs': 150,
            'pending_jobs': 30,
            'active_users': 50,
            'queue_definitions': [
                {'queue_name': 'main', 'queue_type': 'Route',
                 'enabled': True, 'started': True, 'total_jobs': 12},
                {'queue_name': 'cpu', 'queue_type': 'Execution',
                 'enabled': True, 'started': True, 'total_jobs': 340},
            ],
        }

        response = api_key_client.post(
            '/api/v1/status/derecho', json=data,
            content_type='application/json',
        )

        assert response.status_code == 201
        json_data = response.get_json()
        assert json_data['success'] is True
        assert json_data['queue_definitions_applied'] == 2
        # No snapshot rows were created for the roster.
        assert json_data['queue_ids'] == []

        from datetime import datetime
        expected_ts = datetime(2026, 7, 20, 12, 0, 0)
        rows = (
            status_session.query(QueueDef)
            .join(System, QueueDef.system_id == System.system_id)
            .filter(System.name == 'derecho')
            .all()
        )
        by_name = {q.name: q for q in rows}
        assert set(by_name) == {'main', 'cpu'}
        assert by_name['main'].queue_type == 'Route'
        assert by_name['cpu'].queue_type == 'Execution'
        assert by_name['main'].last_defined_at == expected_ts
        assert by_name['cpu'].last_defined_at == expected_ts

    def test_post_derecho_with_user_project_queues(self, api_key_client, status_session):
        """Per-user/project rollups round-trip through the ingest path,
        creating denormalized UserDef / ProjectCodeDef rows on demand and
        sharing the parent's timestamp."""
        data = {
            'cpu_nodes_total': 100, 'cpu_nodes_available': 80,
            'cpu_nodes_down': 5, 'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10, 'gpu_nodes_available': 8,
            'gpu_nodes_down': 0, 'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800, 'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80, 'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0, 'memory_allocated_gb': 20000.0,
            'running_jobs': 150, 'pending_jobs': 30, 'active_users': 50,
            'queues': [
                {'queue_name': 'main', 'running_jobs': 4, 'cores_allocated': 320}
            ],
            'user_project_queues': [
                {'username': 'benkirk', 'project_code': 'SCSG0001',
                 'queue_name': 'main', 'running_jobs': 3, 'cores_allocated': 256},
                {'username': 'benkirk', 'project_code': 'SCSG0001',
                 'queue_name': 'preempt', 'pending_jobs': 1, 'cores_pending': 32},
                {'username': 'bdobbins', 'project_code': '_unknown_',
                 'queue_name': 'main', 'running_jobs': 1, 'cores_allocated': 64},
            ],
        }

        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 201, response.get_json()

        body = response.get_json()
        assert body['success'] is True
        assert len(body['user_project_queue_ids']) == 3
        assert len(body['queue_ids']) == 1

        # Lookup denormalization populated correctly.
        users = {u.username for u in status_session.query(UserDef).all()}
        assert {'benkirk', 'bdobbins'} <= users
        projects = {p.project_code for p in status_session.query(ProjectCodeDef).all()}
        assert {'SCSG0001', '_unknown_'} <= projects

        rows = status_session.query(UserProjQueueStatus).all()
        assert len(rows) == 3
        # FK ids populated, parent linkage set.
        derecho = status_session.query(DerechoStatus).one()
        for r in rows:
            assert r.derecho_status_id == derecho.status_id
            assert r.casper_status_id is None
            assert r.user_id is not None
            assert r.project_code_id is not None
            assert r.queue_id is not None
            assert r.system_id is not None
            # Shared timestamp with the parent snapshot.
            assert r.timestamp == derecho.timestamp

        # The QueueStatus row at queue 'main' shares its queue_id with the
        # UserProjQueueStatus rows at queue 'main' — a JOIN-driven sanity check.
        main_queue_status = status_session.query(QueueStatus).one()
        upq_main = [r for r in rows if r.queue_name == 'main']
        assert all(r.queue_id == main_queue_status.queue_id for r in upq_main)

    def test_post_derecho_user_project_queues_reuses_lookup_rows(
            self, api_key_client, status_session):
        """Posting twice with the same user/project doesn't duplicate Def rows."""
        base = {
            'cpu_nodes_total': 100, 'cpu_nodes_available': 80,
            'cpu_nodes_down': 5, 'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10, 'gpu_nodes_available': 8,
            'gpu_nodes_down': 0, 'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800, 'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80, 'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0, 'memory_allocated_gb': 20000.0,
            'running_jobs': 1, 'pending_jobs': 0, 'active_users': 1,
        }

        first = dict(base)
        first['timestamp'] = '2026-05-04T10:00:00'
        first['user_project_queues'] = [
            {'username': 'benkirk', 'project_code': 'SCSG0001',
             'queue_name': 'main', 'running_jobs': 1, 'cores_allocated': 64},
        ]
        r1 = api_key_client.post('/api/v1/status/derecho', json=first)
        assert r1.status_code == 201

        second = dict(base)
        second['timestamp'] = '2026-05-04T10:05:00'
        second['user_project_queues'] = [
            {'username': 'benkirk', 'project_code': 'SCSG0001',
             'queue_name': 'main', 'running_jobs': 2, 'cores_allocated': 128},
        ]
        r2 = api_key_client.post('/api/v1/status/derecho', json=second)
        assert r2.status_code == 201

        assert status_session.query(UserDef).count() == 1
        assert status_session.query(ProjectCodeDef).count() == 1
        # Counts changed between posts -> new span inserted, not extended.
        assert status_session.query(UserProjQueueStatus).count() == 2

    def test_post_derecho_coalesces_identical_counts(
            self, api_key_client, status_session):
        """Two posts with identical (user, project, queue, counts) at
        consecutive ticks -> one span with last_seen bumped, not two rows."""
        base = {
            'cpu_nodes_total': 100, 'cpu_nodes_available': 80,
            'cpu_nodes_down': 5, 'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10, 'gpu_nodes_available': 8,
            'gpu_nodes_down': 0, 'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800, 'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80, 'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0, 'memory_allocated_gb': 20000.0,
            'running_jobs': 1, 'pending_jobs': 0, 'active_users': 1,
        }
        upq = {'username': 'benkirk', 'project_code': 'SCSG0001',
               'queue_name': 'main', 'running_jobs': 1, 'cores_allocated': 64}

        first = dict(base, timestamp='2026-05-04T10:00:00',
                     user_project_queues=[dict(upq)])
        r1 = api_key_client.post('/api/v1/status/derecho', json=first)
        assert r1.status_code == 201

        second = dict(base, timestamp='2026-05-04T10:05:00',
                      user_project_queues=[dict(upq)])
        r2 = api_key_client.post('/api/v1/status/derecho', json=second)
        assert r2.status_code == 201

        # Single span survives, last_seen now at the second tick.
        rows = status_session.query(UserProjQueueStatus).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.timestamp.isoformat() == '2026-05-04T10:00:00'
        assert row.last_seen.isoformat() == '2026-05-04T10:05:00'

        # The second response's id list excludes the extended span — no
        # new id was minted.
        assert r2.get_json()['user_project_queue_ids'] == []

    def test_post_derecho_missing_required_field(self, api_key_client, status_session):
        """Test posting Derecho status with missing required field."""
        data = {
            'cpu_nodes_total': 100,
            # Missing many required fields
        }

        response = api_key_client.post(
            '/api/v1/status/derecho',
            json=data,
            content_type='application/json',
        )

        assert response.status_code == 500  # Schema validation error


class TestCasperPost:
    """Tests for POST /api/v1/status/casper endpoint with nested loading."""

    def test_post_casper_minimal(self, api_key_client, status_session):
        """Test posting minimal Casper status data."""
        data = {
            'cpu_nodes_total': 151,
            'cpu_nodes_available': 135,
            'cpu_nodes_down': 3,
            'cpu_nodes_reserved': 10,
            'cpu_cores_total': 9556,
            'cpu_cores_allocated': 3200,
            'cpu_cores_idle': 6356,
            'gpu_nodes_total': 22,
            'gpu_nodes_available': 17,
            'gpu_nodes_down': 2,
            'gpu_nodes_reserved': 3,
            'gpu_count_total': 102,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 42,
            'viz_nodes_total': 15,
            'viz_nodes_available': 15,
            'viz_nodes_down': 0,
            'viz_nodes_reserved': 0,
            'viz_count_total': 96,
            'viz_count_allocated': 4,
            'viz_count_idle': 92,
            'memory_total_gb': 112413.0,
            'memory_allocated_gb': 55826.0,
            'running_jobs': 456,
            'pending_jobs': 89,
            'active_users': 92,
        }

        response = api_key_client.post(
            '/api/v1/status/casper',
            json=data,
            content_type='application/json',
        )

        assert response.status_code == 201
        json_data = response.get_json()
        assert json_data['success'] is True
        assert 'status_id' in json_data
        assert 'timestamp' in json_data

    def test_post_casper_with_nested_objects(self, api_key_client, status_session):
        """Test posting Casper status with all nested object types."""
        data = {
            'cpu_nodes_total': 151,
            'cpu_nodes_available': 135,
            'cpu_nodes_down': 3,
            'cpu_nodes_reserved': 10,
            'cpu_cores_total': 9556,
            'cpu_cores_allocated': 3200,
            'cpu_cores_idle': 6356,
            'gpu_nodes_total': 22,
            'gpu_nodes_available': 17,
            'gpu_nodes_down': 2,
            'gpu_nodes_reserved': 3,
            'gpu_count_total': 102,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 42,
            'viz_nodes_total': 15,
            'viz_nodes_available': 15,
            'viz_nodes_down': 0,
            'viz_nodes_reserved': 0,
            'viz_count_total': 96,
            'viz_count_allocated': 4,
            'viz_count_idle': 92,
            'memory_total_gb': 112413.0,
            'memory_allocated_gb': 55826.0,
            'running_jobs': 456,
            'pending_jobs': 89,
            'active_users': 92,
            'login_nodes': [
                {
                    'node_name': 'casper1',
                    'available': True,
                    'user_count': 39,
                }
            ],
            'node_types': [
                {
                    'node_type': 'gpu-v100',
                    'nodes_total': 64,
                    'nodes_available': 42,
                }
            ],
            'queues': [
                {
                    'queue_name': 'casper',
                    'running_jobs': 200,
                }
            ],
            'filesystems': [
                {
                    'filesystem_name': 'campaign',
                    'available': True,
                }
            ]
        }

        response = api_key_client.post(
            '/api/v1/status/casper',
            json=data,
            content_type='application/json',
        )

        assert response.status_code == 201
        json_data = response.get_json()
        assert json_data['success'] is True
        assert len(json_data['login_node_ids']) == 1
        assert len(json_data['node_type_ids']) == 1
        assert len(json_data['queue_ids']) == 1
        assert len(json_data['filesystem_ids']) == 1


# ============================================================================
# GET Endpoint Tests - Verify Nested Objects Are Retrieved
# ============================================================================

class TestDerechoGet:
    """Tests for GET /api/v1/status/derecho/latest endpoint."""

    def test_get_derecho_latest(self, api_key_client, status_session):
        """Test retrieving latest Derecho status includes nested objects."""
        # Seed via the API so the route's serialization path is exercised end-to-end
        data = {
            'cpu_nodes_total': 100,
            'cpu_nodes_available': 80,
            'cpu_nodes_down': 5,
            'cpu_nodes_reserved': 15,
            'gpu_nodes_total': 10,
            'gpu_nodes_available': 8,
            'gpu_nodes_down': 0,
            'gpu_nodes_reserved': 2,
            'cpu_cores_total': 12800,
            'cpu_cores_allocated': 10000,
            'cpu_cores_idle': 2800,
            'gpu_count_total': 80,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 20,
            'memory_total_gb': 25600.0,
            'memory_allocated_gb': 20000.0,
            'running_jobs': 150,
            'pending_jobs': 30,
            'active_users': 50,
            'login_nodes': [
                {
                    'node_name': 'derecho1',
                    'available': True,
                    'user_count': 11,
                    'node_type': 'cpu',
                },
                {
                    'node_name': 'derecho2',
                    'available': True,
                    'user_count': 12,
                    'node_type': 'cpu',
                },
            ],
        }
        api_key_client.post('/api/v1/status/derecho', json=data)

        response = api_key_client.get('/api/v1/status/derecho/latest')

        assert response.status_code == 200
        data = response.get_json()

        assert data['cpu_nodes_total'] == 100
        assert data['running_jobs'] == 150
        assert 'timestamp' in data

        assert 'login_nodes' in data
        assert len(data['login_nodes']) == 2
        # Order is not guaranteed, find by name
        node1 = next((n for n in data['login_nodes'] if n['node_name'] == 'derecho1'), None)
        assert node1 is not None
        assert node1['user_count'] == 11

    def test_get_derecho_no_data(self, api_key_client, status_session):
        """Test retrieving Derecho status when no data exists."""
        # status_session fixture pre-cleans, so nothing has been seeded
        response = api_key_client.get('/api/v1/status/derecho/latest')

        assert response.status_code == 404
        data = response.get_json()
        assert 'message' in data


class TestCasperGet:
    """Tests for GET /api/v1/status/casper/latest endpoint."""

    def test_get_casper_latest(self, api_key_client, status_session):
        """Test retrieving latest Casper status includes nested objects."""
        data = {
            'cpu_nodes_total': 151,
            'cpu_nodes_available': 135,
            'cpu_nodes_down': 3,
            'cpu_nodes_reserved': 10,
            'cpu_cores_total': 9556,
            'cpu_cores_allocated': 3200,
            'cpu_cores_idle': 6356,
            'gpu_nodes_total': 22,
            'gpu_nodes_available': 17,
            'gpu_nodes_down': 2,
            'gpu_nodes_reserved': 3,
            'gpu_count_total': 102,
            'gpu_count_allocated': 60,
            'gpu_count_idle': 42,
            'viz_nodes_total': 15,
            'viz_nodes_available': 15,
            'viz_nodes_down': 0,
            'viz_nodes_reserved': 0,
            'viz_count_total': 96,
            'viz_count_allocated': 4,
            'viz_count_idle': 92,
            'memory_total_gb': 112413.0,
            'memory_allocated_gb': 55826.0,
            'running_jobs': 456,
            'pending_jobs': 89,
            'active_users': 92,
            'login_nodes': [
                {
                    'node_name': 'casper1',
                    'available': True,
                    'user_count': 39,
                    'node_type': 'cpu',
                }
            ],
            'node_types': [
                {
                    'node_type': 'gpu-v100',
                    'nodes_total': 64,
                    'nodes_available': 42,
                }
            ]
        }
        api_key_client.post('/api/v1/status/casper', json=data)

        response = api_key_client.get('/api/v1/status/casper/latest')

        assert response.status_code == 200
        data = response.get_json()

        assert data['cpu_nodes_total'] == 151
        assert data['gpu_nodes_total'] == 22
        assert data['running_jobs'] == 456

        assert 'login_nodes' in data
        assert len(data['login_nodes']) == 1
        assert data['login_nodes'][0]['node_name'] == 'casper1'

        assert 'node_types' in data
        assert len(data['node_types']) == 1
        assert data['node_types'][0]['node_type'] == 'gpu-v100'


# ============================================================================
# Error-path coverage — timestamp parsing, reservation upsert, ingest exceptions
# ============================================================================

# Minimal valid Derecho payload reused by error-path tests below.
_DERECHO_MINIMAL = {
    'cpu_nodes_total': 100,
    'cpu_nodes_available': 80,
    'cpu_nodes_down': 5,
    'cpu_nodes_reserved': 15,
    'gpu_nodes_total': 10,
    'gpu_nodes_available': 8,
    'gpu_nodes_down': 0,
    'gpu_nodes_reserved': 2,
    'cpu_cores_total': 12800,
    'cpu_cores_allocated': 10000,
    'cpu_cores_idle': 2800,
    'gpu_count_total': 80,
    'gpu_count_allocated': 60,
    'gpu_count_idle': 20,
    'memory_total_gb': 25600.0,
    'memory_allocated_gb': 20000.0,
    'running_jobs': 150,
    'pending_jobs': 30,
    'active_users': 50,
}


class TestTimestampParsing:
    """Cover the _validate_timestamp branches that were previously untested."""

    def test_post_invalid_timestamp_format_returns_400(self, api_key_client, status_session):
        """Garbage timestamp -> ValueError raised by _validate_timestamp -> 400."""
        data = dict(_DERECHO_MINIMAL, timestamp='not-a-real-timestamp')
        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 400
        body = response.get_json()
        assert 'error' in body
        assert 'timestamp' in body['error'].lower()

    def test_post_iso_timestamp_with_z_suffix_accepted(self, api_key_client, status_session):
        """ISO format with trailing 'Z' -> normalized to '+00:00' and accepted."""
        data = dict(_DERECHO_MINIMAL, timestamp='2099-01-15T10:30:00Z')
        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 201

    def test_post_legacy_format_timestamp_accepted(self, api_key_client, status_session):
        """The 'YYYY-MM-DD HH:MM:SS' fallback path in _validate_timestamp."""
        data = dict(_DERECHO_MINIMAL, timestamp='2099-01-15 10:30:00')
        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 201


class TestReservationsUpsert:
    """_handle_reservations: insert path on first POST, update path on second."""

    _RESV = {
        'reservation_name': 'test_resv_alpha',
        'description': 'Allocated to test team',
        'start_time': '2099-02-01T00:00:00',
        'end_time': '2099-02-02T00:00:00',
        'node_count': 4,
        'partition': 'main',
    }

    def test_reservations_insert_then_update(self, api_key_client, status_session):
        """First POST creates the reservation; second POST with the same
        (system_name, reservation_name) updates it in place."""
        # Insert
        data = dict(_DERECHO_MINIMAL, reservations=[self._RESV])
        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 201
        first = response.get_json()
        assert 'reservation_ids' in first
        assert len(first['reservation_ids']) == 1
        original_id = first['reservation_ids'][0]

        # Update — same name, different description/end_time
        updated = dict(self._RESV, description='Updated description', node_count=8)
        data = dict(_DERECHO_MINIMAL, reservations=[updated])
        response = api_key_client.post('/api/v1/status/derecho', json=data)
        assert response.status_code == 201
        second = response.get_json()
        # Same reservation_id is reused — that's the upsert contract
        assert second['reservation_ids'] == [original_id]

        # Confirm the row reflects the updated values via the GET endpoint
        from system_status import ResourceReservation
        from webapp.extensions import db
        resv = db.session.get(ResourceReservation, original_id)
        assert resv.description == 'Updated description'
        assert resv.node_count == 8


class TestIngestErrorHandling:
    """Cover the generic exception arm in _ingest_system_status."""

    def test_post_empty_json_body_returns_400(self, api_key_client, status_session):
        """An explicit JSON null body -> request.get_json() returns None ->
        route returns 400 ('JSON body required')."""
        response = api_key_client.post(
            '/api/v1/status/derecho',
            data='null',
            content_type='application/json',
        )
        assert response.status_code == 400
        assert 'JSON' in response.get_json()['error']

    def test_post_schema_load_failure_rolls_back(self, api_key_client, status_session):
        """A type-incompatible field (e.g. string where int is required) hits
        the generic except arm, rolls back, and returns 500."""
        bad = dict(_DERECHO_MINIMAL, cpu_nodes_total='this is not an int')
        response = api_key_client.post('/api/v1/status/derecho', json=bad)
        # The except arm catches all errors and returns 500 with 'Database error: ...'
        assert response.status_code == 500
        assert 'error' in response.get_json()


class TestOutageEndpointValidation:
    """Cover the field-validation arms of POST /api/v1/status/outage."""

    _MIN_OUTAGE = {
        'system_name': 'derecho',
        'title': 'Test outage',
        'severity': 'minor',
    }

    def test_outage_missing_required_field(self, api_key_client, status_session):
        response = api_key_client.post(
            '/api/v1/status/outage',
            json={'system_name': 'derecho'},  # missing title + severity
        )
        assert response.status_code == 400
        assert 'Missing required fields' in response.get_json()['error']

    def test_outage_invalid_severity(self, api_key_client, status_session):
        bad = dict(self._MIN_OUTAGE, severity='catastrophic')
        response = api_key_client.post('/api/v1/status/outage', json=bad)
        assert response.status_code == 400
        assert 'severity' in response.get_json()['error'].lower()

    def test_outage_invalid_start_time_format(self, api_key_client, status_session):
        bad = dict(self._MIN_OUTAGE, start_time='not-a-date')
        response = api_key_client.post('/api/v1/status/outage', json=bad)
        assert response.status_code == 400
        assert 'start_time' in response.get_json()['error']


# ============================================================================
# Last-seen ledger fed by ingest
# ============================================================================

_DERECHO_BASE = {
    'cpu_nodes_total': 100, 'cpu_nodes_available': 80, 'cpu_nodes_down': 5, 'cpu_nodes_reserved': 15,
    'gpu_nodes_total': 10, 'gpu_nodes_available': 8, 'gpu_nodes_down': 0, 'gpu_nodes_reserved': 2,
    'cpu_cores_total': 12800, 'cpu_cores_allocated': 10000, 'cpu_cores_idle': 2800,
    'gpu_count_total': 80, 'gpu_count_allocated': 60, 'gpu_count_idle': 20,
    'memory_total_gb': 25600.0, 'memory_allocated_gb': 20000.0,
    'running_jobs': 1, 'pending_jobs': 0, 'active_users': 1,
}


def _seen(session, kind, system):
    from system_status import AccessSource, System
    rows = (session.query(UserDef.username, UserLastSeen.last_seen)
            .join(UserLastSeen.user).join(UserLastSeen.source).join(AccessSource.system)
            .filter(AccessSource.kind == kind, System.name == system).all())
    return dict(rows)


class TestLastSeenIngest:

    def test_derecho_records_pbs_and_login_users(self, api_key_client, status_session):
        data = dict(_DERECHO_BASE, timestamp='2026-09-27T15:00:00',
                    user_project_queues=[
                        {'username': 'benkirk', 'project_code': 'SCSG0001',
                         'queue_name': 'main', 'running_jobs': 1, 'cores_allocated': 64},
                        {'username': 'benkirk', 'project_code': 'SCSG0001',
                         'queue_name': 'develop', 'running_jobs': 1, 'cores_allocated': 1},
                    ],
                    login_users=['benkirk', 'bdobbins'])
        resp = api_key_client.post('/api/v1/status/derecho', json=data)
        assert resp.status_code == 201, resp.get_json()

        ts = datetime(2026, 9, 27, 15, 0, 0)
        assert _seen(status_session, 'pbs', 'derecho') == {'benkirk': ts}
        assert _seen(status_session, 'login', 'derecho') == {'benkirk': ts, 'bdobbins': ts}

    def test_payload_without_login_users_still_ingests(self, api_key_client, status_session):
        resp = api_key_client.post('/api/v1/status/derecho', json=_DERECHO_BASE)
        assert resp.status_code == 201, resp.get_json()
        assert status_session.query(UserLastSeen).count() == 0

    def test_malformed_login_users_is_a_400(self, api_key_client, status_session):
        resp = api_key_client.post('/api/v1/status/derecho',
                                   json=dict(_DERECHO_BASE, login_users=['x' * 40]))
        assert resp.status_code == 400
        assert status_session.query(DerechoStatus).count() == 0

    def test_ledger_failure_does_not_cost_the_snapshot(
            self, api_key_client, status_session, monkeypatch):
        import webapp.api.v1.status as status_api

        def boom(*a, **kw):
            raise RuntimeError('ledger down')
        monkeypatch.setattr(status_api, 'record_seen', boom)
        resp = api_key_client.post('/api/v1/status/derecho',
                                   json=dict(_DERECHO_BASE, login_users=['benkirk']))
        assert resp.status_code == 201, resp.get_json()
        assert status_session.query(DerechoStatus).count() == 1
        assert status_session.query(UserLastSeen).count() == 0

    def test_jupyterhub_uses_last_activity_clamped_to_the_snapshot(
            self, api_key_client, status_session):
        resp = api_key_client.post('/api/v1/status/jupyterhub', json={
            'timestamp': '2026-09-27T15:00:00',
            'active_users': 3, 'active_sessions': 3,
            'users': [
                {'name': 'benkirk', 'last_activity': '2026-09-27T14:30:00.123456Z'},
                {'name': 'bdobbins', 'last_activity': '2026-09-27T08:30:00-06:00'},
                {'name': 'skewed', 'last_activity': '2027-01-01T00:00:00Z'},
                {'name': 'idle', 'last_activity': None, 'servers': {}},
            ],
        })
        assert resp.status_code == 201, resp.get_json()
        assert _seen(status_session, 'jupyterhub', 'jupyterhub') == {
            'benkirk': datetime(2026, 9, 27, 14, 30, 0, 123456),
            'bdobbins': datetime(2026, 9, 27, 14, 30, 0),
            'skewed': datetime(2026, 9, 27, 15, 0, 0),
            'idle': datetime(2026, 9, 27, 15, 0, 0),
        }


# ============================================================================
# Quota reconcile report upload
# ============================================================================

def _quota_report(**over):
    report = {
        'kind': 'quota_reconcile', 'resource': 'Campaign_Store', 'source_key': 'glade-json',
        'source': '/glade/u/hdig/gladequota/cs_usage.json',
        'snapshot_date': '2026-11-30T01:05:10', 'generated_at': '2026-11-30T01:09:00',
        'counts': {'matched': 1, 'quota_mismatch': 0},
        'categories': {'matched': [{'projcode': 'UISU0006', 'sam_tib': 73.0}],
                       'quota_mismatch': []},
    }
    report.update(over)
    return report


class TestQuotaReconcileUpload:
    URL = '/api/v1/status/quota-reconcile'

    def test_stores_the_report_and_its_counts(self, api_key_client, status_session):
        resp = api_key_client.post(self.URL, json=_quota_report())
        assert resp.status_code == 201, resp.get_json()
        body = resp.get_json()
        assert body['created'] is True and body['report_date'] == '2026-11-30'
        row = status_session.get(QuotaReport, body['quota_report_id'])
        assert row.source_key == 'glade-json'
        assert row.snapshot_date == datetime(2026, 11, 30, 1, 5, 10)
        assert row.generated_at == datetime(2026, 11, 30, 1, 9, 0)
        assert json.loads(row.counts) == {'matched': 1, 'quota_mismatch': 0}
        assert json.loads(row.body)['categories']['matched'][0]['projcode'] == 'UISU0006'

    def test_a_reupload_of_the_same_snapshot_replaces_it(self, api_key_client, status_session):
        api_key_client.post(self.URL, json=_quota_report())
        resp = api_key_client.post(self.URL, json=_quota_report(counts={'matched': 2}))
        assert resp.status_code == 200 and resp.get_json()['created'] is False
        assert status_session.query(QuotaReport).count() == 1
        assert json.loads(status_session.query(QuotaReport).one().counts) == {'matched': 2}

    def test_another_day_or_source_is_a_new_row(self, api_key_client, status_session):
        api_key_client.post(self.URL, json=_quota_report())
        api_key_client.post(self.URL, json=_quota_report(snapshot_date='2026-12-01T01:05:00'))
        api_key_client.post(self.URL, json=_quota_report(source_key='glade'))
        assert status_session.query(QuotaReport).count() == 3

    def test_a_body_too_large_for_plain_mysql_text_is_stored(self, api_key_client, status_session):
        items = [{'projcode': f'P{i:08d}', 'path': '/gpfs/csfs1/x' * 10} for i in range(4000)]
        resp = api_key_client.post(self.URL, json=_quota_report(categories={'matched': items}))
        assert resp.status_code == 201
        assert len(status_session.query(QuotaReport).one().body) > 64 * 1024

    @pytest.mark.parametrize('bad', [
        {'kind': 'something_else'},
        {'source_key': ''},
        {'snapshot_date': 'yesterday'},
        {'snapshot_date': '2026-11-30T01:05:10Z'},
        {'counts': {'matched': 'many'}},
        {'categories': None},
    ])
    def test_rejects_a_malformed_report(self, api_key_client, status_session, bad):
        resp = api_key_client.post(self.URL, json=_quota_report(**bad))
        assert resp.status_code == 400, resp.get_json()
        assert status_session.query(QuotaReport).count() == 0

    def test_rejects_a_missing_header_field(self, api_key_client, status_session):
        report = _quota_report()
        del report['resource']
        assert api_key_client.post(self.URL, json=report).status_code == 400

    def test_latest_report_is_the_newest_snapshot_for_that_source(
            self, api_key_client, status_session):
        from system_status.queries.quota_reports import latest_report, report_body
        api_key_client.post(self.URL, json=_quota_report(snapshot_date='2026-12-01T01:05:00'))
        api_key_client.post(self.URL, json=_quota_report())
        api_key_client.post(self.URL, json=_quota_report(source_key='glade',
                                                          snapshot_date='2026-12-02T00:00:00'))
        row = latest_report(status_session, 'Campaign_Store', 'glade-json')
        assert row.report_date.isoformat() == '2026-12-01'
        assert report_body(row)['source_key'] == 'glade-json'
        assert latest_report(status_session, 'Destor', 'glade-json') is None

    def test_requires_an_api_key(self, client, status_session):
        assert client.post(self.URL, json=_quota_report()).status_code == 401
