# Handoff: the `test_nhd_env_layers` signal flake

**Status:** fixed 2026-12-01 (sweep 40, #999). The cause was in the test's fake, not in `lane.sh`;
the finding is below, and the sections after it are the handoff as it stood.

## Finding (2026-12-01)

The diagnostics caught it on the first full run: `SIGINT: the lane was still running after 20 s,
so a child kept the pipes open`, stderr empty. It failed three full runs out of three, and alone
under CPU saturation for SIGTERM and SIGHUP as well.

- The fake `apptainer` prints `READY`, then forks `sleep`. The test signals the group as soon as
  it reads `READY`. Under load the signal lands while the fake is starting `sleep`: both shells
  get it and exit with the right code (130, 143, 129), and the `sleep` never receives it.
- The orphaned `sleep` holds the lane's stdout for `FAKE_SLEEP` seconds, and the test waited on
  those pipes (`communicate(timeout=20)`), so a lane that had exited correctly read as hung.
- Ruled out: a test leaving a signal ignored or blocked in the xdist worker. A probe over the
  whole suite logged no change of disposition or mask, and normal state at the failing test.
- A standalone copy of the race: bash gone in 0.05 s with the trap's exit code, pipes open for
  the full sleep; with a builtin loop between `READY` and `sleep`, closed at once.

Fix: the test waits on the lane process (`p.wait`), then SIGKILLs the group to reap a leftover
`sleep` before reading output. It still asserts the exit code (128 + signal) and that the merged
file is gone. Whole suite on the fix: no failure in two runs on staging. Candidate 2 below was
the right family (a delayed reap), but the 5 s poll was never the limit; the pipe wait was.

## What fails

`tests/unit/gates/test_nhd_env_layers.py::TestMergedCopyRemoved::test_after_a_signal_to_the_process_group`,
parametrized over SIGTERM, SIGINT and SIGHUP. Seen on the external-contacts branch on 2026-11-05: `[15]` on one
full parallel run (`pytest`, `-n auto`), `[2]` on the next. Each time it passed alone (`pytest -n 0` on the
file, 296 passed) and on the base commit. The failing assertion was not captured: capture it first.

## What the test proves

`nhd_exec` (`containers/ncar-hpc-deploy/libexec/lane.sh:74-78`) writes the merged env layers (secrets
included) to `mktemp $TMPDIR/nhd-env.XXXXXX`, then runs `apptainer` as a child, never `exec`, so its
traps stay live: `EXIT` removes the file, and HUP/INT/TERM exit 129/130/143 so `EXIT` runs. The test
starts the lane in its own session with a fake `apptainer` that prints `READY` on stderr and sleeps
30 s. It checks that one `nhd-env.*` file exists, then `os.killpg`s the group, waits on `communicate(20)`,
and polls 5 s for the file to vanish.

## Candidate causes (unverified)

1. **The signal lands before the trap.** `READY` comes from the fake apptainer, which starts only after
   the traps are set, so this is unlikely. Confirm it anyway from the failure text: a nonzero
   `_leftovers` versus a `communicate` timeout.
2. **The 5 s poll under xdist load.** bash runs a trap only after its foreground child returns. The
   child is `sleep` inside the fake apptainer; the group signal kills it too, but a loaded runner can
   delay the reap. The assertion would then see the file still present.
3. **`readline()` blocking.** If the fake ever fails before printing `READY`, the test hangs, not fails;
   that rules it out unless the failure was a timeout.

## Next steps

- Reproduce under load and keep the traceback:
  `for i in $(seq 20); do pytest -q -n 8 tests/unit/gates/test_nhd_env_layers.py || break; done`.
- If it is (2): wait on the process's exit status (`p.wait`) and assert the return code (129/130/143)
  before checking leftovers, and drop the fixed 5 s poll for a bounded wait keyed to the exit.
- If it is a real ordering hole in `lane.sh`, fix the script, not the test: the file holds secrets.
- Keep it in the gates directory and keep the three signals.
