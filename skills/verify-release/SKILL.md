---
name: verify-release
description: Assess release readiness of a codebase before tagging or publishing. Freeze the release candidate, run the repository's gate suite, verify delivered artifacts and live runtime lanes, and issue a sign-off verdict. Use for release-readiness reads, release-candidate (RC) checks, pre-release sign-off, and release gating. Readiness of a specific fix or phase, and contract-based defect review, are different primary outcomes.
license: MIT
compatibility: Core instructions need file read and command execution. Bundled helpers need Python 3 (standard library only), no network or external packages; manual fallbacks are provided where Python is unavailable.
---

# Establish release readiness

Tie every release-readiness claim to a frozen candidate and an observation that reaches the delivered artifact, not just the working tree.

## Entry route

- **Inputs:** candidate scope (working tree, commit, or tag), sign-off level sought, the repository's declared gates (CI workflows, package scripts), and available runtime or host environments.
- **First action:** name the candidate, choose the scope tier, and derive the gate list from the repository's own manifests before running anything.
- **Core loop:** freeze → gates → artifact parity → live lanes → verdict.
- **Stop condition:** every required observation for the sought sign-off level is established, or report a capped stance with the missing observations named.

Assessment is read-only with respect to the working tree: all evidence comes from the frozen base, and probes live in the base or a temp area. Verification never authorizes tagging, publication, or commits. A host or runtime that cannot be installed is **unverified, not failed**; name the missing observation. A setup error (missing interpreter, environment variable expecting an executable path, `spawn ENOENT`) is an invocation defect, not a product failure; correct the invocation and rerun. The [worked example](references/worked-examples.md) traces one full pass on a multi-package, multi-host repository.

### Route card

| Condition | Next action and minimum evidence | Stop or handoff |
| --- | --- | --- |
| Whole-repository release read | Full pass at the chosen tier; verdict with stance. | Stance matching the evidence; sign-off only with every required observation established. |
| Gate outcome only ("will CI pass") | Tier 1: gates from the repository's CI manifests. | Gates-only verdict with coverage labeled; no artifact or lane claims. |
| Delivered-artifact question (packaging, installer, tarball) | Tier 2: gates plus artifact parity on the built artifact. | Artifact-claimed verdict; source passes do not substitute. |
| Compatibility-matrix repository (runtime or host versions) | Tier 3: gates, parity, and pinned cohort lanes. | Lane verdict per runtime/host; unrun hosts remain unverified. |
| Fix or phase readiness, or defect review only | Route to a scoped-readiness or defect-review skill if one is installed (for example `verify-work`, `review-code`); otherwise report it as out of scope. | This skill does not establish scoped readiness or report contract defects as its outcome. |

## 1. Scope and stance

1. Name the candidate precisely: working tree (including uncommitted changes), a commit, or a tag. If the request leaves it ambiguous, ask one focused question.
2. Name the sign-off level sought: gate pass, local release candidate, or sign-off. The level sought bounds the verdict.
3. Choose the scope tier from the request and what the repository declares: Tier 1 gates; Tier 2 gates plus artifact parity; Tier 3 gates, parity, and live compatibility lanes. Do not add undeclared tiers silently; record what was skipped and why.
4. Confirm read-only scope. Fixing defects found during the pass is separate authorization; route findings to the workflow that owns corrections.
5. Record the run plan: base location, gate list with sources, artifact checks, lanes, and where the report goes.

## 2. Freeze the candidate

1. Build a disposable base with `scripts/make_base.py` (Python 3 standard library): a snapshot of the working tree, an isolated environment runner, `logs/` and `hosts/` areas, an install record, and a per-file sha256 baseline manifest. Manual fallback: copy the tracked files to a temp directory yourself and label the snapshot's coverage.
2. Snapshot tracked files by default; include untracked files only when the release set includes them, and label that choice.
3. Keep the baseline manifest: it is the evidence anchor for later drift checks and for "release review preserves" probes.
4. Install inside the base using the repository's own frozen install command (`make_base.py` auto-detects `npm ci` from `package-lock.json`; pass `--install-cmd` for other ecosystems, or skip install when gates do not need it). Record the install exit; a failed install caps the stance.
5. Without Python, perform the fallback manually and label the coverage: what the manual snapshot includes and excludes.

## 3. Run the gates

1. Derive the gate list from the repository's own declarations: CI workflow files are the authoritative manifest; package manifest scripts and build files supply the rest. Ecosystem recipes: [gate recipes](references/ecosystem-gates.md).
2. Run the gates through the base with `scripts/run_gates.py` (Python 3 standard library): each gate gets `logs/<name>.log`, `logs/<name>.exit`, and one machine-readable JSON summary. Manual fallback: run each gate into a log, capture the exit code, and summarize yourself.
3. Include every gate the repository declares, typically: frozen install, full test suite, dependency audit, version/metadata consistency, whitespace or diff hygiene, and build checks. Apply the audit severity gate: high and critical block; lower severities are triaged findings with an owner and decision, not silent failures.
4. Investigate a failed gate before continuing dependent checks. Classify each failure as product, environment, or setup; only product failures affect the stance.
5. Record per gate: name, command, exit, log location, and what the result establishes.

## 4. Verify artifact parity

1. Where the release ships an artifact (package tarball, wheel, binary, installer), build it from the frozen base and exercise the artifact. A source pass does not establish artifact parity; run the packed or built copy against a clean consumer or temp environment.
2. Compare dependency manifests and lockfiles between the working tree and the base; report drift as a parity finding even when gates pass.
3. For each fix the pending changelog or release notes claim, run a "release review preserves" probe inside the base: a small test that exercises the fixed behavior against the frozen candidate. The claim is then about the releasable set, not the development tree.
4. Keep probe files in the base or a temp area; never in the working tree. A probe that contradicts a fix claim means the candidate is wrong; name the artifact and the mismatch.
5. Report parity per artifact: what was built, what was exercised, and what remains unexercised.

## 5. Exercise the live lanes

1. Where the repository declares a compatibility matrix (language runtimes, host versions, platform matrix), run one lane per declared version with the full cohort pinned: the top-level version and its siblings must resolve to a coherent set. A top-level pin alone does not establish the lane; cohort drift is a known failure mode. [Lane mechanics](references/compat-lanes.md).
2. For host CLIs or adapters: copy the host binary into the base's `hosts/` area and point the relevant environment variables at the copy. Never exercise the user's real host state; never run paid or interactive provider paths without authorization.
3. Where a terminal UI ships, exercise the rendered terminal, not just the headless API: startup, one real interaction, and shutdown. Pattern in [lane mechanics](references/compat-lanes.md).
4. Simulate the normal data paths the documentation promises through the delivered CLI or API on disposable stores: create, read, transfer, verify, and repair operations.
5. A lane whose runtime or host cannot be installed stays unverified; record the attempted install and the missing observation.

## 6. Issue the verdict

1. Use the schema and stance taxonomy in [verdict and stance](references/verdict.md): `blocked`, `candidate`, or `sign-off`.
2. Let evidence set the stance: passing gates support at most `candidate` while repository CI or platform checks remain unobserved. `sign-off` requires every required observation for the sought level, including CI results when the repository's release process requires them.
3. Every established claim carries its observation (command, log, result). Every gap names the exact missing observation.
4. Record explicit user decisions (deferred checks, narrowed acceptance) and keep the unverified evidence unverified; a deferral changes the acceptance scope, not the observation.
5. The verdict does not tag, publish, commit, or start publication; those are separate authorizations. [Observed failure modes](references/observed-caveats.md) to rule out before claiming a product failure.

## Failure branches

- **No Python available:** manual fallback for each helper, coverage labeled, verdict structure unchanged.
- **Non-Git or untrusted working tree:** snapshot fallback; label what the snapshot cannot see (untracked, ignored files) and cap artifact claims accordingly.
- **Setup error in a gate or lane:** classify it, correct the invocation, and rerun; never report it as a product failure and never silently widen the gate.
- **Audit severity gate trips:** high/critical block the stance at `blocked` or `candidate` per severity; lower severities become triaged findings with owner and decision.
- **Probe contradicts a fix claim:** report the mismatch against the frozen candidate; apply corrections only within already-authorized implementation scope, then re-freeze and rerun affected gates.
- **Base or temp space runs out:** treat as environment failure, clean up, and rerun the affected checks from the baseline; do not partial-run dependent lanes.

## Completion check

- [ ] Candidate named and frozen; baseline manifest recorded.
- [ ] Every gate the repository declares has a result (pass, fail, or unverified) with its log.
- [ ] Delivered artifacts exercised where the release ships them, not only source.
- [ ] Each pending changelog-claimed fix has a preserves probe against the base.
- [ ] Declared lanes ran with pinned cohorts; unrun hosts and runtimes are named as unverified.
- [ ] Stance matches the evidence; no tagging, publication, or commit implied.

Keep the full gate and lane tables in the working record; the final report omits empty fields:

```text
Stance: blocked | candidate | sign-off (for the level sought)
Established: <gates, artifacts, lanes with counts and log locations>
Blockers/gaps: <failed, partial, or unrun observations; next observation>
Deferred: <explicit user decisions and what they leave unsupported, when any>
```
