# Compatibility lanes

Live lanes prove the delivered artifact against the runtimes and hosts the repository claims to support. A lane is only as strong as its pinned cohort and its isolation.

## Pinned cohorts

A lane pins the whole cohort, not just the top-level version:

1. Pin the top-level version (runtime major, host version) and every sibling that interacts with it (adapters, SDKs, plugins).
2. Install into the base, then record the resolved cohort: the actual runtime version and the resolved versions of direct dependencies.
3. Compare the resolved cohort against the pinned set. Mismatch invalidates the lane — it is an environment defect, not a product failure. Re-pin and rerun.

Example cohort check for a Node adapter that depends on an SDK: record `node -v`, the adapter's resolved SDK version, and the host binary version. All three must match the pinned lane.

## Host lanes

For host CLIs or adapters that talk to an external binary:

1. Put the host binary in the base's `hosts/` area, one copy per version: `$BASE/hosts/<host>-<version>`.
2. Point the relevant environment variable at the copy (e.g. `OPENCODE_BIN=$BASE/hosts/oc-1.4.3`).
3. Run the adapter tests against each pinned host version in its own gate or job.

Never exercise the user's real host state. A lane that uses the ambient host proves nothing about a pinned release.

## Terminal UI lanes

Where a TUI ships, exercise the rendered terminal, not just the headless API:

1. Allocate a real pty (e.g. `python3 -c 'import pty; ...'` or a test harness that provides one).
2. Startup: wait for a stable frame before asserting.
3. One real interaction: drive a keystroke or stdin write and assert the rendered change.
4. Shutdown: verify the terminal was restored — no leftover alternate screen, mouse capture, or mode flags. A clean process exit does not imply a clean terminal.
5. Capture the screen dump to the lane log so the rendered state is inspectable.

## Data-path journeys

Simulate the normal data paths the documentation promises, through the delivered CLI or API, on disposable stores:

- create, read, transfer, verify, and repair operations
- run against a temp store, never against the user's real data
- each journey is a named job so its log is independent

## Isolation and cost

- Every lane runs in its own base or its own sub-area with its own `logs/`; parallel lanes must not share writable state.
- Never run paid or interactive provider paths without explicit authorization; record them as unrun and named, not as failures.
- A lane whose runtime or host cannot be installed stays unverified. Record the attempted install command and the error.
