"""lustre_quota.py --projects MAP --mount DIR --out FILE: snapshot Lustre project quotas.

Runs ``lfs quota -q -p <pid> DIR`` for every pid in MAP (hdig's desc1_projects.json,
``{"paths": {"<volume>": {"<pid>": "<path>"}}}``) and writes FILE atomically in
cs_usage.json's shape: ``date``, ``paths``, ``usage.FILESET.<pid>.{limit,usage,files}``
in KiB. Any failed pid leaves FILE untouched and exits 2, so a partial snapshot never
reads as missing quotas. Host side (no lfs in the image); stays Python 3.6-compatible.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile


def parse_lfs_quota(text, mount):
    """(used_kib, limit_kib, files) from one ``lfs quota -q`` output; ``*`` marks over quota."""
    tokens = text.split()
    if mount not in tokens:
        raise ValueError('no %s line in lfs output: %r' % (mount, text[:200]))
    fields = tokens[tokens.index(mount) + 1:]
    if len(fields) < 5:
        raise ValueError('short lfs output: %r' % text[:200])
    used, _soft, limit, _grace, files = (f.rstrip('*') for f in fields[:5])
    return int(used), int(limit), int(files)


def snapshot(projects, mount, run=subprocess.run, timeout=60):
    """The snapshot dict, and a list of per-pid errors."""
    paths, usage, errors = {}, {}, []
    for volume, by_pid in sorted(projects.get('paths', {}).items()):
        paths[volume] = dict(by_pid)
        for pid in sorted(by_pid):
            try:
                proc = run(['lfs', 'quota', '-q', '-p', str(pid), mount],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=timeout)
                if proc.returncode != 0:
                    raise ValueError('exit %d: %s' % (proc.returncode, proc.stderr.strip()[:200]))
                used, limit, files = parse_lfs_quota(proc.stdout, mount)
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                errors.append('pid %s: %s' % (pid, exc))
                continue
            usage[pid] = {'limit': limit, 'usage': used, 'files': files}
    data = {'date': datetime.datetime.now().replace(microsecond=0).isoformat(),
            'paths': paths, 'usage': {'FILESET': usage}}
    return data, errors


def write_atomic(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(directory):
        os.makedirs(directory)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix='.' + os.path.basename(path))
    try:
        with os.fdopen(fd, 'w') as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        os.chmod(tmp, 0o644)
        os.rename(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--projects', required=True)
    ap.add_argument('--mount', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    try:
        with open(args.projects) as fh:
            projects = json.load(fh)
    except (OSError, ValueError) as exc:
        print('lustre_quota: cannot read %s: %s' % (args.projects, exc), file=sys.stderr)
        return 2
    data, errors = snapshot(projects, args.mount)
    for e in errors:
        print('lustre_quota: %s' % e, file=sys.stderr)
    n = len(data['usage']['FILESET'])
    if errors or not n:
        print('lustre_quota: %d of %d pids failed; %s left as it was'
              % (len(errors), n + len(errors), args.out), file=sys.stderr)
        return 2
    write_atomic(args.out, data)
    print('lustre_quota: %d pids -> %s' % (n, args.out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
