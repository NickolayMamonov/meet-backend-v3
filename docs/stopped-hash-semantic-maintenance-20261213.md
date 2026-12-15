# Stopped predecessor hash semantic maintenance

Scope: local correction on `268bb48f3ec2df52741ec790d8b08527d54bc824`.
Only the stopped helper, its tests and this document may change.

## Checklist

- [x] Read operator authorization, execution evidence, helper, tests, production
  Compose, Dockerfile, shell witness/recheck integration and prior verification.
- [x] Implement explicit fail-closed effective-setting comparison.
- [x] Add semantic drift, unsupported-setting, witness and prewriter regressions.
- [x] Run focused root Linux tests and relevant offline contracts/syntax checks.
- [x] Obtain independent working-diff review and address findings.
- [x] Verify delivery scope: only the two scripts and this document.

The supplied session CWD was an older unrelated dirty worktree. The coordinator
explicitly authorized normal `kent worktree enter 595` after the edit guard
blocked cross-worktree editing. No manual metadata change was made; the older
dirty worktree is untouched. Preserve untracked `.offline-tools/`.

The deployed hash discrepancy has no established root cause. No server,
network, provider, device, GitHub, SQL or deployment action is authorized here.
All admission data remains in memory; errors stay redacted.

## Supported fallback profile

Only unequal, well-formed 64-hex hashes use the new semantic proof. The previous
matching-hash admission profile is retained. Every previous admission check
still executes, including all target runtime checks in the unchanged caller.

The additional proof admits only the existing production service shape:
immutable image, inherited entrypoint/empty command, image-plus-rendered env,
fixed user/hardening, bounded logging, memory limit, `/tmp` tmpfs, the two
existing exact health commands, loopback TCP port, named default network and
uploads volume, plus the optional existing read-only credential bind.
Network endpoints require the exact generated service/container alias set
after excluding optional full/short container IDs. Missing/custom aliases
reject; optional DNS names must match that set (absent/null is supported for
older/stopped Engine serialization). Static IPAM, links and driver options
reject. The coordinator explicitly approved a bounded legacy dynamic-endpoint
profile: validated retained IPv4/prefix/gateway and endpoint ID, with MAC empty
or exactly `02:42` plus assigned IPv4 bytes. Arbitrary/random MAC variants
reject. This is a supported effective-default shape, not proof of MAC provenance
or actual server compatibility; no live observation was authorized or made.
Stop timeout must match rendered positive whole seconds (Compose's omitted
default is 10 seconds; production explicitly sets 30). Inherited working
directory, stop signal and exposed ports must match image inspect. Unknown
service/runtime fields, nested options and nondefault unhandled Engine
resource/security settings reject, including falsy unknown settings.

Build/dependency metadata is creation-only: it does not change this stopped
container, and the unchanged caller recreates only backend with
`--no-build --no-deps --pull never`. Docker-generated hostname is accepted only
as the container ID prefix. Explicit Engine defaults are type-sensitive;
unsupported Engine versions/default serialization intentionally fail closed.
Native daemonless Compose rendering exposed explicit `entrypoint`/`command`
nulls and empty network `ipam`; these exact defaults are supported, not
nonempty overrides.

The witness now additionally binds the current calculated hash and complete
current environment input. The stored label hash remains bound through the
whole inspect record. The unchanged shell rechecks this witness and trusted
file/container identities under its existing lock before protected writers;
no new shell inputs or live observations were needed.

## Verification history (December 15, after operator service restart)

- Earlier root Linux run: 19 tests, 18 passed, one native-Windows-only skip.
- Native Compose initially exposed unsupported serialized defaults; corrected
  the bounded schema and reran its daemonless fixture successfully.
- An initial local test attempt omitted `jq.exe` from its explicit PATH and
  failed; corrected runs use the existing untracked adapters unchanged.
- The prior reviewer stream/runtime was lost around the operator's Kent
  restart; no review success is inferred from that attempt.
- Independent reviewer `c16b05bb-b89a-463c-9066-cb2918331d26` identified missing
  endpoint-alias comparison and boolean-as-zero acceptance in health
  start-interval/restart retry defaults. Both were corrected with negative
  regressions and explicit default endpoint positives. Follow-up findings
  tightened required aliases, coherent dynamic endpoint tuples and image
  defaults. Static re-review found no remaining blocker; exact-head closure
  follows the local commit.
- Updated root Linux run before those review corrections: 20 tests, 19 passed,
  one Windows-only skip, 211.993 seconds. Native Windows: 20 tests, 11 passed,
  nine Linux-only skips, including actual daemonless Compose rendering/hash.
- Provider startup/TERM/INT/HUP fixture passed. Broader workflow sweep initially
  failed an unrelated forward-reconcile `pointer-ready`/EMFILE publication
  assertion; that exact test subsequently passed both in the worktree and a
  mode-preserving Linux archive of the unmodified base.
- Extra state-admission suite: Windows-backed checkout gives executable bits
  to retained historical nonexecutable fixtures (38 pass, two errors). A
  mode-preserving Linux archive resolves those errors (39 pass, one failure),
  but its isolated historical-oracle PATH cannot run the preexisting Windows
  jq adapter (exit 127). No permission or source check was relaxed. This
  supplementary suite is environment-blocked, not counted as passing.
- A second overlapping root sweep failed a different forward-reconcile
  pinned-ancestor identity assertion. The isolated sequential full workflow
  sweep then **passed** without source/test-oracle changes: credential 20/20,
  forward-reconcile 98 tests (96 passed, two optional Linux Compose CLI skips),
  public probes, staged closed-beta compatibility and retention all passed.
  Root fixture suites are serialized because they observe shared pinned
  ancestors; no assertion/production permission check was weakened.

Verification uses installed Ubuntu WSL Python as root and the preexisting
`.offline-tools/jq`/`git` adapters, with the installed WinGet jq directory and
Windows Git directory on PATH. The workflow sweep uses the existing
`.offline-tools/run-retention.sh` same-filesystem fixture runner. These
untracked tools were not edited. The default `/bin/sh` shell and Windows Store
`python` alias were unavailable; commands use explicit `cmd.exe`, Ubuntu WSL
and installed Windows Python paths instead. No tools were downloaded.

## Final verification

On the final Python source/test bytes:

```text
Root Ubuntu WSL focused suite:
Ran 21 tests in 212.871s
OK (skipped=1)  # Windows-only daemonless Compose fixture

Native Windows focused suite:
Ran 21 tests in 1.931s
OK (skipped=9)  # Linux workflow shell and root runtime fixtures
```

Final tests cover the approved dynamic endpoint profile, exact generated
aliases, custom/missing aliases and static IP/MAC/invalid endpoint rejection,
typed nested defaults (including boolean console dimensions), stop grace,
behavior/security mismatch, unsupported fields, both hash witnesses,
last-prewriter drift, enabled credentials and unchanged target failure checks.
Python AST parsing, unchanged caller Bash syntax and `git diff --check` passed.
The isolated full workflow sweep above passed. The supplementary retained
historical-oracle suite remains environment-blocked, not green.

Exact commit/tree, changed-file hashes and independent exact-head review
closure are supplied in the final handoff after committing this document.

## Limits

This is offline source/test evidence, not live Engine compatibility or release
readiness evidence. Actual Docker Compose **rendering/hash only** was checked
without a daemon; actual Engine inspect is represented by fixtures. The helper
intentionally rejects unsupported fields/default variants rather than inferring
equivalence. PostgreSQL/volume witnesses are identity/storage evidence, not SQL
or row-level preservation proof. No source was fetched or pushed, no hashes or
active configs were rewritten, and no new server/device/provider/network/SQL
operation or deployment was performed. Deployment and diagnostic grants remain
consumed; another deployment still requires separate explicit authorization.

## Follow-up: declared Engine Binds representation (December 15)

The coordinator supplied new redacted deployment/diagnostic evidence in
`backend-semantic-fix-deploy-authority-20261215.md`: the separately authorized
deployment and read-only diagnostic are both consumed. All admission requires
completed except the `HostConfig.Binds` default restriction. No actual Binds
values were observed by this implementation agent or inferred from that fact.

Existing semantic-comparator authorization covers a bounded local correction
for explicitly declared bind-string representations. Do not ignore nonempty
Binds: prove exact declared source/target/access with a closed option set,
consistent effective mounts and typed Mounts, rejecting unmatched, duplicate,
ambiguous, conflicting and malformed entries. Matching-hash historical behavior
and target checks remain unchanged. No caller/live/network/GitHub/server/
provider/device/SQL/HTTP/deploy actions are authorized.

- [x] Read new authority and verify worktree 595 at clean tracked HEAD
  `4774dab970a6eed4207a439582671f178c83afc3`; preserve `.offline-tools/`.
- [x] Read mount source/tests and define the narrow supported representation.
- [x] Implement comparator and positive/negative/witness/runtime regressions.

Supported strings use exactly `source:target:rw` or `source:target:ro`.
Each entry resolves to one declared mount with exact source and access.
Additional options reject. Duplicate destinations across Binds and typed Mounts
reject, including equivalent duplicates. Effective mounts continue through the
existing exact reconciliation. Generated fixtures exercise named volumes and
credential binds; actual deployment serialization values are unknown.

Focused verification: native Windows 22 tests, 1.987s, PASS (9 Linux-only skips);
root Linux 22 tests, 230.786s, PASS (1 Windows-only skip). After adding mixed
typed/string representation cases, native AdmissionTests: 14 tests, 1.936s,
PASS (1 Linux-only skip). Caller Bash syntax and `git diff --check` PASS.
The historical supplementary state-admission suite has the previously recorded
Windows executable-mode / isolated-PATH jq adapter environment limitation.
Serialized broader workflow PASS: 20 credential tests; 98 forward tests in
238.266s (2 optional Linux Compose CLI skips); public probe, staged closed-beta
and retention fixtures PASS.

- [x] Run serialized focused Linux/native and relevant workflow verification.
- [x] Obtain independent source review (reuse reviewer
  `c16b05bb-b89a-463c-9066-cb2918331d26` if available).
- [x] Commit only the two Python files and this document; report exact
  commit/tree/changed-file hashes/results/limitations without pushing.

Independent reviewer `c16b05bb-b89a-463c-9066-cb2918331d26` approved source commit
`e97b68cfe4c86b07e0e51f588b320227a6733417`, tree
`a02dca518afbebf058ae25bbc820e1927df7371b`, with zero blocking findings.
Reviewer independently passed `AdmissionTests.test_bind_strings` and diff check.
Final delivery includes this documentation-only completion record; exact final
commit/tree confirmation is recorded in the delivery report.

## Follow-up: confirmed mount-order instability (December 15)

Coordinator authority `backend-mount-order-fix-state-20261215.md` records two
passing admissions with unequal witnesses/raw backend records, differing only
in backend Mounts array order. The deployment and diagnostic grants are consumed.
The authorized caller scope now includes stopped-route inspection equality.

- [x] Verify worktree 595 at a1db924 and preserve `.offline-tools/`.
- [x] Share backend Mounts canonicalization between witness and stopped-route
  shell equality, including both previous_inspect assignments.
- [x] Add permutation, field-drift, malformed/duplicate and runtime regressions.
- [x] Run serialized focused/native/workflow tests and syntax checks.
- [x] Commit scoped helper/test/caller/document changes locally.
- [x] Obtain independent source-revision approval; final documentation revision
  confirmation is included in the delivery report.

Canonicalization sorts only backend top-level Mounts by unique absolute
Destination, retaining every field/value. Other arrays retain their order.
The helper CLI accepts private inspect JSON on stdin for the stopped-route
caller. Healthy and target inspection paths retain their existing handling.

Focused verification: native Windows 24 tests in 2.162s PASS (10 Linux-only
skips); root Linux 24 tests in 265.986s PASS (1 Windows-only skip).
The alternating-mount-order enabled-credential deployment fixture passed every
stopped recheck and completed target verification. Existing real-drift and
target-failure fixture coverage passed. Caller Bash syntax and diff check PASS.
Serialized broader workflow PASS: 20 credential tests in 0.048s; 98 forward
tests in 342.494s (2 optional Linux Compose CLI skips); public probe,
closed-beta staged archive and retention fixtures PASS.

Independent reviewer `c16b05bb-b89a-463c-9066-cb2918331d26` approved
`d78de1af5c2ea853658df9e8aee438d4ea1d8e15`, tree
`0d81fd3857a340f456fdc26e772852e358829bc2`, with zero blocking findings.
Independent checks: native AdmissionTests 15 tests PASS (1 skip);
root Linux alternating mount-order runtime test PASS; root Linux healthy,
restrictive-flag and hash-drift/target-check tests PASS (3 tests); Bash syntax,
diff and commit whitespace checks PASS. Actual mount-order variation is
represented by generated offline fixtures.
