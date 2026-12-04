# Worked example

A condensed replay of one full release-readiness pass on a multi-package, multi-host repository (a Node-based CLI whose adapter talks to an external host CLI). Commands are illustrative; the structure is the point.

## 1. Scope

Sought level: local release candidate, with sign-off required once CI is observed. Tier: 3 (gates, artifact parity, live lanes), because the repository declares a runtime matrix and a host matrix.

## 2. Freeze

```text
python3 make_base.py --repo <worktree> --base /tmp/vr-base \
  --env HOME=/tmp/vr-base/home --install-cmd npm ci
```

Snapshot: the working tree's tracked files (237 files in the actual run), baseline manifest written, `npm ci` installed inside the base with the log captured. Install exit 0.

## 3. Gates

Gate list taken from the CI workflow, run through the base:

```text
python3 run_gates.py --base /tmp/vr-base --parallel 4 \
  --gate 'test=<declared test suite>' \
  --gate 'tui=<declared TUI verification>' \
  --gate 'versions=<declared version-metadata test>' \
  --gate 'audit=npm audit --audit-level=high'
```

Plus `git diff --check` in the working tree (git-state gate). One lane initially failed with `spawn <host> ENOENT`: setup error — the environment variable expected the host binary path and pointed at a missing file. Fixed the invocation, reran, passed. The failure was never a product finding.

## 4. Artifact parity

`npm pack` from the base, installed the tarball into a clean temp directory, exercised the packed entry point. Ran "release review preserves" probes for each pending changelog fix against the frozen base, so the claims are about the releasable set. Manifest and lockfile compared between worktree and base: no drift.

## 5. Live lanes

- Node lanes: one binary per major (22 and 4 in the actual run) in `$BASE/hosts/`, full test suite per lane, resolved cohort recorded per lane.
- Host lanes: host 1.4.3 and 1.15.3 binaries copied into `$BASE/hosts/`, the adapter's host-path environment variable pointed at the copy, sibling SDK versions pinned and verified per lane.
- TUI lane per host version: real pty, startup frame, one driven interaction, clean shutdown, terminal restored.
- Data-path journey: create, read, transfer, verify, and repair operations through the CLI on a disposable store.

Every lane got its own log area. One lane's install initially stalled on a network hiccup: rerun, not a finding.

## 6. Verdict

```text
Stance: candidate (for: local release candidate)
Established: 4/4 gates pass on frozen base (logs: /tmp/vr-base/logs); artifact parity (clean-install probe pass); 4 runtime lanes + 2 host lanes + TUI + data-path journey all green
Blockers/gaps: CI unobserved (next: recheck once the workflow finishes)
Deferred: paid-provider lane deferred by user (leaves unsupported: paid-path sign-off)
```

After CI went green, the stance moved to `sign-off` at the sought level, with the deferred lane still named. No tagging or publication happened as part of the verdict.
