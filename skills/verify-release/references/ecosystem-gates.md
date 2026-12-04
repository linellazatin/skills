# Ecosystem gate recipes

Gate recipes by ecosystem. The CI workflow files (`.github/workflows/` or equivalent) are the authoritative manifest: start from what the repository declares, then use these recipes to fill in commands. Every command runs inside the base checkout unless stated otherwise.

## npm / Node

- Frozen install: `npm ci` (requires a lockfile; a missing lockfile is an environment defect that caps the stance).
- Test: the repository's test script, commonly `npm test` or `npm run test`; run the declared suite, do not invent one.
- Audit: `npm audit --audit-level=high` — high and critical block; lower severities are triaged findings with an owner and decision, not failures.
- Version/metadata consistency: run the repository's release-metadata test if one is declared (names vary; look in the CI workflow).
- Whitespace/diff hygiene: `git diff --check` — this reads git state, so run it in the **working tree**, not the base (the snapshot has no `.git`).
- Artifact parity: `npm pack` into the base, then install the tarball into a clean temp directory and exercise the packed entry point, not the source.
- Runtime lanes: one Node binary per lane in `$BASE/hosts/`, invoked explicitly by path.

## Python

- Frozen install: `python3 -m venv $BASE/venv` then `$BASE/venv/bin/pip install -r requirements*.txt` (or the repository's declared install target). Record the venv path.
- Test: the declared suite, commonly `pytest`; use the venv interpreter.
- Audit: `pip-audit` when the repository declares it; otherwise note the check as unverified rather than substituting a weaker signal.
- Artifact parity: build the declared distribution (`python3 -m build` when declared), then install the built wheel into a fresh venv and exercise the entry point.
- Runtime lanes: one interpreter per lane in `$BASE/hosts/` (e.g. downloaded CPython builds), each with its own venv.

## Rust

- Frozen install/lock: `cargo build --locked` (the lockfile is the cohort pin).
- Test: `cargo test`.
- Audit: the repository's declared audit step (RustSec advisory DB when present); needs network — an offline audit run is unverified, not passed.
- Artifact parity: `cargo package` when the repository publishes crates; build the packed `.crate` in a temp directory.
- Runtime lanes: one toolchain per lane via `rustup` toolchain pins in `$BASE/hosts/`.

## Go

- Frozen lock: `go mod verify` plus `go build ./...` (module cache is the cohort; record `go env GOFLAGS` and the module graph if drift is suspected).
- Test: `go test ./...`.
- Static checks: `go vet ./...` when declared.
- Artifact parity: `go build -o $BASE/hosts/bin/app ./...` and exercise the produced binary.
- Runtime lanes: one toolchain per lane; `GOTOOLCHAIN` pins in the lane environment.

## Generic

- Build files: `Makefile` targets (`make check`, `make test`) when present.
- CI manifest: read the workflow files first; each job's steps are the gate list. The gate runner takes exactly those commands.
- Git-state gates (whitespace, diff status) run in the working tree, read-only.
- Severity gate applies to every ecosystem's audit step: high/critical block, lower severities are triaged findings.

## Manual fallback

Without Python, the gate runner's contract is trivial to replicate by hand: run each named command inside the base checkout with the base environment applied, write `logs/<name>.log` (stdout+stderr combined) and `logs/<name>.exit` (the exit code), then summarize: pass if every exit is 0, else fail, with per-entry log locations. Label the run as manual in the verdict.
