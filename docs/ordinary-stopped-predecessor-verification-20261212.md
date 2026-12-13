# Ordinary stopped-predecessor deployment: implementation evidence

Execution date: December 12, 2026 (MSK). The authorized December 10 plan
filename is retained as a historical filename, not an execution date.

Worktree: `C:/Users/whysoezzy/.kent/worktrees/mee2-61/595`
Branch: `fix/ordinary-stopped-backend-deploy-20261210`
Base: `7ac8d062f08188f6d39de4b80c0c2fee1af6f5f6`

## Delivered behavior

- The workflow input `stopped_predecessor` defaults to false. The matching CLI
  flag is accepted only for ordinary deploy, `manual-stop`, no rollback drill,
  no pending-LocationIQ transition, no historical forward reconciliation, and
  no closed-beta safety mode. Duplicate flags are rejected.
- Admission enumerates **all** project/backend containers, including stopped
  orphans, and requires exactly one exited predecessor. It uses inspect,
  Compose rendering/hash and file identities only: no predecessor exec,
  upload-write test, or HTTP probe.
- A separate inspect-only helper validates release/image identity, effective
  image-plus-Compose environment, **every current production-env entry**,
  user/entrypoint, hardening, exact healthcheck command/timing agreement,
  loopback port, network and mounts, healthy PostgreSQL and named volumes.
  The only admitted health commands are the exact curl command for `/meetings`
  or the production base Compose `/actuator/health/readiness` command. This
  does not alter the target's existing `/meetings` runtime requirement.
- The helper returns a hash, not inspected environment data. Its input travels
  through stdin, not secret-bearing command-line arguments. Docker state,
  container ID/Created, image/rendered config, env/config inode/content
  identities, PostgreSQL start identity and volume witnesses are rechecked
  under the existing deployment lock before protected writers.
- Initial admission failures do not publish a release-state directory or
  change production env/Compose/service state. Existing lock-directory setup
  remains. Late drift leaves recovery evidence and performs no service writer.
- The existing ordinary target proof, provider credential preparation and
  verification, env updater, backend-only recreation, target health/exec/upload/
  HTTP checks and manual-stop handling remain in use. PostgreSQL/volume
  witnesses are additionally checked after target startup and before commit.
  No old-backend restart, dependency recreation, `down -v`, or volume removal
  was added.
- The helper is included in checksum-bound workflow staging. Focused offline
  tests are wired into the CI scripts job.

No ancestry recovery, incident-state adoption, provider setting, migration,
application or shared healthy-runtime-helper changes were made.

## Verification

### New focused tests

`python3 -B scripts/test-test-vps-stopped-predecessor.py -v` on root Ubuntu WSL:

- Actual workflow deployment step through fake SSH/Docker/curl, running the
  real coordinator, provider helper, Compose wrapper, updater and target
  runtime checks; successful terminal publication.
- Provider-disabled and provider-enabled credential-preserving success;
  readiness predecessor admitted and normal meetings target verified.
- Existing healthy ordinary deployment without the opt-in still succeeds,
  including predecessor and target exec checks.
- Default-off and invalid-mode combinations; absent/ambiguous/running
  predecessor, missing current env, bad config hash/healthcheck and unhealthy
  PostgreSQL rejected before mutation.
- Initial and last-prewrite container/config-inode drift and late ambiguity
  rejected; no stopped exec/probe or backend writer.
- Startup failure before/after recreation, unhealthy target, target-env
  mismatch, upload-write failure, HTTP failure, failed stop, PostgreSQL restart
  and volume drift fail closed; manual-stop never rolls back/restarts old.
- Pure admission mutations cover identity, image platform, duplicate env,
  hardening, healthcheck, network, ports and mounts; output redaction and
  volatile PostgreSQL health-log exclusion.
- Workflow dispatch restrictions, staging checksum coverage and CI wiring.

Native Windows Python runs the portable admission tests. Native Docker Compose
`config --format json` and `config --hash backend` are checked against the
actual production Compose and the coordinator's emitted runtime override,
for both supported predecessor health commands. These commands do not contact
a daemon or start containers. Linux-only process tests skip on Windows; the
Windows-only serialization test skips on WSL.

### Existing regression checks

- `test-test-vps-deploy-workflow.sh`: passed end to end using the local
  environment adapters described below. Includes provider credential tests
  (20), forward-reconciliation tests (98, two Compose-CLI-unavailable skips),
  public-probe matrix, staged closed-beta compatibility and retention.
- `test-test-vps-provider-forward-reconcile.py ShellIntegrationTests`: all
  15 passed independently, including actual historical coordinator/workflow
  routes and failure handling.
- `test-test-vps-locationiq-pending-off.py`: all 31 passed.
- `test-test-vps-provider-startup.sh`: passed actual CLI startup and
  TERM/INT/HUP pre-mutation cleanup dispatch cases.
- `test-timepad-manual-stop.sh`: passed (9 tests);
  `test-timepad-workflow-routing.sh`: passed.
- `test-test-vps-provider-runtime.sh --filesystem-only`: passed, including
  ACL/no-follow/private-read/credential-reuse/cleanup checks.
- `test-test-vps-retention.sh`: passed with same-filesystem temporary fixtures.
- `test-script-execution-contract.sh`: passed.
- Bash syntax for changed shell scripts, native Windows ShellCheck
  (`--external-sources --severity=warning`), actionlint for both changed
  workflows (`-shellcheck=`), and `git diff --check`: passed.

### Environment issues and corrections

Installed tools used: Windows Python 3.14.5, WSL Python 3.14.4/Bash 5.3.9,
Windows Docker Compose 5.3.0, jq 1.8.2, ShellCheck 0.11.0 and actionlint 1.7.12.

No dependencies were downloaded. The preexisting `.offline-tools/jq` adapter
uses the already installed Windows jq. Root-only WSL fixture paths were not
readable through Windows UNC, so that **untracked, offline-only** adapter now
copies fixture inputs to temporary adapter-local files before invoking jq.
No production permission check was relaxed.

Native WSL Git cannot resolve this Windows worktree's absolute `.git` pointer.
An untracked adapter invokes local `git.exe`, converting absolute path
arguments. The first unadapted workflow/execution-contract attempts failed
for this reason; adapted reruns passed.

The retention fixture initially failed with `Invalid cross-device link`
because WSL `/tmp` and `/var/lib` are different filesystems. An untracked
runner redirects only that fixture's `mktemp` prefix to `/var/lib`, preserving
the test's real hard-link and identity assertions. Both the standalone
retention test and the complete workflow suite then passed.

Initial focused-fixture failures (numeric run-key requirement, workflow
`GITHUB_ENV`, Windows CRLF expectation) were corrected in the test harness.
None required weakening production admission.

Adapters and generated bytecode remain under untracked `.offline-tools/`;
no binaries or adapters are included in the implementation commit.

## Limits and handoff

This is offline implementation evidence, **not deployment authorization or
live-node readiness proof**. Engine inspect fixtures are modeled records;
actual Compose serialization was checked separately. No real-daemon deployment
or real-image runtime test was run; WSL has no native Docker CLI available for
the two optional existing Compose serialization tests. No network, fetch,
download, push, merge, server operation, SQL, provider API call, or new agent
was used.

An exited predecessor whose current `.env.production` differs from its
inspected effective environment is deliberately rejected. In particular,
missing/different GEOCODER/LOCATIONIQ entries are not silently tolerated and
are not repaired by this mode.

Volume/container identity checks are not row-level preservation proof.
Application startup/Flyway/scheduler/provider side effects remain those of
an ordinary deployment and require the separately authorized exact release
decision. Independent review belongs to the parent; remote reconciliation,
delivery and deployment remain separate.
