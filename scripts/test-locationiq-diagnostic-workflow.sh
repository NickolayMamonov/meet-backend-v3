#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
WORKFLOW=$ROOT_DIR/.github/workflows/configure-test-vps-timepad-token.yml
TMP=$(mktemp -d)
trap 'rm -r -- "$TMP"' EXIT
workflow=$(sed 's/\r$//' "$WORKFLOW")

fail() {
  echo "LocationIQ workflow fixture failed: $*" >&2
  exit 1
}

require_text() {
  local expected=$1 source=$2
  grep -Fq -- "$expected" <<<"$source" || fail "missing workflow contract: $expected"
}

reject_text() {
  local unexpected=$1 source=$2
  if grep -Fq -- "$unexpected" <<<"$source"; then
    fail "forbidden workflow contract present: $unexpected"
  fi
}

step_block() {
  local name=$1
  awk -v marker="      - name: $name" '
    $0 == marker { in_step=1 }
    in_step && /^      - name: / && $0 != marker { exit }
    in_step { print }
  ' "$WORKFLOW"
}

step_run() {
  awk '
    /^        run: \|$/ { in_run=1; next }
    in_run && /^        [^ ]/ { exit }
    in_run {
      sub(/^          /, "")
      print
    }
  ' <<<"$1"
}

require_text 'workflow_dispatch:' "$workflow"
require_text 'type: choice' "$workflow"
require_text 'default: timepad-token' "$workflow"
require_text '- timepad-token' "$workflow"
require_text '- locationiq-diagnostic' "$workflow"
require_text '- locationiq-delivery-off' "$workflow"
require_text '- locationiq-enable-only' "$workflow"
require_text '- locationiq-recover-v3-stopped-off' "$workflow"
require_text "if: github.ref == 'refs/heads/dev'" "$workflow"
require_text 'name: test-vps' "$workflow"
require_text 'test-vps-deploy-${{ github.repository }}' "$workflow"
require_text 'cancel-in-progress: false' "$workflow"
require_text "inputs.mode == 'locationiq-recover-v3-stopped-off'" "$workflow"
require_text 'ref: ${{ github.sha }}' "$workflow"
require_text 'StrictHostKeyChecking yes' "$workflow"
require_text 'expected_tooling_sha:' "$workflow"

validation=$(step_block 'Validate requested operation')
ssh_trust=$(step_block 'Establish strict SSH host trust')
stage=$(step_block 'Stage selected reviewed helper and shared trust module')
timepad=$(step_block 'Probe credential and configure only the token')
diagnostic=$(step_block 'Run LocationIQ fixture diagnostic only')
delivery=$(step_block 'Configure LocationIQ delivery OFF')
enable=$(step_block 'Enable LocationIQ only for approved deployed image')
recovery=$(step_block 'Recover stopped v3 backend with LocationIQ OFF')
cleanup=$(step_block 'Remove exact staged tooling')
runner_cleanup=$(step_block 'Remove runner SSH material')
for name in validation ssh_trust stage timepad diagnostic delivery enable recovery cleanup runner_cleanup; do
  [ -n "${!name}" ] || fail "missing workflow step: $name"
done

line_of() {
  grep -n -m1 -F -- "$1" "$WORKFLOW" | cut -d: -f1
}
validation_line=$(line_of 'name: Validate requested operation')
checkout_line=$(line_of 'name: Checkout exact reviewed tooling')
ssh_line=$(line_of 'name: Establish strict SSH host trust')
stage_line=$(line_of 'name: Stage selected reviewed helper and shared trust module')
timepad_line=$(line_of 'name: Probe credential and configure only the token')
diagnostic_line=$(line_of 'name: Run LocationIQ fixture diagnostic only')
delivery_line=$(line_of 'name: Configure LocationIQ delivery OFF')
enable_line=$(line_of 'name: Enable LocationIQ only for approved deployed image')
[ "$validation_line" -lt "$ssh_line" ] &&
  [ "$validation_line" -lt "$checkout_line" ] &&
  [ "$validation_line" -lt "$stage_line" ] &&
  [ "$validation_line" -lt "$timepad_line" ] &&
  [ "$validation_line" -lt "$diagnostic_line" ] &&
  [ "$validation_line" -lt "$delivery_line" ] &&
  [ "$validation_line" -lt "$enable_line" ] ||
  fail "mode validation must precede SSH setup, staging, and secret-bearing steps"

validation_run=$(step_run "$validation")
printf '%s\n' "$validation_run" >"$TMP/validate-mode.sh"
export EXPECTED_SOURCE_SHA=0123456789abcdef0123456789abcdef01234567
export EXPECTED_IMAGE_DIGEST=sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
export EXPECTED_IMAGE_ID=sha256:abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789
export EXPECTED_VERSION=1.2.3 DEPLOYMENT_RUN_KEY=123-1
export RECOVERY_ADMISSION=
for mode in '' timepad-token locationiq-diagnostic locationiq-delivery-off locationiq-enable-only; do
  output=$TMP/mode-output
  : >"$output"
  if [ "$mode" = locationiq-enable-only ]; then
    EXPECTED_TOOLING_SHA=abcdef0123456789abcdef0123456789abcdef01 \
      GITHUB_OUTPUT="$output" GITHUB_SHA=abcdef0123456789abcdef0123456789abcdef01 \
      REQUESTED_MODE="$mode" bash "$TMP/validate-mode.sh"
  else
    env -u EXPECTED_TOOLING_SHA GITHUB_OUTPUT="$output" \
      GITHUB_SHA=abcdef0123456789abcdef0123456789abcdef01 \
      REQUESTED_MODE="$mode" bash "$TMP/validate-mode.sh"
  fi
  grep -Fxq "mode=${mode:-timepad-token}" "$output" || fail "mode was not accepted: $mode"
done
export GITHUB_SHA=abcdef0123456789abcdef0123456789abcdef01
admission=$(python3 - <<'PY_ADMISSION_FIXTURE'
from datetime import datetime, timedelta, timezone
import json
now = datetime.now(timezone.utc).replace(microsecond=0)
print(json.dumps({
    "incident": "46757262962-1",
    "failure_evidence_sha256":
        "3aeb3a32833962381c392925d8a2a098bacbd020db4f9025a3d163869dda3c40",
    "backend_id": "a" * 64,
    "created_at": "2026-12-01T22:30:00Z",
    "admitted_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    "expires_at": (now + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
}, separators=(",", ":")))
PY_ADMISSION_FIXTURE
)
recovery_output=$TMP/recovery-mode-output
EXPECTED_SOURCE_SHA=268007f1777eeafa9779fdcada3bffabbb9e5774 \
  EXPECTED_TOOLING_SHA=$GITHUB_SHA \
  EXPECTED_IMAGE_DIGEST=sha256:126f4fe440a88ffa2d7733c7297d9d492af557866456df8955f62bc2715540eb \
  EXPECTED_IMAGE_ID=sha256:126f4fe440a88ffa2d7733c7297d9d492af557866456df8955f62bc2715540eb \
  EXPECTED_VERSION=1.7.1 DEPLOYMENT_RUN_KEY=46196561585-1 \
  RECOVERY_ADMISSION="$admission" GITHUB_RUN_ATTEMPT=1 \
  REQUESTED_MODE=locationiq-recover-v3-stopped-off GITHUB_OUTPUT="$recovery_output" \
  bash "$TMP/validate-mode.sh"
grep -Fxq 'mode=locationiq-recover-v3-stopped-off' "$recovery_output" ||
  fail "stopped-v3 recovery mode was not accepted"
encoded_admission=$(sed -n 's/^recovery_admission_b64=//p' "$recovery_output")
[ "$(printf '%s' "$encoded_admission" | base64 --decode)" = "$admission" ] ||
  fail "recovery admission was not passed as compact bounded stdin data"
for invalid_admission in '' '{"incident":"wrong"}' "$admission;echo unsafe"; do
  if EXPECTED_SOURCE_SHA=268007f1777eeafa9779fdcada3bffabbb9e5774 \
    EXPECTED_TOOLING_SHA=$GITHUB_SHA \
    EXPECTED_IMAGE_DIGEST=sha256:126f4fe440a88ffa2d7733c7297d9d492af557866456df8955f62bc2715540eb \
    EXPECTED_IMAGE_ID=sha256:126f4fe440a88ffa2d7733c7297d9d492af557866456df8955f62bc2715540eb \
    EXPECTED_VERSION=1.7.1 DEPLOYMENT_RUN_KEY=46196561585-1 \
    RECOVERY_ADMISSION="$invalid_admission" GITHUB_RUN_ATTEMPT=1 \
    REQUESTED_MODE=locationiq-recover-v3-stopped-off \
    GITHUB_OUTPUT="$TMP/invalid-recovery-output" bash "$TMP/validate-mode.sh" \
    >"$TMP/invalid-recovery.stdout" 2>"$TMP/invalid-recovery.stderr"; then
    fail "malformed recovery admission was accepted"
  fi
done
for invalid_tooling_sha in '' bad 0123456789abcdef0123456789abcdef01234567; do
  : >"$TMP/invalid-tooling-output"
  if EXPECTED_TOOLING_SHA=$invalid_tooling_sha REQUESTED_MODE=locationiq-enable-only \
    GITHUB_OUTPUT="$TMP/invalid-tooling-output" bash "$TMP/validate-mode.sh" \
    >"$TMP/invalid-tooling.stdout" 2>"$TMP/invalid-tooling.stderr"; then
    fail "missing, malformed, or mismatched tooling SHA accepted"
  fi
done
EXPECTED_TOOLING_SHA=$GITHUB_SHA REQUESTED_MODE=locationiq-enable-only \
  GITHUB_OUTPUT="$TMP/matching-tooling-output" bash "$TMP/validate-mode.sh"
grep -Fxq 'mode=locationiq-enable-only' "$TMP/matching-tooling-output" ||
  fail "matching tooling SHA was rejected when source SHA differs"
export EXPECTED_SOURCE_SHA=0123456789abcdef0123456789abcdef01234567
export EXPECTED_IMAGE_DIGEST=sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef
export EXPECTED_IMAGE_ID=sha256:abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789
export EXPECTED_VERSION=1.2.3 DEPLOYMENT_RUN_KEY=123-1
for field in EXPECTED_SOURCE_SHA EXPECTED_IMAGE_DIGEST EXPECTED_IMAGE_ID EXPECTED_VERSION DEPLOYMENT_RUN_KEY; do
  for invalid in '' 'bad;echo unsafe' "$(printf '9%.0s' {1..129})"; do
    : >"$TMP/invalid-input-output"
    if env "$field=$invalid" REQUESTED_MODE=locationiq-enable-only \
      GITHUB_OUTPUT="$TMP/invalid-input-output" bash "$TMP/validate-mode.sh" \
      >"$TMP/invalid-input.stdout" 2>"$TMP/invalid-input.stderr"; then
      fail "malformed enable tuple field accepted: $field"
    fi
  done
done
output=$TMP/mode-output
: >"$output"
if GITHUB_OUTPUT=$output REQUESTED_MODE=unexpected bash "$TMP/validate-mode.sh" \
  >"$TMP/invalid.stdout" 2>"$TMP/invalid.stderr"; then
  fail "unknown operation mode was accepted"
fi
[ ! -s "$output" ] || fail "invalid mode emitted a selected mode"
grep -Fq 'unsupported operation mode' "$TMP/invalid.stderr" ||
  fail "invalid mode rejection is not explicit"
require_text 'mode=${REQUESTED_MODE:-timepad-token}' "$validation_run"
require_text 'locationiq-enable-only' "$validation_run"
for input in EXPECTED_SOURCE_SHA EXPECTED_TOOLING_SHA EXPECTED_IMAGE_DIGEST EXPECTED_IMAGE_ID EXPECTED_VERSION DEPLOYMENT_RUN_KEY; do
  require_text "$input" "$validation_run"
done
reject_text '${{ inputs.mode }}' "$validation_run"

for mode in timepad-token locationiq-diagnostic locationiq-delivery-off; do
  case "$mode" in
    timepad-token) guarded_step=$timepad ;;
    locationiq-diagnostic) guarded_step=$diagnostic ;;
    locationiq-delivery-off) guarded_step=$delivery ;;
  esac
  require_text "if: steps.operation.outputs.mode == '$mode'" "$guarded_step"
done
require_text 'TIMEPAD_TOKEN: ${{ secrets.TIMEPAD_TOKEN }}' "$timepad"
require_text 'LOCATIONIQ_KEY: ${{ secrets.LOCATIONIQ_KEY }}' "$diagnostic"
require_text "if: steps.operation.outputs.mode == 'locationiq-delivery-off'" "$delivery"
require_text 'LOCATIONIQ_KEY: ${{ secrets.LOCATIONIQ_KEY }}' "$delivery"
reject_text 'LOCATIONIQ_KEY' "$timepad"
reject_text 'TIMEPAD_TOKEN' "$diagnostic"
reject_text 'TIMEPAD_TOKEN' "$delivery"
[ "$(grep -Fc '${{ secrets.TIMEPAD_TOKEN }}' <<<"$workflow")" -eq 1 ] ||
  fail "Timepad secret must be referenced only in its guarded mode"
[ "$(grep -Fc '${{ secrets.LOCATIONIQ_KEY }}' <<<"$workflow")" -eq 2 ] ||
  fail "LocationIQ secret must appear only in the two selected modes"
require_text 'secrets.LOCATIONIQ_KEY' "$diagnostic"
require_text 'secrets.LOCATIONIQ_KEY' "$delivery"
reject_text 'TIMEPAD_TOKEN' "$stage"
reject_text 'LOCATIONIQ_KEY' "$stage"
reject_text 'LOCATIONIQ_KEY' "$enable"
reject_text 'TIMEPAD_TOKEN' "$enable"
require_text '340s python3' "$enable"
require_text '350s ssh' "$enable"
require_text 'object_pairs_hook=pairs' "$enable"
require_text '"committed", "rejected", "manual_intervention_required"' "$enable"
require_text 'locationiq-enable-only:enable-test-vps-locationiq.py' "$(step_run "$cleanup")"

stage_run=$(step_run "$stage")
require_text 'timepad-token)' "$stage_run"
require_text 'locationiq-diagnostic)' "$stage_run"
require_text 'locationiq-delivery-off)' "$stage_run"
require_text 'locationiq-enable-only)' "$stage_run"
require_text 'scripts/configure-test-vps-timepad-token.py' "$stage_run"
require_text 'scripts/diagnose-test-vps-locationiq.py' "$stage_run"
require_text 'scripts/configure-test-vps-locationiq.py' "$stage_run"
require_text 'scripts/enable-test-vps-locationiq.py' "$stage_run"
require_text 'stage_file scripts/production-compose.sh production-compose.sh' "$stage_run"
require_text 'stage_file scripts/test_vps_file_trust.py test_vps_file_trust.py' "$stage_run"
require_text 'checksum=$(sha256sum "$source" | awk' "$stage_run"
require_text 'sha256sum --status -c -' "$stage_run"
require_text 'timeout 20s scp' "$stage_run"
require_text 'timeout 20s ssh' "$stage_run"
require_text 'test-vps-deploy-${{ github.repository }}' "$workflow"

timepad_run=$(step_run "$timepad")
require_text 'printf '\''%s'\'' "$TIMEPAD_TOKEN" | timeout 60s ssh' "$timepad_run"
require_text 'PYTHONDONTWRITEBYTECODE=1 timeout 50s python3' "$timepad_run"
require_text 'configure-test-vps-timepad-token.py' "$timepad_run"
reject_text 'LOCATIONIQ' "$timepad_run"

diagnostic_run=$(step_run "$diagnostic")
require_text '[ -n "$LOCATIONIQ_KEY" ]' "$diagnostic_run"
require_text 'printf '\''%s'\'' "$LOCATIONIQ_KEY" |' "$diagnostic_run"
require_text 'timeout --signal=TERM --kill-after=2s 48s ssh' "$diagnostic_run"
require_text 'ulimit -c 0' "$diagnostic_run"
require_text 'PYTHONDONTWRITEBYTECODE=1 timeout --signal=TERM --kill-after=2s 45s python3' \
  "$diagnostic_run"
require_text 'diagnose-test-vps-locationiq.py' "$diagnostic_run"
reject_text 'TIMEPAD_TOKEN' "$diagnostic_run"
reject_text 'GITHUB_ENV' "$diagnostic_run"
reject_text 'GITHUB_OUTPUT' "$diagnostic_run"
reject_text 'GITHUB_STEP_SUMMARY' "$diagnostic_run"
reject_text 'upload-artifact' "$workflow"
require_text 'set +x' "$(step_run "$ssh_trust")"
require_text 'set +x' "$(step_run "$timepad")"
require_text 'set +x' "$(step_run "$diagnostic")"
reject_text 'docker compose' "$diagnostic_run"
reject_text 'timepad.ru' "$diagnostic_run"

delivery_run=$(step_run "$delivery")
require_text '[ -n "$LOCATIONIQ_KEY" ]' "$delivery_run"
require_text 'printf '\''%s'\'' "$LOCATIONIQ_KEY" |' "$delivery_run"
require_text 'timeout --signal=TERM --kill-after=2s 48s ssh' "$delivery_run"
require_text 'ulimit -c 0' "$delivery_run"
require_text 'PYTHONDONTWRITEBYTECODE=1 timeout --signal=TERM --kill-after=2s 45s python3' \
  "$delivery_run"
require_text 'configure-test-vps-locationiq.py' "$delivery_run"
reject_text 'TIMEPAD_TOKEN' "$delivery_run"
reject_text 'docker compose' "$delivery_run"
reject_text 'timepad.ru' "$delivery_run"
reject_text 'GITHUB_ENV' "$delivery_run"
reject_text 'GITHUB_OUTPUT' "$delivery_run"
reject_text 'GITHUB_STEP_SUMMARY' "$delivery_run"
require_text 'set +x' "$delivery_run"

cleanup_run=$(step_run "$cleanup")
printf '%s\n' "$cleanup_run" >"$TMP/cleanup.sh"
require_text 'always()' "$cleanup"
require_text 'HELPER: ${{ steps.stage.outputs.helper }}' "$cleanup"
require_text 'STAGE: ${{ steps.stage.outputs.stage }}' "$cleanup"
require_text 'timepad-token:configure-test-vps-timepad-token.py|locationiq-diagnostic:diagnose-test-vps-locationiq.py|locationiq-delivery-off:configure-test-vps-locationiq.py' \
  "$cleanup_run"
require_text 'locationiq-enable-only:enable-test-vps-locationiq.py' "$cleanup_run"
require_text 'locationiq-recover-v3-stopped-off:enable-test-vps-locationiq.py' "$cleanup_run"
require_text 'production-compose.sh' "$cleanup_run"
require_text "\$STAGE/\$HELPER" "$cleanup_run"
require_text "\$STAGE/test_vps_file_trust.py" "$cleanup_run"
require_text 'rmdir --' "$cleanup_run"
require_text 'bounded_cleanup_ssh()' "$cleanup_run"
require_text 'timeout --signal=TERM --kill-after=2s 20s bash -c' "$cleanup_run"
require_text 'setsid ssh -F "$1" test-vps "$2"' "$cleanup_run"
require_text 'kill -TERM -- "-$child"' "$cleanup_run"
require_text 'kill -KILL -- "-$child"' "$cleanup_run"
reject_text 'rm -rf' "$cleanup_run"

# Exercise the exact cleanup snippet with real GNU timeout and a local fake SSH
# process that ignores TERM and leaves a TERM-ignoring descendant behind.
sed 's/20s bash -c/1s bash -c/g' "$TMP/cleanup.sh" >"$TMP/cleanup-fast.sh"
mkdir "$TMP/fake-bin"
python3 - "$TMP/fake-bin/ssh" <<'PY_FAKE_SSH'
from pathlib import Path
import sys

Path(sys.argv[1]).write_text("""#!/bin/bash
command=${!#}
printf '%s\\n' "$command" >"$SSH_LOG"
if [ "${MOCK_HANG:-0}" = 1 ]; then
  trap '' TERM
  sleep 30 &
  child=$!
  printf '%s\\n' "$child" >"$CHILD_PID"
  wait "$child"
fi
echo cleanup >>"$MOCK_LOG"
[ "$MOCK_FAIL" != cleanup ] || exit 43
command=${command//"$FIXTURE_STAGE"/"$MOCK_REMOTE"}
bash -c "$command"
""")
PY_FAKE_SSH
chmod 700 "$TMP/fake-bin/ssh"
export PATH="$TMP/fake-bin:$PATH" MOCK_HANG=0
python3 - "$TMP" <<'PY_CLEANUP_TIMEOUT'
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path(sys.argv[1])
child_pid_file = root / "child.pid"
ssh_log = root / "ssh.log"
env = dict(os.environ, PATH=str(root / "fake-bin") + os.pathsep + os.environ["PATH"],
           SSH_CONFIG=str(root / "mock-ssh-config"), STAGE=
           "/opt/meet-backend/.timepad-token-config.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
           HELPER="enable-test-vps-locationiq.py",
           MODE="locationiq-recover-v3-stopped-off",
           CHILD_PID=str(child_pid_file), SSH_LOG=str(ssh_log))
env.update(MOCK_HANG="1", MOCK_LOG=str(root / "mock.log"),
           MOCK_REMOTE=str(root / "remote"), MOCK_FAIL="none",
           FIXTURE_STAGE="/opt/meet-backend/.timepad-token-config.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
Path(env["MOCK_REMOTE"]).mkdir()
for name in ("BASH_FUNC_ssh%%", "BASH_FUNC_timeout%%"):
    env.pop(name, None)
started = time.monotonic()
result = subprocess.run(["bash", str(root / "cleanup-fast.sh")],
                        env=env, capture_output=True, timeout=8)
elapsed = time.monotonic() - started
assert child_pid_file.is_file(), (
    result.returncode, elapsed, result.stdout, result.stderr)
assert result.returncode != 0, (result.returncode, result.stdout, result.stderr)
assert elapsed < 5, elapsed
command = ssh_log.read_text()
stage = "/opt/meet-backend/.timepad-token-config.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
assert f"rm -f -- '{stage}/enable-test-vps-locationiq.py'" in command
assert f"'{stage}/test_vps_file_trust.py' && rmdir -- '{stage}'" in command
assert "rm -rf" not in command
pid = int(child_pid_file.read_text())
proc_stat = Path(f"/proc/{pid}/stat")
if proc_stat.exists():
    assert proc_stat.read_text().split()[2] == "Z", "timeout left descendant running"
print("workflow cleanup process-group timeout passed")
PY_CLEANUP_TIMEOUT

# Execute the workflow's result parser against valid and malformed result records.
awk '
  /python3 - "\$result_file" "\$RECOVERY_RUN_ID"/ { in_parser=1; next }
  in_parser && /^          PY_RESULT$/ { exit }
  in_parser { sub(/^          /, ""); print }
' "$WORKFLOW" >"$TMP/recovery-result-parser.py"
python3 - "$TMP/recovery-result-parser.py" <<'PY_PARSER_TEST'
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile

parser = Path(sys.argv[1])
value = {
    "incident": "46757262962-1", "run_id": "123456", "run_attempt": 1,
    "old_backend_id": "a" * 64, "new_backend_id": "b" * 64,
    "outcome": "committed", "consumed": "consumed", "published": "published",
    "stop": "not_attempted", "geocoder_off": True, "healthy": True,
    "postgres_preserved": True, "failure_stage": "preservation",
}
grant = base64.b64encode(json.dumps({"backend_id": "a" * 64}).encode()).decode()
def parsed(candidate):
    with tempfile.NamedTemporaryFile() as result:
        result.write(json.dumps(candidate, separators=(",", ":")).encode() + b"\n")
        result.flush()
        return subprocess.check_output(
            [sys.executable, str(parser), result.name, "123456", grant], text=True).strip()

assert parsed(value) == "committed\tconsumed\tpublished\tnot_attempted\tpreservation"
mutations = (
    {"run_attempt": True},
    {"outcome": "committed", "new_backend_id": None},
    {"outcome": "committed", "stop": "unknown"},
    {"outcome": "committed", "failure_stage": "up"},
    {"outcome": "committed", "published": "unknown"},
    {"outcome": "rejected", "run_attempt": 1.0},
    {"healthy": 1},
    {"new_backend_id": "not-an-id"},
)
for mutation in mutations:
    candidate = dict(value)
    candidate.update(mutation)
    assert parsed(candidate).startswith("unknown\t"), mutation
print("workflow recovery result parser execution passed")
PY_PARSER_TEST
recovery_run=$(step_run "$recovery")
require_text 'object_pairs_hook=pairs' "$recovery_run"
require_text '"old_backend_id", "new_backend_id"' "$recovery_run"
require_text '"committed", "rejected", "manual_intervention_required"' "$recovery_run"
require_text 'helper_outcome=unknown' "$recovery_run"
require_text 'up_completion_unknown' "$recovery_run"
require_text 'if [ "$ssh_status" -ne 0 ]' "$recovery_run"
require_text 'Report stopped-v3 recovery final classification' "$workflow"
recovery_report=$(step_block 'Report stopped-v3 recovery final classification')
require_text 'STAGED_CLEANUP: ${{ steps.staged_cleanup.outcome }}' "$recovery_report"
require_text 'RUNNER_CLEANUP: ${{ steps.runner_cleanup.outcome }}' "$recovery_report"
require_text 'workflow_outcome=committed' "$recovery_report"
require_text 'if: always()' "$runner_cleanup"

printf '%s\n' "$stage_run" >"$TMP/stage.sh"
printf '%s\n' "$timepad_run" >"$TMP/timepad.sh"
printf '%s\n' "$diagnostic_run" >"$TMP/diagnostic.sh"
printf '%s\n' "$delivery_run" >"$TMP/delivery.sh"
printf '%s\n' "$(step_run "$enable")" >"$TMP/enable.sh"
printf '%s\n' "$(step_run "$(step_block 'Report enable-only final classification')")" >"$TMP/classify.sh"
printf '%s\n' "$cleanup_run" >"$TMP/cleanup.sh"

# Execute the actual run blocks with local SSH/SCP doubles. No remote command,
# helper, provider or credential is used; only this fixture's mktemp tree changes.
ssh() {
  local command=${!#}
  if [[ "$*" == *'test-vps python3 -' ]]; then
    command cat >/dev/null
    mkdir "$MOCK_REMOTE"
    printf '%s\n' "$FIXTURE_STAGE"
    echo stage >>"$MOCK_LOG"
  elif [[ "$command" == *'sha256sum --status -c -'* ]]; then
    [ "$MOCK_FAIL" != checksum ] || return 42
    echo checksum >>"$MOCK_LOG"
    command=${command//"$FIXTURE_STAGE"/"$MOCK_REMOTE"}
    bash -c "$command"
  elif [[ "$command" == 'rm -f -- '* ]]; then
    echo cleanup >>"$MOCK_LOG"
    [ "$MOCK_FAIL" != cleanup ] || return 43
    command=${command//"$FIXTURE_STAGE"/"$MOCK_REMOTE"}
    bash -c "$command"
  elif [[ "$command" == *'python3 '* ]]; then
    if [[ "$command" == *'enable-test-vps-locationiq.py'* ]]; then
      echo helper >>"$MOCK_LOG"
      case "$MOCK_FAIL" in
        helper) return 47 ;;
        timeout) return 124 ;;
        invalid-status) printf 'not-json-%s\n' "$FIXTURE_KEY"; return 0 ;;
        rejected) printf '%s\n' '{"outcome":"rejected","published":false,"stop":"not_attempted"}'; return 1 ;;
        *) printf '%s\n' '{"outcome":"committed","published":true,"stop":"not_attempted"}'; return 0 ;;
      esac
    fi
    local key
    key=$(command cat)
    [ "$key" = "$FIXTURE_KEY" ] || return 44
    [[ "$command" != *"$FIXTURE_KEY"* ]] || return 45
    if grep -RqF "$FIXTURE_KEY" "$MOCK_REMOTE"; then return 46; fi
    echo helper >>"$MOCK_LOG"
    case "$MOCK_FAIL" in helper) return 47 ;; timeout) return 124 ;; esac
    printf '%s\n' '{"mock":"helper_completed"}'
  else
    echo "unexpected mocked SSH command" >&2
    return 48
  fi
}
scp() {
  local source_index=$(($# - 1)) source target=${!#}
  source=${!source_index}
  [ "$MOCK_FAIL" != transfer ] || return 49
  if [ "$MOCK_FAIL" = module-transfer ] && [[ "$source" == *test_vps_file_trust.py ]]; then
    return 49
  fi
  cp "$source" "$MOCK_REMOTE/${target##*/}"
  echo transfer >>"$MOCK_LOG"
}
timeout() {
  while [[ "$1" == --* ]]; do shift; done
  shift
  "$@"
}
export -f ssh scp timeout
export FIXTURE_STAGE=/opt/meet-backend/.timepad-token-config.aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
export FIXTURE_KEY=MOCK-KEY-NOT-A-REAL-SECRET-123
export SSH_CONFIG="$TMP/mock-ssh-config"
python3 - "$TMP/fake-bin/ssh" <<'PY_FAKE_SSH'
from pathlib import Path
import sys

Path(sys.argv[1]).write_text("""#!/bin/bash
if [ "${MOCK_HANG:-0}" = 1 ]; then
  trap '' TERM
  sleep 30 &
  child=$!
  printf '%s\\n' "$child" >"$CHILD_PID"
  printf '%s\\n' "$child" >"$SSH_LOG"
  wait "$child"
fi
command=${!#}
echo cleanup >>"$MOCK_LOG"
[ "$MOCK_FAIL" != cleanup ] || exit 43
command=${command//"$FIXTURE_STAGE"/"$MOCK_REMOTE"}
bash -c "$command"
""")
PY_FAKE_SSH
chmod 700 "$TMP/fake-bin/ssh"
export PATH="$TMP/fake-bin:$PATH" MOCK_HANG=0
touch "$SSH_CONFIG"

for mode in timepad-token locationiq-diagnostic locationiq-delivery-off locationiq-enable-only; do
  failures='none transfer module-transfer checksum helper timeout cleanup'
  if [ "$mode" = locationiq-enable-only ]; then
    failures="$failures invalid-status rejected runner-cleanup"
  fi
  for failure in $failures; do
    case_dir="$TMP/$mode-$failure"
    mkdir "$case_dir"
    export MOCK_REMOTE="$case_dir/stage" MOCK_LOG="$case_dir/log" MOCK_FAIL=$failure
    export GITHUB_OUTPUT="$case_dir/output" MODE=$mode
    : >"$GITHUB_OUTPUT"
    : >"$MOCK_LOG"
    stage_status=0
    (cd "$ROOT_DIR"; bash "$TMP/stage.sh") >"$case_dir/stage.stdout" 2>"$case_dir/stage.stderr" ||
      stage_status=$?
    export HELPER STAGE
    HELPER=$(sed -n 's/^helper=//p' "$GITHUB_OUTPUT")
    STAGE=$(sed -n 's/^stage=//p' "$GITHUB_OUTPUT")
    [ "$STAGE" = "$FIXTURE_STAGE" ] || fail "stage must be known before transfers"
    case "$mode" in
      timepad-token) [ "$HELPER" = configure-test-vps-timepad-token.py ] ;;
      locationiq-diagnostic) [ "$HELPER" = diagnose-test-vps-locationiq.py ] ;;
      locationiq-delivery-off) [ "$HELPER" = configure-test-vps-locationiq.py ] ;;
      locationiq-enable-only) [ "$HELPER" = enable-test-vps-locationiq.py ] ;;
    esac || fail "selected mode staged the wrong helper"
    if [ "$stage_status" -eq 0 ]; then
      expected_checksums=2
      if [ "$mode" = locationiq-enable-only ]; then expected_checksums=4; fi
      [ "$(grep -c '^checksum$' "$MOCK_LOG")" -eq "$expected_checksums" ] ||
        fail "helper and module must both be checksum verified"
      expected_files=$(printf '%s\n' "$HELPER" test_vps_file_trust.py | sort)
      if [ "$mode" = locationiq-enable-only ]; then
        expected_files=$(printf '%s\n' "$HELPER" test_vps_file_trust.py \
          configure-test-vps-locationiq.py production-compose.sh | sort)
      fi
      staged_files=$(find "$MOCK_REMOTE" -maxdepth 1 -type f -printf '%f\n' | sort)
      [ "$staged_files" = "$expected_files" ] ||
        fail "only the selected helper and shared trust module may be staged"
      if [ "$mode" = timepad-token ]; then
        operation="$TMP/timepad.sh"
      elif [ "$mode" = locationiq-delivery-off ]; then
        operation="$TMP/delivery.sh"
      elif [ "$mode" = locationiq-enable-only ]; then
        operation="$TMP/enable.sh"
      else
        operation="$TMP/diagnostic.sh"
      fi
      operation_status=0
      if [ "$mode" = locationiq-enable-only ]; then
        export RUNNER_TEMP="$case_dir" SOURCE_SHA=$EXPECTED_SOURCE_SHA IMAGE_DIGEST=$EXPECTED_IMAGE_DIGEST
        export IMAGE_ID=$EXPECTED_IMAGE_ID VERSION=$EXPECTED_VERSION
        bash "$operation" >"$case_dir/helper.stdout" 2>"$case_dir/helper.stderr" || operation_status=$?
      elif [ "$mode" = timepad-token ]; then
        TIMEPAD_TOKEN=$FIXTURE_KEY bash "$operation" \
          >"$case_dir/helper.stdout" 2>"$case_dir/helper.stderr" || operation_status=$?
      else
        LOCATIONIQ_KEY=$FIXTURE_KEY bash "$operation" \
          >"$case_dir/helper.stdout" 2>"$case_dir/helper.stderr" || operation_status=$?
      fi
      case "$failure" in
        helper|timeout|invalid-status|rejected) [ "$operation_status" -ne 0 ] || fail "helper failure was hidden" ;;
        *) [ "$operation_status" -eq 0 ] || fail "mock operation unexpectedly failed" ;;
      esac
    else
      case "$failure" in transfer|module-transfer|checksum) ;; *)
        fail "unexpected staging failure" ;;
      esac
      reject_text helper "$(<"$MOCK_LOG")"
    fi
    cleanup_status=0
    bash "$TMP/cleanup.sh" >"$case_dir/cleanup.stdout" 2>"$case_dir/cleanup.stderr" ||
      cleanup_status=$?
    if [ "$failure" = cleanup ]; then
      [ "$cleanup_status" -ne 0 ] && [ -d "$MOCK_REMOTE" ] ||
        fail "cleanup failure must remain visible"
    else
      [ "$cleanup_status" -eq 0 ] && [ ! -e "$MOCK_REMOTE" ] ||
        fail "exact staged helper and module were not cleaned"
    fi
    if [ "$mode" = locationiq-enable-only ]; then
      export HELPER_OUTCOME PUBLISHED STOP_STATUS ENABLE_STEP STAGED_CLEANUP RUNNER_CLEANUP
      HELPER_OUTCOME=$(sed -n 's/^helper_outcome=//p' "$GITHUB_OUTPUT")
      PUBLISHED=$(sed -n 's/^published=//p' "$GITHUB_OUTPUT")
      STOP_STATUS=$(sed -n 's/^stop_status=//p' "$GITHUB_OUTPUT")
      ENABLE_STEP=failure
      if [ "$stage_status" -eq 0 ] && [ "$operation_status" -eq 0 ]; then ENABLE_STEP=success; fi
      STAGED_CLEANUP=success
      if [ "$cleanup_status" -ne 0 ]; then STAGED_CLEANUP=failure; fi
      RUNNER_CLEANUP=success
      if [ "$failure" = runner-cleanup ]; then RUNNER_CLEANUP=failure; fi
      export GITHUB_STEP_SUMMARY="$case_dir/summary"
      classification=0
      bash "$TMP/classify.sh" >"$case_dir/classify.stdout" 2>"$case_dir/classify.stderr" || classification=$?
      if [ "$failure" = none ]; then
        [ "$classification" -eq 0 ] || fail "successful enable misclassified"
      else
        [ "$classification" -ne 0 ] || fail "enable failure hidden"
      fi
      if [ "$failure" = cleanup ] || [ "$failure" = runner-cleanup ]; then
        grep -Fq 'Helper outcome: `committed`' "$GITHUB_STEP_SUMMARY" || fail "late cleanup erased commit"
        grep -Fq 'Stop status: `not_attempted`' "$GITHUB_STEP_SUMMARY" || fail "late cleanup invented stop"
      elif [ "$failure" = helper ] || [ "$failure" = timeout ] || [ "$failure" = invalid-status ]; then
        grep -Fxq 'published=unknown' "$GITHUB_OUTPUT" || fail "unknown publication claimed false"
      fi
      [ -z "$(find "$case_dir" -name 'locationiq-enable-result.*' -o -name 'locationiq-enable-error.*')" ] ||
        fail "private status capture not removed"
    fi
    if grep -RqF "$FIXTURE_KEY" "$case_dir"; then
      fail "mock credential persisted in staging or output"
    fi
  done
done

echo "LocationIQ diagnostic workflow fixture passed"
