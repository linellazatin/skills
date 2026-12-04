# Observed caveats

Failure modes seen in real release-readiness runs. Rule these out before claiming a product failure.

## Setup errors mistaken for product failures

- **Environment variable expecting an executable path.** `spawn <bin> ENOENT` often means the variable points at a missing file, not that the product is broken. Check that the path exists and is executable; correct the invocation and rerun.
- **Missing interpreter in the lane environment.** `python3: command not found` on a host that does not ship the interpreter is an environment defect. The gate result is unverified, not failed.
- **Timeout during long installs.** A stalled install is an environment or network issue. The install log shows where it stopped; a timeout is not a gate failure.
- **Wrong working directory.** Gates that assume the repository root fail silently or write artifacts in the wrong place when run from a subdirectory. Run inside the base checkout with the cwd set explicitly.

## Cohort drift

- A top-level pin that resolves a sibling dependency to a newer or older incompatible version produces adapter failures against the wrong target. Record the resolved cohort before attributing the failure to the product.
- Lockfile drift between the working tree and the base: dependency changes made after the base was created invalidate gate results. Re-freeze and rerun the affected gates.

## Terminal and state residue

- TUI teardown residue: the app exits but leaves the terminal in an alternate screen or with mouse capture on, corrupting the next lane's output. Verify post-shutdown terminal state.
- Probes or generated artifacts written into the working tree pollute the candidate. Keep probes in the base or a temp area; the working tree stays read-only.
- Parallel lanes sharing a writable store or temp location interfere. Give each lane its own store and log area, or serialize stateful lanes.

## Artifact vs source confusion

- A source test pass does not exercise the packed artifact. `npm pack` output, wheels, and binaries can differ from the source tree in entry points, bundled files, and dependency resolution. Exercise the built copy.
- A lockfile that does not match the manifest (missing or stale) makes the frozen install non-reproducible. Treat an install that fails on a missing lockfile as an environment defect that caps the stance.

## What these mean for the stance

Each of these, when it left a required observation unmade, caps the stance at `candidate` with the gap named. None of them justifies `blocked` on its own — `blocked` requires a product defect, and each of these is an environment or setup defect until proven otherwise.
