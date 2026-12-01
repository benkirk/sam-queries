"""Tests for `sam-admin accounting --reconcile-quotas`.

Covers the GPFS quota reader, the dispatch factory, the mapping/classification
logic in `AccountingAdminCommand._run_reconcile_quotas`, and the report-only
default (no flags = no writes).
"""
import json
import subprocess
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from cli.accounting.commands import AccountingAdminCommand, QUOTA_TOLERANCE
from cli.accounting import quota_readers as qr_mod
from cli.accounting.quota_readers import (
    AcctQuotaReader, GpfsQuotaReader, LustreQuotaReader, QuotaEntry, get_quota_reader,
)
from cli.accounting.path_verifier import (
    PathVerifier, PathVerificationError, auto_detect_verifier,
)
from cli.core.context import Context
from sam.projects.projects import ProjectDirectory
from sam.resources.resources import Resource, ResourceType

from factories import (
    make_user, make_project, make_account, make_allocation,
    make_resource, make_resource_type, next_seq,
)




# GpfsQuotaReader (no DB)

class TestGpfsQuotaReader:

    def _write(self, tmp_path, data):
        p = tmp_path / 'cs_usage.json'
        p.write_text(json.dumps(data))
        return str(p)

    def test_reads_fileset_entries(self, tmp_path):
        # Real cs_usage.json sample: csg fileset = 24_696_061_952 KiB = 23 TiB.
        # (Confirmed against `df -BT /glade/campaign/cisl/csg` on derecho.)
        CSG_LIMIT_KIB = 24_696_061_952
        path = self._write(tmp_path, {
            'paths': {'csfs1': {
                'ucnn0022': '/gpfs/csfs1/univ/ucnn0022',
                'csg':      '/gpfs/csfs1/cisl/csg',
            }},
            'usage': {
                'FILESET': {
                    'ucnn0022': {'limit': '1073741824', 'usage': '100', 'files': '10'},
                    'csg':      {'limit': str(CSG_LIMIT_KIB),
                                 'usage': '5441888368', 'files': '5'},
                },
                'USR': {'someone': {'limit': 1, 'usage': 1, 'files': 1}},
            },
        })
        entries = GpfsQuotaReader(path).read()
        names = {e.fileset_name for e in entries}
        assert names == {'ucnn0022', 'csg'}   # USR excluded
        csg = next(e for e in entries if e.fileset_name == 'csg')
        assert csg.path == '/gpfs/csfs1/cisl/csg'
        # KiB -> bytes (x1024), then bytes -> TiB should land at exactly 23.0
        assert csg.limit_bytes == CSG_LIMIT_KIB * 1024
        assert csg.limit_tib == pytest.approx(23.0, rel=1e-9)

    def test_skips_zero_limit_umbrella_filesets(self, tmp_path):
        path = self._write(tmp_path, {
            'paths': {'csfs1': {'univ': '/gpfs/csfs1/univ'}},
            'usage': {'FILESET': {
                'univ': {'limit': '0', 'usage': '80', 'files': '4'},
            }, 'USR': {}},
        })
        assert GpfsQuotaReader(path).read() == []

    def test_missing_path_leaves_path_none(self, tmp_path):
        path = self._write(tmp_path, {
            'paths': {'csfs1': {}},
            'usage': {'FILESET': {
                'mystery': {'limit': '1024', 'usage': '0', 'files': '0'},
            }, 'USR': {}},
        })
        entries = GpfsQuotaReader(path).read()
        assert len(entries) == 1
        assert entries[0].path is None


class TestQuotaReaderFactory:

    def test_dispatches_campaign_store_to_gpfs(self, tmp_path):
        p = tmp_path / 'f.json'
        p.write_text('{}')
        reader = get_quota_reader('Campaign_Store', str(p))
        assert isinstance(reader, GpfsQuotaReader)

    def test_dispatches_destor_json_to_lustre(self, tmp_path):
        p = tmp_path / 'f.json'
        p.write_text('{}')
        assert isinstance(get_quota_reader('Destor', str(p)), LustreQuotaReader)

    def test_unknown_resource_raises_not_implemented(self, tmp_path):
        p = tmp_path / 'f.json'
        p.write_text('{}')
        with pytest.raises(NotImplementedError, match='Quasar'):
            get_quota_reader('Quasar', str(p))


# End-to-end reconcile (DB-backed; uses SAVEPOINT'd `session` fixture)

def _disk_resource(session, name='Campaign_Store'):
    """Get-or-create a DISK Resource with the given name."""
    existing = Resource.get_by_name(session, name)
    if existing is not None:
        return existing
    # Reuse an existing DISK ResourceType if present, else create one
    rt = session.query(ResourceType).filter_by(resource_type='DISK').first()
    if rt is None:
        rt = make_resource_type(session, resource_type='DISK')
    return make_resource(session, resource_name=name, resource_type=rt)


def _isolated_disk_resource(session, monkeypatch):
    """Create a unique DISK resource and register a GPFS quota reader for it.

    Tests that assert on write-side effects need isolation from the ~600
    pre-existing Campaign_Store allocations in the snapshot DB. A unique
    resource per test keeps the reconcile scope to just the allocations
    the test itself created.
    """
    rt = session.query(ResourceType).filter_by(resource_type='DISK').first()
    if rt is None:
        rt = make_resource_type(session, resource_type='DISK')
    name = next_seq('QRES')
    resource = make_resource(session, resource_name=name, resource_type=rt)
    # Patch the dispatch registry so get_quota_reader(name) returns a GPFS reader
    monkeypatch.setitem(qr_mod._READERS, name, GpfsQuotaReader)
    return resource


def _ctx_with_session(session):
    ctx = Context()
    ctx.session = session
    ctx.console = MagicMock()
    ctx.stderr_console = MagicMock()
    ctx.verbose = False
    return ctx


def _kib_for(tib: float) -> int:
    """Convert TiB -> KiB — the unit cs_usage.json stores quota values in."""
    return int(tib * (1024 ** 3))


def _write_quota_file(tmp_path, fileset_to_entry, paths=None):
    data = {
        'paths': {'csfs1': paths or {}},
        'usage': {'FILESET': fileset_to_entry, 'USR': {}},
    }
    p = tmp_path / 'cs_usage.json'
    p.write_text(json.dumps(data))
    return str(p)


class TestReconcileMapping:
    """Verify the projcode-vs-ProjectDirectory mapping logic."""

    def test_direct_projcode_match_identifies_matched_allocation(
        self, session, tmp_path,
    ):
        resource = _disk_resource(session)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        make_allocation(session, account=account, amount=10.0)  # 10 TiB

        fileset = project.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fileset: {
                'limit': str(_kib_for(10.0)),
                'usage': '0', 'files': '0',
            },
        }, paths={fileset: f'/gpfs/csfs1/univ/{fileset}'})

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name='Campaign_Store',
            quota_path=quota_path,
            update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 0

    def test_project_directory_match_via_mount_path(self, session, tmp_path):
        resource = _disk_resource(session)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=2.73)

        # Use a unique directory and fileset name so the quota file key
        # cannot collide with the projcode fast-path.
        fs_name = next_seq('qfs').lower()
        mount_path = f'/gpfs/csfs1/cgd/{fs_name}'
        ProjectDirectory.create(
            session,
            project_id=project.project_id,
            directory_name=mount_path,
        )

        quota_path = _write_quota_file(tmp_path, {
            fs_name: {
                'limit': str(_kib_for(2.73)),   # matches within 1%
                'usage': '0', 'files': '0',
            },
        }, paths={fs_name: mount_path})

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        # Direct inspection via the command's internals — easier than
        # parsing Rich console output.
        rc = cmd._run_reconcile_quotas(
            resource_name='Campaign_Store',
            quota_path=quota_path,
            update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 0
        # No side effects in dry-run — allocation should be unchanged
        session.refresh(alloc)
        assert alloc.amount == 2.73
        assert alloc.end_date > datetime.now()   # still active


class TestReconcileClassification:

    def test_tolerance_below_threshold_is_matched(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=100.0)
        # 0.5 % under threshold -> matched (no write)
        quota_tib = 100.5
        fileset = project.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fileset: {'limit': str(_kib_for(quota_tib)),
                      'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.amount == 100.0  # untouched — within tolerance

    def test_tolerance_above_threshold_triggers_update(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=100.0)
        quota_tib = 150.0  # 50% bigger — well over 1% tolerance
        fileset = project.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fileset: {'limit': str(_kib_for(quota_tib)),
                      'usage': '0', 'files': '0'},
        })
        # Ensure audit-trail admin user exists and is discoverable
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.amount == pytest.approx(quota_tib, rel=1e-9)

    def test_orphan_gets_end_date_set(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=5.0)
        # Quota file does NOT mention this project -> orphan
        quota_path = _write_quota_file(tmp_path, {})

        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.end_date is not None
        # Backdated to yesterday 23:59:59 so the allocation drops out of
        # is_active immediately — same-day re-runs of the tool no longer
        # show the just-deactivated row as still-orphaned.
        assert alloc.end_date.date() == date.today() - timedelta(days=1)
        assert not alloc.is_active

    def test_default_is_report_only_no_writes(self, session, tmp_path):
        """Without --update-accounting-system, even a clear mismatch
        should leave the database untouched."""
        resource = _disk_resource(session)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=5.0)

        fileset = project.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fileset: {'limit': str(_kib_for(99.0)),
                      'usage': '0', 'files': '0'},
        })

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name='Campaign_Store',
            quota_path=quota_path,
            # No flags — report-only is the default.
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.amount == 5.0   # report-only: no write

    def test_update_only_applies_mismatch_but_not_orphan(
        self, session, tmp_path, monkeypatch,
    ):
        """--update-accounting-system without --deactivate-orphaned
        should update mismatched amounts but leave orphan allocations
        active (orphans are the more destructive operation).
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        # A mismatched project (will get updated)
        proj_mm = make_project(session)
        acct_mm = make_account(session, project=proj_mm, resource=resource)
        alloc_mm = make_allocation(session, account=acct_mm, amount=1.0)
        # An orphaned project (no fileset — should NOT be deactivated)
        proj_orph = make_project(session)
        acct_orph = make_account(session, project=proj_orph, resource=resource)
        alloc_orph = make_allocation(session, account=acct_orph, amount=3.0)

        quota_path = _write_quota_file(tmp_path, {
            proj_mm.projcode.lower(): {'limit': str(_kib_for(10.0)),
                                       'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=True,
            deactivate_orphaned=False,
        )
        assert rc == 0
        session.refresh(alloc_mm)
        session.refresh(alloc_orph)
        # Mismatch fixed
        assert alloc_mm.amount == 10.0
        # Orphan untouched: still active, end_date NOT pulled forward to today.
        assert alloc_orph.is_active
        assert alloc_orph.end_date.date() != date.today()

    def test_inheriting_child_allocation_is_skipped(
        self, session, tmp_path, monkeypatch,
    ):
        """An allocation with parent_allocation_id IS NOT NULL is a
        shadow of its master. Direct mutation is forbidden, and the
        master's reconcile cascades to children automatically. The
        classifier must skip such allocations entirely so they're
        never flagged as orphan or mismatched on their own.

        Real-world example: NCGD0009 owns /gpfs/csfs1/cgd/amp and the
        master Campaign_Store allocation; P03010039 has an inheriting
        child mirroring it but no fileset of its own.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        master_proj = make_project(session)
        master_acct = make_account(session, project=master_proj, resource=resource)
        # Master matches its own fileset -> no action expected.
        master_alloc = make_allocation(session, account=master_acct, amount=100.0)

        # Inheriting child on a sibling project. No fileset of its own.
        child_proj = make_project(session)
        child_acct = make_account(session, project=child_proj, resource=resource)
        child_alloc = make_allocation(
            session, account=child_acct, amount=100.0, parent=master_alloc,
        )

        quota_path = _write_quota_file(tmp_path, {
            master_proj.projcode.lower(): {
                'limit': str(_kib_for(100.0)),
                'usage': '0', 'files': '0',
            },
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        # Run with --deactivate-orphaned: pre-fix, the inheriting child
        # would be flagged as orphan and update_allocation would raise
        # InheritingAllocationException (caught + counted as an error).
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=False,
            deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(master_alloc)
        session.refresh(child_alloc)
        # Master: untouched (matches truth, never appears as orphan)
        assert master_alloc.is_active
        # Child: also untouched — skipped before classification, so no
        # spurious deactivation, no error.
        assert child_alloc.is_active
        assert child_alloc.parent_allocation_id == master_alloc.allocation_id

    def test_deactivate_only_handles_orphan_but_not_mismatch(
        self, session, tmp_path, monkeypatch,
    ):
        """--deactivate-orphaned without --update-accounting-system
        should deactivate orphans but leave mismatched amounts untouched.
        Symmetric counterpart to test_update_only_*; the two flags are
        independent.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        proj_mm = make_project(session)
        acct_mm = make_account(session, project=proj_mm, resource=resource)
        alloc_mm = make_allocation(session, account=acct_mm, amount=1.0)
        proj_orph = make_project(session)
        acct_orph = make_account(session, project=proj_orph, resource=resource)
        alloc_orph = make_allocation(session, account=acct_orph, amount=3.0)

        quota_path = _write_quota_file(tmp_path, {
            proj_mm.projcode.lower(): {'limit': str(_kib_for(10.0)),
                                       'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=False,
            deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc_mm)
        session.refresh(alloc_orph)
        # Mismatch left alone
        assert alloc_mm.amount == 1.0
        # Orphan deactivated (end_date backdated to yesterday so the
        # row drops out of is_active immediately).
        assert alloc_orph.end_date is not None
        assert alloc_orph.end_date.date() == date.today() - timedelta(days=1)
        assert not alloc_orph.is_active


class TestReconcileInputValidation:

    def test_missing_resource_fails_cleanly(self, session, tmp_path):
        quota_path = _write_quota_file(tmp_path, {})
        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=None, quota_path=quota_path,
            update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 2

    def test_unknown_resource_fails_cleanly(self, session, tmp_path):
        quota_path = _write_quota_file(tmp_path, {})
        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name='NoSuchResource_xyz',
            quota_path=quota_path, update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 2

    def test_unsupported_resource_raises_via_factory(self, session, tmp_path):
        # Register resource in SAM but don't add a quota reader for it
        _disk_resource(session, name='Quasar')
        quota_path = _write_quota_file(tmp_path, {})
        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name='Quasar', quota_path=quota_path,
            update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 2


def test_quota_tolerance_constant():
    # Sanity: threshold matches the plan (1%)
    assert QUOTA_TOLERANCE == 0.01


# Tree-aware roll-up tests (NestedSetMixin subtree sums)

def _reconcile_dry_run(session, resource, quota_path, *, verbose=False):
    """Run a dry-run reconcile and return (rc, ctx) so the caller can inspect
    the records pushed into the console MagicMock (via display_quota_reconcile_plan).
    """
    ctx = _ctx_with_session(session)
    ctx.verbose = verbose
    cmd = AccountingAdminCommand(ctx)
    rc = cmd._run_reconcile_quotas(
        resource_name=resource.resource_name,
        quota_path=quota_path,
        update_accounting_system=False, deactivate_orphaned=False,
    )
    return rc, ctx


class TestTreeRollup:
    """Verify subtree roll-up works correctly across parent/child projects."""

    def test_parent_own_plus_child_sums_to_expected(
        self, session, tmp_path, monkeypatch,
    ):
        """Parent has own fileset (5 TiB) + child with fileset (10 TiB).
        Parent SAM amount = 15 TiB -> matched (expected = 15 TiB).
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child = make_project(session, parent=parent)

        # Each project gets its own Account + (for parent only) an Allocation
        p_account = make_account(session, project=parent, resource=resource)
        parent_alloc = make_allocation(session, account=p_account, amount=15.0)
        # Child has an account but no SAM allocation — just a fileset quota
        make_account(session, project=child, resource=resource)

        # Wire filesets: parent -> own projcode, child -> own projcode
        quota_path = _write_quota_file(tmp_path, {
            parent.projcode.lower(): {
                'limit': str(_kib_for(5.0)), 'usage': '0', 'files': '0',
            },
            child.projcode.lower(): {
                'limit': str(_kib_for(10.0)), 'usage': '0', 'files': '0',
            },
        })

        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        assert parent_alloc.amount == 15.0  # within tolerance, no update

    def test_parent_with_zero_own_quota_rolls_up_child(
        self, session, tmp_path, monkeypatch,
    ):
        """NMMM0003 scenario: parent's direct fileset has limit=0 (skipped
        by the reader) but its child has a nonzero quota. Parent should
        NOT be orphaned — its expected value is the child's quota.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child = make_project(session, parent=parent)

        p_account = make_account(session, project=parent, resource=resource)
        # Parent SAM amount = 10 TiB; parent has no fileset of its own;
        # child supplies 10 TiB -> expected = 10 TiB -> matched.
        parent_alloc = make_allocation(session, account=p_account, amount=10.0)
        make_account(session, project=child, resource=resource)

        # Parent's /root path has limit=0 (umbrella); only child has quota.
        parent_path = f'/gpfs/csfs1/fake/{next_seq("root").lower()}'
        child_fs = next_seq('cfs').lower()
        child_path = f'{parent_path}/{child_fs}'
        ProjectDirectory.create(
            session, project_id=parent.project_id, directory_name=parent_path,
        )
        ProjectDirectory.create(
            session, project_id=child.project_id, directory_name=child_path,
        )

        quota_path = _write_quota_file(tmp_path, {
            # Parent umbrella skipped by reader (limit==0)
            'parent_umbrella': {
                'limit': '0', 'usage': '5', 'files': '1',
            },
            child_fs: {
                'limit': str(_kib_for(10.0)), 'usage': '0', 'files': '0',
            },
        }, paths={
            'parent_umbrella': parent_path,
            child_fs: child_path,
        })

        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        # Parent alloc untouched — matched, and still active (not orphaned).
        assert parent_alloc.amount == 10.0
        assert parent_alloc.is_active

    def test_rollup_does_not_cross_tree_roots(
        self, session, tmp_path, monkeypatch,
    ):
        """Two independent project trees must not pollute each other's
        subtree sums. Parent A with fileset 7 TiB; parent B with fileset
        3 TiB. Their allocations must each resolve independently.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        a = make_project(session)     # its own tree root
        b = make_project(session)     # a separate tree root

        a_acct = make_account(session, project=a, resource=resource)
        b_acct = make_account(session, project=b, resource=resource)
        a_alloc = make_allocation(session, account=a_acct, amount=7.0)
        b_alloc = make_allocation(session, account=b_acct, amount=3.0)

        quota_path = _write_quota_file(tmp_path, {
            a.projcode.lower(): {'limit': str(_kib_for(7.0)),
                                 'usage': '0', 'files': '0'},
            b.projcode.lower(): {'limit': str(_kib_for(3.0)),
                                 'usage': '0', 'files': '0'},
        })

        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(a_alloc)
        session.refresh(b_alloc)
        # Each stays at its own quota — cross-tree contamination would
        # have pushed both to 10 TiB.
        assert a_alloc.amount == 7.0
        assert b_alloc.amount == 3.0

    def test_leaf_project_own_quota_is_expected(
        self, session, tmp_path, monkeypatch,
    ):
        """Sanity check: leaf (no children) with own fileset works as before."""
        resource = _isolated_disk_resource(session, monkeypatch)
        proj = make_project(session)
        acct = make_account(session, project=proj, resource=resource)
        alloc = make_allocation(session, account=acct, amount=4.0)
        quota_path = _write_quota_file(tmp_path, {
            proj.projcode.lower(): {'limit': str(_kib_for(4.0)),
                                    'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.amount == 4.0

    def test_orphan_requires_entire_subtree_empty(
        self, session, tmp_path, monkeypatch,
    ):
        """Orphan requires that neither the project nor any descendant has
        a fileset. A parent with just one quota-bearing child is NOT orphan.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child = make_project(session, parent=parent)

        p_acct = make_account(session, project=parent, resource=resource)
        parent_alloc = make_allocation(session, account=p_acct, amount=5.0)

        # Only child has a fileset
        quota_path = _write_quota_file(tmp_path, {
            child.projcode.lower(): {'limit': str(_kib_for(5.0)),
                                     'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        # Expected = 5 TiB (child) == SAM 5 TiB -> matched, alloc unchanged,
        # allocation still active (NOT orphaned).
        assert parent_alloc.amount == 5.0
        assert parent_alloc.is_active

    def test_true_orphan_is_still_orphan(
        self, session, tmp_path, monkeypatch,
    ):
        """Control: parent + descendants all without filesets -> orphan."""
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        make_project(session, parent=parent)  # quiet child, no fileset

        p_acct = make_account(session, project=parent, resource=resource)
        parent_alloc = make_allocation(session, account=p_acct, amount=5.0)
        quota_path = _write_quota_file(tmp_path, {})  # no quotas at all
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        assert parent_alloc.end_date is not None
        assert parent_alloc.end_date.date() == date.today() - timedelta(days=1)

    def test_mismatched_updates_to_rolled_up_value_not_own(
        self, session, tmp_path, monkeypatch,
    ):
        """Mismatch updates SAM amount to the full subtree sum (parent's
        own quota + every descendant), not just the parent's own fileset.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child1 = make_project(session, parent=parent)
        child2 = make_project(session, parent=parent)

        p_acct = make_account(session, project=parent, resource=resource)
        # Start SAM = 1 TiB; expected subtree = 2 + 20 + 30 = 52 TiB
        parent_alloc = make_allocation(session, account=p_acct, amount=1.0)

        quota_path = _write_quota_file(tmp_path, {
            parent.projcode.lower(): {'limit': str(_kib_for(2.0)),
                                      'usage': '0', 'files': '0'},
            child1.projcode.lower(): {'limit': str(_kib_for(20.0)),
                                      'usage': '0', 'files': '0'},
            child2.projcode.lower(): {'limit': str(_kib_for(30.0)),
                                      'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        # Amount updated to the rolled-up value (52 TiB), not parent's own 2 TiB.
        assert parent_alloc.amount == pytest.approx(52.0, rel=1e-9)

    def test_orphan_record_carries_project_directories(
        self, session, tmp_path, monkeypatch,
    ):
        """Orphaned projects should surface their active ProjectDirectory paths
        so the admin can see what the deactivated allocation used to map to.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        make_allocation(session, account=account, amount=5.0)

        ProjectDirectory.create(
            session, project_id=project.project_id,
            directory_name='/gpfs/csfs1/defunct/xyz',
        )
        ProjectDirectory.create(
            session, project_id=project.project_id,
            directory_name='/gpfs/csfs1/archived/old',
        )

        quota_path = _write_quota_file(tmp_path, {})  # no quota -> orphan

        captured = {}
        import cli.accounting.quota_reconcile as cmd_mod

        def _spy(ctx, report):
            captured['orphaned'] = report['categories']['allocation_without_quota']

        monkeypatch.setattr(cmd_mod, 'display_quota_reconcile_plan', _spy)
        # Stub summary so it doesn't fail on missing args either
        monkeypatch.setattr(cmd_mod, 'display_quota_reconcile_summary',
                            lambda *a, **kw: None)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=False, deactivate_orphaned=False,
        )
        assert rc == 0
        assert len(captured['orphaned']) == 1
        [orphan] = captured['orphaned']
        assert orphan['projcode'] == project.projcode
        assert {d['path'] for d in orphan['directories']} == {
            '/gpfs/csfs1/defunct/xyz', '/gpfs/csfs1/archived/old',
        }

    def test_child_with_own_allocation_reconciles_independently(
        self, session, tmp_path, monkeypatch,
    ):
        """When both parent and child have Campaign_Store allocations, each
        is compared against its own subtree — not aggregated together.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child = make_project(session, parent=parent)

        p_acct = make_account(session, project=parent, resource=resource)
        c_acct = make_account(session, project=child, resource=resource)
        # Parent owns 5 TiB directly + rolls up child's 10 TiB -> expected 15
        parent_alloc = make_allocation(session, account=p_acct, amount=15.0)
        # Child expected = its own 10 TiB (no descendants of its own)
        child_alloc = make_allocation(session, account=c_acct, amount=10.0)

        quota_path = _write_quota_file(tmp_path, {
            parent.projcode.lower(): {'limit': str(_kib_for(5.0)),
                                      'usage': '0', 'files': '0'},
            child.projcode.lower(): {'limit': str(_kib_for(10.0)),
                                     'usage': '0', 'files': '0'},
        })
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(parent_alloc)
        session.refresh(child_alloc)
        assert parent_alloc.amount == 15.0   # untouched
        assert child_alloc.amount == 10.0    # untouched

    def test_project_with_multiple_filesets_sums_all(
        self, session, tmp_path, monkeypatch,
    ):
        """A standalone (non-tree) project that owns several
        ProjectDirectory rows pointing at distinct filesets should have
        its expected quota = sum of every matching fileset's limit, not
        just one. Regression for P43713000 (rda_data + collections/gdex
        siblings) where single-valued mapping silently dropped all but
        one fileset.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        proj = make_project(session)
        acct = make_account(session, project=proj, resource=resource)
        # SAM = 30 TiB ; truth = 10 + 20 = 30 TiB across two filesets
        alloc = make_allocation(session, account=acct, amount=30.0)

        # Both filesets map to the same project via different paths;
        # neither projcode-named, so both must hit pass 2. Use unique
        # paths so we don't collide with snapshot ProjectDirectory rows
        # (e.g. P43713000 owns /gpfs/csfs1/collections/gdex/{data,work}
        # in the obfuscated snapshot, and `dir_to_projcode.setdefault`
        # keeps the snapshot's mapping -> our quotas would attach to the
        # snapshot project instead of this test's project).
        fs_a = next_seq('fsmulti_a').lower()
        fs_b = next_seq('fsmulti_b').lower()
        path_a = f'/gpfs/csfs1/test/{fs_a}'
        path_b = f'/gpfs/csfs1/test/{fs_b}'
        ProjectDirectory.create(
            session, project_id=proj.project_id, directory_name=path_a,
        )
        ProjectDirectory.create(
            session, project_id=proj.project_id, directory_name=path_b,
        )
        quota_path = _write_quota_file(
            tmp_path,
            {
                fs_a: {'limit': str(_kib_for(10.0)),
                       'usage': '0', 'files': '0'},
                fs_b: {'limit': str(_kib_for(20.0)),
                       'usage': '0', 'files': '0'},
            },
            paths={fs_a: path_a, fs_b: path_b},
        )
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        # Pre-fix: only one fileset (10 or 20 TiB) won -> SAM 30 forced
        # down to that single value. Post-fix: 30 TiB matches the
        # 10+20 sum -> no update.
        assert alloc.amount == 30.0
        assert alloc.is_active

    def test_projcode_match_and_path_match_for_same_fileset_not_double_counted(
        self, session, tmp_path, monkeypatch,
    ):
        """A fileset that matches BOTH by projcode (pass 1) and by
        ProjectDirectory path (pass 2) must contribute exactly once.
        """
        resource = _isolated_disk_resource(session, monkeypatch)
        proj = make_project(session)
        acct = make_account(session, project=proj, resource=resource)
        alloc = make_allocation(session, account=acct, amount=7.0)

        ProjectDirectory.create(
            session, project_id=proj.project_id,
            directory_name='/gpfs/csfs1/double',
        )
        quota_path = _write_quota_file(
            tmp_path,
            {
                proj.projcode.lower(): {  # matches pass 1
                    'limit': str(_kib_for(7.0)),
                    'usage': '0', 'files': '0',
                },
            },
            paths={proj.projcode.lower(): '/gpfs/csfs1/double'},
        )
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path, update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        # 7 TiB SAM vs 7 TiB truth (NOT 14) -> matched, untouched.
        assert alloc.amount == 7.0


# Next-slice: snapshot metadata + high-util + --verify-paths

class TestGpfsSnapshotDate:

    def _write(self, tmp_path, data):
        p = tmp_path / 'cs_usage.json'
        p.write_text(json.dumps(data))
        return str(p)

    def test_parses_mdt_timestamp(self, tmp_path):
        path = self._write(tmp_path, {
            'date': 'Fri Apr 24 07:05:10 MDT 2026',
            'paths': {'csfs1': {}},
            'usage': {'FILESET': {}, 'USR': {}},
        })
        r = GpfsQuotaReader(path)
        r.read()
        assert r.snapshot_date == datetime(2026, 4, 24, 7, 5, 10)

    def test_garbage_date_yields_none(self, tmp_path):
        path = self._write(tmp_path, {
            'date': 'banana',
            'paths': {'csfs1': {}},
            'usage': {'FILESET': {}, 'USR': {}},
        })
        r = GpfsQuotaReader(path)
        r.read()
        assert r.snapshot_date is None

    def test_mount_metadata_defaults(self):
        r = GpfsQuotaReader('/does/not/matter')
        assert r.mount_root == '/gpfs/csfs1'
        assert r.mount_hosts == ['derecho', 'casper']


class TestQuotaEntryUtilization:

    def test_ratio(self):
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=970, file_count=1)
        assert 0.96 < qe.utilization < 0.98

    def test_zero_limit_returns_zero(self):
        qe = QuotaEntry('fs', None, limit_bytes=0, usage_bytes=100, file_count=1)
        assert qe.utilization == 0.0


class TestUtilSuffix:
    """Bookend annotations: ⚠ for high util, ↓ for low util."""

    def test_high_util_above_threshold(self):
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=970, file_count=1)
        out = _util_suffix(_fileset_item(qe))
        assert '⚠' in out and '97%' in out

    def test_high_util_just_below_threshold_no_marker(self):
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=940, file_count=1)
        assert _util_suffix(_fileset_item(qe)) == ''

    def test_low_util_below_threshold(self):
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=30, file_count=1)
        out = _util_suffix(_fileset_item(qe))
        assert '↓' in out and '3%' in out

    def test_low_util_just_above_threshold_no_marker(self):
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=60, file_count=1)
        assert _util_suffix(_fileset_item(qe)) == ''

    def test_empty_fileset_with_limit_is_flagged_low(self):
        # 0% usage with a non-zero limit -> under-used; flag it.
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=1000, usage_bytes=0, file_count=0)
        out = _util_suffix(_fileset_item(qe))
        assert '↓' in out and '0%' in out

    def test_zero_limit_skips_low_util(self):
        # limit==0 -> utilization clamps to 0.0, but we MUST NOT treat that
        # as "under-used" (an umbrella with no quota carries no meaning).
        from cli.accounting.display import _util_suffix
        from cli.accounting.quota_reconcile import _fileset_item
        qe = QuotaEntry('fs', None, limit_bytes=0, usage_bytes=0, file_count=0)
        assert _util_suffix(_fileset_item(qe)) == ''


class TestPathVerifierLocal:

    def test_mix_of_present_and_missing(self, tmp_path):
        real = tmp_path / 'real'
        real.mkdir()
        missing = tmp_path / 'nope'
        v = PathVerifier('local')
        out = v.check([str(real), str(missing)])
        assert out == {str(real): True, str(missing): False}

    def test_rejects_newline_in_path(self):
        v = PathVerifier('local')
        with pytest.raises(PathVerificationError):
            v.check(['/tmp/with\nnewline'])

    def test_ssh_requires_host(self):
        with pytest.raises(ValueError):
            PathVerifier('ssh')


@pytest.mark.timeout(15)
class TestPathVerifierSSH:
    """SSH mode with `subprocess.run` mocked — no real network calls.

    The class-level timeout is defense in depth: all tests mock
    `subprocess.run` so no SSH actually runs, but a regression that
    accidentally bypasses the mock would otherwise hang on a real DNS
    lookup.
    """

    def _run_ok(self, paths_present: set[str]):
        def _run(cmd, *, input, capture_output, text, timeout, check):
            # The real code sends '\n'.join(paths) + '\n'; split handles both.
            paths = [p for p in input.splitlines() if p]
            lines = [
                f"{'EXISTS' if p in paths_present else 'MISSING'} {p}"
                for p in paths
            ]
            return subprocess.CompletedProcess(
                cmd, 0, stdout='\n'.join(lines), stderr='',
            )
        return _run

    def test_happy_path(self):
        v = PathVerifier('ssh', host='derecho')
        with patch('subprocess.run', side_effect=self._run_ok({'/a', '/c'})):
            out = v.check(['/a', '/b', '/c'])
        assert out == {'/a': True, '/b': False, '/c': True}

    def test_ssh_nonzero_raises(self):
        v = PathVerifier('ssh', host='derecho')
        def _run(*a, **kw):
            raise subprocess.CalledProcessError(
                255, a[0], output='', stderr='Permission denied'
            )
        with patch('subprocess.run', side_effect=_run):
            with pytest.raises(PathVerificationError,
                               match='SSH path verification failed'):
                v.check(['/a'])

    def test_ssh_timeout_raises(self):
        v = PathVerifier('ssh', host='derecho')
        def _run(*a, **kw):
            raise subprocess.TimeoutExpired(a[0], 60)
        with patch('subprocess.run', side_effect=_run):
            with pytest.raises(PathVerificationError,
                               match='timed out'):
                v.check(['/a'])

    def test_incomplete_output_raises(self):
        v = PathVerifier('ssh', host='derecho')
        def _run(*a, **kw):
            return subprocess.CompletedProcess(
                a[0], 0, stdout='EXISTS /a\n', stderr='',
            )
        with patch('subprocess.run', side_effect=_run):
            with pytest.raises(PathVerificationError,
                               match='incomplete'):
                v.check(['/a', '/b'])

    def test_stdin_has_trailing_newline_for_last_path(self):
        """Regression: `read` returns non-zero on EOF-mid-line, which drops
        the final path. Guarded by appending a trailing newline AND using
        `|| [ -n "$p" ]` in the loop.
        """
        captured = {}
        def _run(cmd, *, input, **kw):
            captured['input'] = input
            # Respond for every path so the parser doesn't raise
            paths = [p for p in input.splitlines() if p]
            return subprocess.CompletedProcess(
                cmd, 0,
                stdout='\n'.join(f'MISSING {p}' for p in paths),
                stderr='',
            )
        v = PathVerifier('ssh', host='derecho')
        with patch('subprocess.run', side_effect=_run):
            v.check(['/a', '/b', '/c'])
        assert captured['input'].endswith('\n'), (
            "stdin must end with newline so remote read sees the last path"
        )


class TestAutoDetectVerifier:

    def test_local_when_mounted(self, tmp_path, monkeypatch):
        monkeypatch.setattr('os.path.ismount', lambda p: p == str(tmp_path))
        v, banner = auto_detect_verifier(
            mount_root=str(tmp_path),
            mount_hosts=['derecho'],
            explicit_host=None,
        )
        assert v.mode == 'local'
        assert banner == 'local'

    def test_explicit_host_wins_when_unmounted(self, monkeypatch):
        monkeypatch.setattr('os.path.ismount', lambda p: False)
        v, banner = auto_detect_verifier(
            mount_root='/gpfs/csfs1',
            mount_hosts=['derecho', 'casper'],
            explicit_host='casper',
        )
        assert v.mode == 'ssh'
        assert v.host == 'casper'
        assert 'casper' in banner

    def test_probes_default_hosts_in_order(self, monkeypatch):
        monkeypatch.setattr('os.path.ismount', lambda p: False)
        tried = []
        def probe(host, mount_root, *, timeout=5):
            tried.append(host)
            return host == 'casper'      # only casper responds
        monkeypatch.setattr(PathVerifier, 'probe_host', staticmethod(probe))
        v, banner = auto_detect_verifier(
            mount_root='/gpfs/csfs1',
            mount_hosts=['derecho', 'casper'],
            explicit_host=None,
        )
        assert tried == ['derecho', 'casper']
        assert v.host == 'casper'
        assert 'ssh casper' in banner

    def test_all_probes_fail_raises(self, monkeypatch):
        monkeypatch.setattr('os.path.ismount', lambda p: False)
        monkeypatch.setattr(
            PathVerifier, 'probe_host',
            staticmethod(lambda h, m, timeout=5: False),
        )
        with pytest.raises(PathVerificationError,
                           match='not mounted locally'):
            auto_detect_verifier(
                mount_root='/gpfs/csfs1',
                mount_hosts=['derecho', 'casper'],
                explicit_host=None,
            )


def test_a_new_project_directory_is_active_at_once(session):
    """A microsecond start rounds up in MySQL about half the time, hiding the row from reconcile."""
    pd = ProjectDirectory.create(session, project_id=make_project(session).project_id,
                                 directory_name='/gpfs/csfs1/starts_now')
    assert pd.start_date.microsecond == 0
    session.refresh(pd)
    assert pd.is_active


@pytest.mark.timeout(30)
class TestVerifyPathsIntegration:
    """End-to-end classification with --verify-paths.

    Class-level timeout guards against accidental real-subprocess calls
    if the local-mount monkeypatches ever regress.
    """

    def test_orphan_with_live_path_is_suppressed_without_force(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=5.0)

        live_dir = tmp_path / 'live'
        live_dir.mkdir()
        ProjectDirectory.create(
            session, project_id=project.project_id,
            directory_name=str(live_dir),
        )

        quota_path = _write_quota_file(tmp_path, {})  # orphan
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)

        # Force local verifier with a mount_root the project dir is under
        monkeypatch.setattr(qr_mod.GpfsQuotaReader, 'mount_root', str(tmp_path))
        monkeypatch.setattr('os.path.ismount', lambda p: p == str(tmp_path))

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        # Caller opted into orphan deactivation but did NOT pass --force,
        # so the live-path safety gate should suppress this orphan.
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=True, deactivate_orphaned=True, force=False,
            verify_paths=True, verify_host=None,
        )
        assert rc == 0
        session.refresh(alloc)
        # Live path + no --force -> NOT deactivated
        assert alloc.end_date is None or alloc.is_active

    def test_orphan_with_live_path_deactivates_with_force(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=5.0)

        live_dir = tmp_path / 'live2'
        live_dir.mkdir()
        ProjectDirectory.create(
            session, project_id=project.project_id,
            directory_name=str(live_dir),
        )

        quota_path = _write_quota_file(tmp_path, {})
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)
        monkeypatch.setattr(qr_mod.GpfsQuotaReader, 'mount_root', str(tmp_path))
        monkeypatch.setattr('os.path.ismount', lambda p: p == str(tmp_path))

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=True, deactivate_orphaned=True, force=True,
            verify_paths=True, verify_host=None,
        )
        assert rc == 0
        session.refresh(alloc)
        assert alloc.end_date is not None
        assert alloc.end_date.date() == date.today() - timedelta(days=1)

    def test_orphan_with_missing_path_deactivates_normally(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        account = make_account(session, project=project, resource=resource)
        alloc = make_allocation(session, account=account, amount=5.0)
        # Register a ProjectDirectory that does NOT exist on disk
        ProjectDirectory.create(
            session, project_id=project.project_id,
            directory_name=str(tmp_path / 'ghost'),
        )

        quota_path = _write_quota_file(tmp_path, {})
        admin = make_user(session)
        monkeypatch.setenv('SAM_ADMIN_USER', admin.username)
        monkeypatch.setattr(qr_mod.GpfsQuotaReader, 'mount_root', str(tmp_path))
        monkeypatch.setattr('os.path.ismount', lambda p: p == str(tmp_path))

        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name,
            quota_path=quota_path,
            update_accounting_system=True, deactivate_orphaned=True, force=False,
            verify_paths=True, verify_host=None,
        )
        assert rc == 0
        session.refresh(alloc)
        # Path missing -> safe to deactivate even without --force
        assert alloc.end_date is not None


def _json_reconcile(session, resource, quota_path, monkeypatch, **flags):
    """Run the reconcile in JSON mode; return (rc, [payloads passed to output_json])."""
    import cli.accounting.quota_reconcile as cmd_mod
    out = []
    monkeypatch.setattr(cmd_mod, 'output_json', out.append)
    monkeypatch.setattr('cli.core.output.output_json', out.append)   # refuse_json_write's
    ctx = _ctx_with_session(session)
    ctx.output_format = 'json'
    rc = AccountingAdminCommand(ctx)._run_reconcile_quotas(
        resource_name=resource.resource_name, quota_path=quota_path, **flags,
    )
    return rc, out


class TestReconcileJson:
    """The quota_reconcile envelope: one dict feeds both the rich display and JSON."""

    def test_envelope_categories_and_counts(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        funded = make_project(session)
        make_allocation(session, account=make_account(session, project=funded,
                                                      resource=resource), amount=10.0)
        orphan = make_project(session)
        make_allocation(session, account=make_account(session, project=orphan,
                                                      resource=resource), amount=3.0)
        fs = funded.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fs: {'limit': str(_kib_for(10.0)), 'usage': str(_kib_for(1.0)), 'files': '7'},
            'zz_nobody': {'limit': str(_kib_for(1.0)), 'usage': '0', 'files': '0'},
        }, paths={fs: f'/gpfs/csfs1/univ/{fs}'})

        rc, out = _json_reconcile(session, resource, quota_path, monkeypatch)
        assert rc == 0
        [report] = out
        assert report['kind'] == 'quota_reconcile'
        assert report['resource'] == resource.resource_name
        assert report['verified_paths'] is False
        assert report['counts'] == {
            'matched': 1, 'quota_mismatch': 0, 'allocation_without_quota': 1,
            'quota_after_expiry': 0, 'quota_without_allocation': 0,
            'unlinked_directory': 1, 'no_project': 1, 'known_unowned': 0,
            'hidden_while_active': 0,
        }
        assert report['expiry_probe'] is None
        [m] = report['categories']['matched']
        assert m['projcode'] == funded.projcode
        assert m['sam_tib'] == pytest.approx(10.0)
        assert m['quota_tib'] == pytest.approx(10.0)
        [f] = m['filesets']
        assert (f['fileset'], f['path'], f['projcode'], f['files']) == (
            fs, f'/gpfs/csfs1/univ/{fs}', funded.projcode, 7)
        assert report['categories']['allocation_without_quota'][0]['projcode'] == orphan.projcode
        assert report['categories']['no_project'][0]['fileset'] == 'zz_nobody'
        json.dumps(report, default=str)

    def test_write_flags_are_refused(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        project = make_project(session)
        alloc = make_allocation(session, account=make_account(
            session, project=project, resource=resource), amount=3.0)
        quota_path = _write_quota_file(tmp_path, {})

        rc, out = _json_reconcile(session, resource, quota_path, monkeypatch,
                                  deactivate_orphaned=True)
        assert rc == 2
        assert out[0]['error'] == 'json_unsupported_for_writes'
        session.refresh(alloc)
        assert alloc.end_date is None or alloc.end_date > datetime.now()


class TestUncoveredFilesets:
    """Filesets whose owner has no active allocation are reported, never dropped."""

    def _quota(self, tmp_path, *projects, extra=None):
        entries = {p.projcode.lower(): {'limit': str(_kib_for(2.0)),
                                        'usage': str(_kib_for(1.0)), 'files': '1'}
                   for p in projects}
        entries.update(extra or {})
        return _write_quota_file(tmp_path, entries)

    def test_expired_and_never_allocated(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        expired = make_project(session)
        ended = datetime.now() - timedelta(days=200)
        make_allocation(session, account=make_account(session, project=expired, resource=resource),
                        amount=2.0, start_date=ended - timedelta(days=365), end_date=ended)
        never = make_project(session)
        quota_path = self._quota(tmp_path, expired, never)

        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch)
        assert rc == 0
        [e] = report['categories']['quota_after_expiry']
        assert e['projcode'] == expired.projcode
        assert e['days_since_end'] == 200
        assert e['last_end_date'].date() == ended.date()
        [n] = report['categories']['quota_without_allocation']
        assert (n['projcode'], n['last_end_date']) == (never.projcode, None)
        assert report['counts']['allocation_without_quota'] == 0

    def test_child_under_an_allocated_parent_is_covered(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        parent = make_project(session)
        child = make_project(session, parent=parent)
        make_allocation(session, account=make_account(session, project=parent, resource=resource),
                        amount=2.0)
        rc, [report] = _json_reconcile(session, resource, self._quota(tmp_path, child),
                                       monkeypatch)
        assert report['counts']['quota_without_allocation'] == 0
        assert report['counts']['matched'] == 1

    def test_known_unowned_is_its_own_category(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        quota_path = _write_quota_file(tmp_path, {
            'root': {'limit': str(_kib_for(1.0)), 'usage': '0', 'files': '0'},
        })
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch)
        assert report['counts']['known_unowned'] == 1
        assert report['counts']['no_project'] == 0

    def test_write_flags_leave_uncovered_filesets_alone(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        expired = make_project(session)
        ended = datetime.now() - timedelta(days=30)
        alloc = make_allocation(session, account=make_account(
            session, project=expired, resource=resource), amount=9.0,
            start_date=ended - timedelta(days=365), end_date=ended)
        monkeypatch.setenv('SAM_ADMIN_USER', expired.lead.username)
        cmd = AccountingAdminCommand(_ctx_with_session(session))
        rc = cmd._run_reconcile_quotas(
            resource_name=resource.resource_name, quota_path=self._quota(tmp_path, expired),
            update_accounting_system=True, deactivate_orphaned=True,
        )
        assert rc == 0
        session.refresh(alloc)
        assert float(alloc.amount) == 9.0


def _acct_row(path, label, user, nfiles, kib, quota_kib, day='2026-10-17'):
    return f'"{day}","{path}","{label}","{user}","{nfiles}","0","{kib}","{quota_kib}"\n'


def _write_acct(tmp_path, rows, name='acct.glade.2026-10-17'):
    p = tmp_path / name
    p.write_text(''.join(rows))
    return str(p)


class TestAcctQuotaReader:

    def test_groups_rows_per_path_quota_once_usage_summed(self, tmp_path):
        f = _write_acct(tmp_path, [
            _acct_row('/gpfs/csfs1/mmm/parc', 'nmmm0049', 'alice', 3, 100, 5000),
            _acct_row('/gpfs/csfs1/mmm/parc', 'nmmm0049', 'root', 2, 50, 5000),
            _acct_row('/gpfs/csfs1/univ/zero', 'uzzz0001', 'bob', 1, 10, 0),
        ])
        reader = AcctQuotaReader(f)
        [e] = reader.read()
        assert (e.fileset_name, e.path, e.label) == ('parc', '/gpfs/csfs1/mmm/parc', 'nmmm0049')
        assert e.limit_bytes == 5000 * 1024
        assert e.usage_bytes == 150 * 1024
        assert e.file_count == 5
        assert reader.mount_root == '/gpfs/csfs1'
        assert reader.snapshot_date == datetime(2026, 10, 17)

    def test_mount_root_for_one_path_is_the_filesystem(self, tmp_path):
        f = _write_acct(tmp_path, [_acct_row('/lustre/desc1/p/nral0032', 'nral0032', 'total',
                                             1, 1, 9)], name='acct.desc1.2026-10-17')
        reader = AcctQuotaReader(f)
        reader.read()
        assert reader.mount_root == '/lustre/desc1'

    @pytest.mark.parametrize('row', [
        '"2026-10-10","/gpfs/csfs1/cesm","cesm","gdicker","1","32","7","0"\n',
        '"2026-10-10","/lustre/desc1/p/x","x","total","1","32"\n',
    ])
    def test_legacy_layouts_have_no_quotas(self, tmp_path, row):
        with pytest.raises(ValueError, match='quota8'):
            AcctQuotaReader(_write_acct(tmp_path, [row])).read()


class TestAcctDispatch:

    def test_csv_goes_to_the_acct_reader(self, tmp_path):
        f = _write_acct(tmp_path, [_acct_row('/p', 'x', 'u', 1, 1, 1)])
        assert isinstance(get_quota_reader('Campaign_Store', f), AcctQuotaReader)
        assert isinstance(get_quota_reader('Destor', f), AcctQuotaReader)

    def test_quasar_is_refused(self, tmp_path):
        f = _write_acct(tmp_path, [_acct_row('/quasar/x', 'x', 'total', 1, 1, 1)])
        with pytest.raises(NotImplementedError, match='acct CSV'):
            get_quota_reader('Quasar', f)


def _isolated_both_readers(session, monkeypatch):
    resource = _isolated_disk_resource(session, monkeypatch)
    monkeypatch.setitem(qr_mod._ACCT_READERS, resource.resource_name, AcctQuotaReader)
    return resource


class TestAcctReconcile:

    def test_json_and_acct_give_the_same_report(self, session, tmp_path, monkeypatch):
        resource = _isolated_both_readers(session, monkeypatch)
        matched, short = make_project(session), make_project(session)
        orphan, expired = make_project(session), make_project(session)
        for proj, amount in ((matched, 2.0), (short, 1.0), (orphan, 4.0)):
            make_allocation(session, account=make_account(
                session, project=proj, resource=resource), amount=amount)
        ended = datetime.now() - timedelta(days=120)
        make_allocation(session, account=make_account(session, project=expired, resource=resource),
                        amount=1.0, start_date=ended - timedelta(days=300), end_date=ended)
        fs = {p.projcode.lower(): (f'/gpfs/csfs1/univ/{p.projcode.lower()}', tib)
              for p, tib in ((matched, 2.0), (short, 3.0), (expired, 1.0))}
        fs['zzunknown'] = ('/gpfs/csfs1/univ/zzunknown', 1.0)
        json_path = _write_quota_file(
            tmp_path,
            {name: {'limit': str(_kib_for(tib)), 'usage': '1024', 'files': '1'}
             for name, (_, tib) in fs.items()},
            paths={name: path for name, (path, _) in fs.items()},
        )
        acct_path = _write_acct(tmp_path, [_acct_row(path, name, 'total', 1, 1024, _kib_for(tib))
                                           for name, (path, tib) in fs.items()])

        _, [from_json] = _json_reconcile(session, resource, json_path, monkeypatch)
        _, [from_acct] = _json_reconcile(session, resource, acct_path, monkeypatch)

        def shape(report):
            return {cat: sorted((i['projcode'], i.get('quota_bytes'), i.get('path'))
                                for i in items)
                    for cat, items in report['categories'].items()}
        assert shape(from_json) == shape(from_acct)
        assert from_acct['counts']['matched'] == 1
        assert from_acct['counts']['quota_mismatch'] == 1
        assert from_acct['counts']['allocation_without_quota'] == 1
        assert from_acct['counts']['quota_after_expiry'] == 1
        assert from_acct['counts']['no_project'] == 1

    def test_label_resolves_a_fileset_whose_name_is_not_a_projcode(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_both_readers(session, monkeypatch)
        project = make_project(session)
        make_allocation(session, account=make_account(session, project=project,
                                                      resource=resource), amount=2.0)
        path = f"/gpfs/csfs1/mmm/{next_seq('parc').lower()}"
        f = _write_acct(tmp_path, [
            _acct_row(path, project.projcode.lower(), 'u', 1, 1, _kib_for(2.0)),
        ])
        _, [report] = _json_reconcile(session, resource, f, monkeypatch)
        [m] = report['categories']['matched']
        assert m['projcode'] == project.projcode
        assert report['categories']['unlinked_directory'][0]['path'] == path

    def test_two_paths_sharing_a_basename_both_count(self, session, tmp_path, monkeypatch):
        resource = _isolated_both_readers(session, monkeypatch)
        project = make_project(session)
        make_allocation(session, account=make_account(session, project=project,
                                                      resource=resource), amount=3.0)
        label = project.projcode.lower()
        f = _write_acct(tmp_path, [
            _acct_row(f'/gpfs/csfs1/{label}a/data', label, 'u', 1, 1, _kib_for(1.0)),
            _acct_row(f'/gpfs/csfs1/{label}b/data', label, 'u', 1, 1, _kib_for(2.0)),
        ])
        _, [report] = _json_reconcile(session, resource, f, monkeypatch)
        [m] = report['categories']['matched']
        assert m['quota_tib'] == pytest.approx(3.0)
        assert len(m['filesets']) == 2

    def test_root_group_label_falls_back_to_the_fileset_name(
        self, session, tmp_path, monkeypatch,
    ):
        resource = _isolated_both_readers(session, monkeypatch)
        project = make_project(session)
        make_allocation(session, account=make_account(session, project=project,
                                                      resource=resource), amount=1.0)
        f = _write_acct(tmp_path, [
            _acct_row(f'/gpfs/csfs1/ral/{project.projcode.lower()}', 'root', 'u', 1, 1,
                      _kib_for(1.0)),
        ])
        _, [report] = _json_reconcile(session, resource, f, monkeypatch)
        assert report['counts']['known_unowned'] == 0
        assert report['categories']['matched'][0]['projcode'] == project.projcode


# The lane's Lustre snapshot: libexec/lustre_quota.py writes it, LustreQuotaReader reads it.

def _lustre_quota_module():
    import importlib.util
    from pathlib import Path
    path = (Path(__file__).resolve().parents[3]
            / 'containers/ncar-hpc-deploy/libexec/lustre_quota.py')
    spec = importlib.util.spec_from_file_location('lustre_quota', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LFS_OUT = ('  /lustre/desc1      40       0 10737418240       -      10       0 104857600       -\n'
           'pid 10099117 is using default file quota setting\n')


class TestLustreQuotaSnapshot:

    def test_parses_used_limit_and_files(self):
        lq = _lustre_quota_module()
        assert lq.parse_lfs_quota(LFS_OUT, '/lustre/desc1') == (40, 10737418240, 10)

    def test_over_quota_marks_and_a_wrapped_name_line_parse(self):
        lq = _lustre_quota_module()
        out = '/lustre/desc1\n 2048*   0  1024  6d  7*  0  0  -\n'
        assert lq.parse_lfs_quota(out, '/lustre/desc1') == (2048, 1024, 7)

    def test_output_without_the_mount_is_an_error(self):
        lq = _lustre_quota_module()
        with pytest.raises(ValueError):
            lq.parse_lfs_quota('lfs: no such project\n', '/lustre/desc1')

    def _run(self, outputs):
        def run(cmd, **kw):
            pid = cmd[4]
            rc, out = outputs[pid]
            return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr='boom' if rc else '')
        return run

    def test_snapshot_is_written_in_cs_usage_shape_and_read_back(self, tmp_path):
        lq = _lustre_quota_module()
        projects = {'paths': {'desc1': {'10099117': '/lustre/desc1/p/wyom0275',
                                        '7': '/lustre/desc1/espat/s2s'}}}
        data, errors = lq.snapshot(projects, '/lustre/desc1', run=self._run({
            '10099117': (0, LFS_OUT),
            '7': (0, '/lustre/desc1  5  0  0  -  1  0  0  -\n'),
        }))
        assert errors == []
        out = tmp_path / 'quota' / 'desc1_usage.json'
        lq.write_atomic(str(out), data)

        reader = LustreQuotaReader(str(out))
        [entry] = reader.read()              # limit 0 = no quota set
        assert (entry.fileset_name, entry.path) == ('wyom0275', '/lustre/desc1/p/wyom0275')
        assert entry.limit_bytes == 10737418240 * 1024 and entry.usage_bytes == 40 * 1024
        assert reader.snapshot_date is not None
        assert oct(out.stat().st_mode & 0o777) == '0o644'

    def test_a_failed_pid_leaves_the_previous_snapshot(self, tmp_path, monkeypatch):
        lq = _lustre_quota_module()
        projects = tmp_path / 'desc1_projects.json'
        projects.write_text(json.dumps({'paths': {'desc1': {'1': '/lustre/desc1/p/a',
                                                            '2': '/lustre/desc1/p/b'}}}))
        out = tmp_path / 'desc1_usage.json'
        out.write_text('previous')
        monkeypatch.setattr(lq.subprocess, 'run', self._run({'1': (0, LFS_OUT), '2': (1, '')}))
        rc = lq.main(['--projects', str(projects), '--mount', '/lustre/desc1', '--out', str(out)])
        assert rc == 2
        assert out.read_text() == 'previous'


class TestReportFieldsAndFilters:
    """Additive envelope fields and the --facility/--project narrowing."""

    def _two_projects(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        a = make_project(session, facility_name='UNIV')
        b = make_project(session, facility_name='WNA')
        for proj, amount in ((a, 10.0), (b, 3.0)):
            make_allocation(session, account=make_account(session, project=proj,
                                                          resource=resource), amount=amount)
        fs = a.projcode.lower()
        quota_path = _write_quota_file(tmp_path, {
            fs: {'limit': str(_kib_for(10.0)), 'usage': '0', 'files': '1'},
            'zz_nobody': {'limit': str(_kib_for(1.0)), 'usage': '0', 'files': '0'},
        }, paths={fs: f'/gpfs/csfs1/univ/{fs}'})
        return resource, a, b, quota_path

    def test_items_carry_facility_and_account_and_the_envelope_its_source(
            self, session, tmp_path, monkeypatch):
        resource, a, b, quota_path = self._two_projects(session, tmp_path, monkeypatch)
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch,
                                       source_key='glade-json')
        assert rc == 0
        assert report['source_key'] == 'glade-json'
        assert isinstance(report['generated_at'], datetime)
        [m] = report['categories']['matched']
        assert m['account_id'] == a.accounts[0].account_id
        assert m['facility'] == 'UNIV'
        [o] = report['categories']['allocation_without_quota']
        assert (o['projcode'], o['account_id'], o['facility']) == (
            b.projcode, b.accounts[0].account_id, 'WNA')

    def test_project_filter_narrows_every_category(self, session, tmp_path, monkeypatch):
        resource, a, b, quota_path = self._two_projects(session, tmp_path, monkeypatch)
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch,
                                       projcodes=(b.projcode.lower(),))
        assert rc == 0
        assert report['projects'] == [b.projcode]
        assert report['counts']['matched'] == 0
        assert report['counts']['allocation_without_quota'] == 1
        assert report['counts']['no_project'] == 0

    def test_facility_filter_keeps_one_facility_case_blind(self, session, tmp_path, monkeypatch):
        resource, a, b, quota_path = self._two_projects(session, tmp_path, monkeypatch)
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch,
                                       facilities=('univ',))
        assert rc == 0
        assert [m['projcode'] for m in report['categories']['matched']] == [a.projcode]
        assert report['counts']['allocation_without_quota'] == 0
        assert report['facilities'] == ['UNIV']

    def test_an_unknown_facility_keeps_nothing(self, session, tmp_path, monkeypatch):
        resource, a, b, quota_path = self._two_projects(session, tmp_path, monkeypatch)
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch,
                                       facilities=('NO_SUCH_FACILITY',))
        assert rc == 0
        assert sum(report['counts'].values()) == 0

    def test_the_filter_also_narrows_the_writes(self, session, tmp_path, monkeypatch):
        resource, a, b, quota_path = self._two_projects(session, tmp_path, monkeypatch)
        ctx = _ctx_with_session(session)
        ctx.output_format = 'rich'
        monkeypatch.setattr(AccountingAdminCommand, '_resolve_admin_user_id', lambda self: 1)
        rc = AccountingAdminCommand(ctx)._run_reconcile_quotas(
            resource_name=resource.resource_name, quota_path=quota_path,
            deactivate_orphaned=True, force=True, projcodes=(a.projcode,))
        assert rc == 0
        alloc = b.accounts[0].allocations[0]
        session.refresh(alloc)
        assert alloc.end_date is None or alloc.end_date > datetime.now()


# The hidden-fileset probe (HSG's <fileset>/.expired-<date>/)

def _hidden_tree(tmp_path):
    """One hidden root, one plain root, one with only a decoy file; the root 'gone' is absent."""
    for name in ('hidden', 'plain', 'decoy'):
        (tmp_path / name).mkdir()
    (tmp_path / 'hidden' / '.expired-2026-03-26').mkdir()
    (tmp_path / 'hidden' / '.expired-2026-10-15').mkdir()
    (tmp_path / 'hidden' / 'data').mkdir()
    (tmp_path / 'decoy' / '.expired-notes').write_text('a file, not a hidden fileset')
    return tmp_path


class TestListPrefixed:

    def test_local_has_three_answers(self, tmp_path):
        root = _hidden_tree(tmp_path)
        out = PathVerifier('local').list_prefixed(
            [str(root / n) for n in ('hidden', 'plain', 'decoy', 'gone')], '.expired-')
        assert out == {str(root / 'hidden'): ['.expired-2026-03-26', '.expired-2026-10-15'],
                       str(root / 'plain'): [], str(root / 'decoy'): [],
                       str(root / 'gone'): None}

    def test_a_path_the_line_protocol_cannot_carry_is_unread(self):
        assert PathVerifier('local').list_prefixed(['/a\tb'], '.expired-') == {'/a\tb': None}

    def test_the_ssh_script_runs_the_same_answers(self, tmp_path):
        """The remote loop, run by a local bash instead of over ssh."""
        import shlex
        root = _hidden_tree(tmp_path)
        real = subprocess.run
        parents = [str(root / n) for n in ('hidden', 'plain', 'decoy', 'gone')]
        with patch('subprocess.run',
                   side_effect=lambda cmd, **kw: real(['bash', '-c', shlex.split(cmd[-1])[2]], **kw)):
            out = PathVerifier('ssh', host='casper').list_prefixed(parents, '.expired-')
        assert out == PathVerifier('local').list_prefixed(parents, '.expired-')

    def test_an_ssh_failure_reads_nothing(self):
        def fail(cmd, **kw):
            raise subprocess.CalledProcessError(255, cmd, stderr='no route')
        with patch('subprocess.run', side_effect=fail):
            assert PathVerifier('ssh', host='casper').list_prefixed(['/a'], '.x') == {'/a': None}

    def test_readers_name_their_prefix(self):
        assert GpfsQuotaReader.expired_prefix == '.expired-'
        assert LustreQuotaReader.expired_prefix is None


class TestTheExpiryProbe:
    """--verify-paths probes every fileset root; additive fields only."""

    def _run(self, session, tmp_path, monkeypatch, resource, filesets, *, verify=True):
        entries = {fs: {'limit': str(_kib_for(2.0)), 'usage': str(_kib_for(1.0)), 'files': '3'}
                   for fs in filesets}
        quota_path = _write_quota_file(tmp_path, entries,
                                       paths={fs: str(tmp_path / root) for fs, root in filesets.items()})
        monkeypatch.setattr(qr_mod.GpfsQuotaReader, 'mount_root', str(tmp_path))
        monkeypatch.setattr('os.path.ismount', lambda p: p == str(tmp_path))
        rc, [report] = _json_reconcile(session, resource, quota_path, monkeypatch,
                                       verify_paths=verify, verify_host=None)
        assert rc == 0
        return report

    def _expired(self, session, resource, days=200):
        project = make_project(session)
        ended = datetime.now() - timedelta(days=days)
        make_allocation(session, account=make_account(session, project=project, resource=resource),
                        amount=2.0, start_date=ended - timedelta(days=365), end_date=ended)
        return project

    def test_expired_filesets_say_hidden_plain_or_unread(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        _hidden_tree(tmp_path)
        hid, plain, gone = (self._expired(session, resource) for _ in range(3))
        report = self._run(session, tmp_path, monkeypatch, resource, {
            hid.projcode.lower(): 'hidden', plain.projcode.lower(): 'plain',
            gone.projcode.lower(): 'gone'})
        dirs = {i['projcode']: i['expired_dirs'] for i in report['categories']['quota_after_expiry']}
        assert dirs == {hid.projcode: ['.expired-2026-03-26', '.expired-2026-10-15'],
                        plain.projcode: [], gone.projcode: None}
        assert report['expiry_probe'] == {'prefix': '.expired-', 'probed': 3, 'unreadable': 1}
        assert report['counts']['hidden_while_active'] == 0

    def test_an_active_projects_hidden_fileset_is_its_own_item(self, session, tmp_path,
                                                               monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        _hidden_tree(tmp_path)
        own = make_project(session)
        own_alloc = make_allocation(session, account=make_account(
            session, project=own, resource=resource), amount=2.0)
        parent = make_project(session)
        child = make_project(session, parent=parent)
        parent_alloc = make_allocation(session, account=make_account(
            session, project=parent, resource=resource), amount=2.0)
        live = make_project(session)
        make_allocation(session, account=make_account(session, project=live, resource=resource),
                        amount=2.0)
        (tmp_path / 'child').mkdir()
        (tmp_path / 'child' / '.expired-2026-10-15').mkdir()
        report = self._run(session, tmp_path, monkeypatch, resource, {
            own.projcode.lower(): 'hidden', child.projcode.lower(): 'child',
            live.projcode.lower(): 'plain'})
        items = {i['projcode']: i for i in report['categories']['hidden_while_active']}
        assert set(items) == {own.projcode, child.projcode}
        assert (items[own.projcode]['allocation_id'], items[own.projcode]['allocation_projcode']) == (
            own_alloc.allocation_id, own.projcode)
        assert (items[child.projcode]['allocation_id'], items[child.projcode]['account_id'],
                items[child.projcode]['allocation_projcode']) == (
            parent_alloc.allocation_id, parent_alloc.account_id, parent.projcode)
        assert items[child.projcode]['expired_dirs'] == ['.expired-2026-10-15']
        # The fileset still counts where it did: the probe adds, never moves.
        matched = {i['projcode'] for i in report['categories']['matched']}
        assert {own.projcode, parent.projcode, live.projcode} <= matched

    def test_no_verifier_no_probe(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        _hidden_tree(tmp_path)
        hid = self._expired(session, resource)
        report = self._run(session, tmp_path, monkeypatch, resource,
                           {hid.projcode.lower(): 'hidden'}, verify=False)
        assert report['expiry_probe'] is None
        [item] = report['categories']['quota_after_expiry']
        assert 'expired_dirs' not in item

    def test_a_probe_error_never_fails_the_report(self, session, tmp_path, monkeypatch):
        resource = _isolated_disk_resource(session, monkeypatch)
        hid = self._expired(session, resource)
        monkeypatch.setattr(PathVerifier, 'list_prefixed',
                            lambda self, parents, prefix: 1 / 0)
        report = self._run(session, tmp_path, monkeypatch, resource,
                           {hid.projcode.lower(): 'hidden'})
        assert report['expiry_probe']['unreadable'] == 1
        assert report['categories']['quota_after_expiry'][0]['expired_dirs'] is None
