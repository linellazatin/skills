# Verdict and stance

The verdict is the only output that matters. It states a stance for the sought level, and every claim inside it traces to an observation.

## Stance taxonomy

- `blocked` — at least one declared gate failed as a product defect, the frozen install failed, or a probe contradicts a fix the candidate claims. Nothing else is claimed.
- `candidate` — every declared gate passed on the frozen base; the candidate is releasable in principle. CI or platform checks that were not observed keep the stance at candidate, never above.
- `sign-off` — every required observation for the sought level is established: gates, artifact parity where the release ships artifacts, declared compatibility lanes, and CI results where the repository's release process requires them.

Stance is set by evidence, not by time spent. A long pass that never observed CI stays `candidate`.

## Capping rules

- Failed frozen install caps the stance at `blocked`; record the install log.
- A lane or artifact tier that was not run caps the stance at `candidate` with the gap named, when the sought level requires it.
- An explicit user deferral narrows the acceptance scope. It never upgrades the stance and never converts a missing observation into a passing one.
- Setup errors and environment failures are not product failures; they cap nothing but must be named in gaps when they left a required observation unmade.

## Schema

```json
{
  "candidate": {
    "description": "working tree at HEAD + uncommitted, or tag v1.2.3",
    "baseline": "/path/to/base/baseline.json"
  },
  "level_sought": "gate pass | local release candidate | sign-off",
  "stance": "blocked | candidate | sign-off",
  "established": [
    {"claim": "full test suite green on frozen base", "observation": "run_gates: test gate exit 0, log /path/logs/test.log"}
  ],
  "gaps": [
    {"missing": "CI results", "why": "not yet observed", "next": "recheck CI once workflow finishes"}
  ],
  "deferred": [
    {"decision": "user deferred the OS lane", "leaves_unsupported": "sign-off for that platform"}
  ]
}
```

## Report text

```text
Stance: candidate (for: local release candidate)
Established: 6/6 gates pass on frozen base (logs: /path/logs); artifact parity for the packed npm artifact (clean-install probe pass)
Blockers/gaps: CI unobserved (next: recheck after 10 min); OS lane unverified (no host available)
Deferred: user deferred the paid-provider lane (leaves unsupported: paid-path sign-off)
```

Omit empty sections. Keep the full per-gate and per-lane tables in the working record; the report carries counts, log locations, and the claims.

## Anti-patterns

- Sign-off from gate-only evidence in a repository whose release process requires CI.
- `candidate` language without a frozen base ("looks good" is not a stance).
- Listing a deferred check under `Established` or omitting it entirely.
- Verdict that also performs the release: tagging, publishing, or committing is a separate authorization.
