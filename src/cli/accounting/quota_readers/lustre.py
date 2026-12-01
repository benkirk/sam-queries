"""Lustre quota reader: the lane's ``desc1_usage.json`` snapshot of live ``lfs quota``.

``containers/ncar-hpc-deploy/libexec/lustre_quota.py`` writes it in cs_usage.json's
shape, keyed by Lustre project id; the fileset is named by its path's last component,
as the acct reader names it. A limit of 0 is a project id with no quota set.
"""
import posixpath
from dataclasses import replace
from datetime import datetime

from .gpfs import GpfsQuotaReader


class LustreQuotaReader(GpfsQuotaReader):
    mount_root = '/lustre/desc1'
    mount_hosts = ['casper', 'derecho']
    expired_prefix = None        # HSG has not said how Destor expires

    def read(self):
        return [replace(qe, fileset_name=posixpath.basename(qe.path.rstrip('/')))
                if qe.path else qe for qe in super().read()]

    @staticmethod
    def _parse_date(s: str):
        try:
            return datetime.fromisoformat(s)
        except (TypeError, ValueError):
            return None
