#!/usr/bin/env python3
"""Hermetic Linux/root activation fixtures. Docker/Compose/SSH are mocks only."""

import sys

sys.dont_write_bytecode = True

import copy
import fcntl
from datetime import timedelta
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
SPEC = importlib.util.spec_from_file_location(
    "locationiq_enable", Path(__file__).with_name("enable-test-vps-locationiq.py"))
tool = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = tool
SPEC.loader.exec_module(tool)
APPROVED = tool.Approved("a" * 40, "sha256:" + "b" * 64, "sha256:" + "c" * 64, "1.6.0", "123-1")
KEY = "MOCK-KEY-NEVER-A-REAL-SECRET"
OLD, NEW, POSTGRES = "d" * 64, "e" * 64, "f" * 64
RAW_OFF_HASH, RAW_ON_HASH = "0" * 64, "1" * 64
OFF_HASH, ON_HASH = "2" * 64, "3" * 64
WRAPPER = ["up", "-d", "--no-deps", "--no-build", "--pull", "never",
           "--force-recreate", "--wait", "--wait-timeout", "180", "backend"]


def write(path, data):
    path.write_bytes(data)
    path.chmod(0o600)


def image():
    return {"Id": APPROVED.image_id, "Config": {"User": "10001:10001",
            "Env": ["PATH=/fixed", "JAVA_TOOL_OPTIONS=" + tool.off.DEFAULT_JAVA_OPTIONS],
            "Labels": {"org.opencontainers.image.revision": APPROVED.source,
                       "org.opencontainers.image.version": APPROVED.version,
                       "org.opencontainers.image.source": tool.SOURCE}}}


class FakeCommands:
    def __init__(self, fixture):
        self.fixture = fixture
        self.log = []
        self.stopping = False
        self.recreated = False
        self.stopped = False
        self.failure = None
        self.stop_failure = False
        self.stop_still_running = False
        self.group_unresolved = False
        self.clock_value = 0
        self.image = image()
        self.runtime_override = {}
        self.render_drift = False
        self.post_render_hash_drift = False
        self.resolved_true_hash_calls = 0
        self.label_hash_override = None
        self.post_verify_failure = False

    def remaining(self, cap):
        return cap

    def begin_stop(self):
        if not self.stopping:
            self.log.append(("begin_stop",))
            self.stopping = True

    def reap(self):
        self.log.append(("reap",))
        if self.group_unresolved:
            raise tool.Rejected("group_unresolved")

    def model(self, env_path):
        values = tool.env_file(Path(env_path).read_bytes())
        if self.render_drift and Path(env_path) != self.fixture.env:
            values["TIMEPAD_ENABLED"] = "false"
        return {"name": "meet-production", "services": {
            "backend": {"image": APPROVED.image, "environment": values},
            "postgres": {"image": "unchanged"}}}

    def backend(self):
        flag = "true" if self.recreated else "false"
        values = tool.env_file(self.fixture.base)
        values["GEOCODER_ENABLED"] = flag
        actual = dict(item.split("=", 1) for item in self.image["Config"]["Env"])
        actual.update(values)
        labels = dict(self.image["Config"]["Labels"])
        labels.update({"com.docker.compose.project": "meet-production",
                       "com.docker.compose.service": "backend",
                       "com.docker.compose.config-hash": self.label_hash_override or
                       (ON_HASH if self.recreated else OFF_HASH)})
        if self.recreated:
            labels["com.docker.compose.replace"] = OLD
        record = {"Id": NEW if self.recreated else OLD, "Image": APPROVED.image_id,
                  "Config": {"Image": APPROVED.image, "User": "10001:10001",
                             "Env": [name + "=" + value for name, value in actual.items()],
                             "Labels": labels, "Entrypoint": ["java", "-jar", "app.jar"], "Cmd": None,
                             "Hostname": "new" if self.recreated else "old"},
                  "State": {"Running": True, "Health": {"Status": "healthy"}},
                  "HostConfig": {"ReadonlyRootfs": True, "RestartPolicy": {"Name": "unless-stopped"},
                                 "LogConfig": {"Type": "local"}, "Memory": 1024,
                                 "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges:true"],
                                 "Tmpfs": {"/tmp": ""}},
                  "Mounts": [{"Type": "volume", "Destination": "/data/uploads", "Name": "meet-production_uploads_data"}],
                  "NetworkSettings": {"Ports": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}}}
        record.update(copy.deepcopy(self.runtime_override))
        if self.recreated and self.post_verify_failure:
            record["State"]["Health"]["Status"] = "unhealthy"
        return record

    def postgres(self):
        return {"Id": POSTGRES, "Image": "sha256:postgres", "Config": {
            "Labels": {"com.docker.compose.project": "meet-production",
                       "com.docker.compose.service": "postgres"}}, "HostConfig": {},
            "State": {"Running": True, "Health": {"Status": "healthy"}},
            "Mounts": [{"Destination": "/var/lib/postgresql/data",
                        "Name": "meet-production_postgres_data"}],
            "NetworkSettings": {"Ports": {"5432/tcp": None}}}

    def run(self, arguments, cap=10, stdin=None, extra_env=None):
        self.log.append((list(arguments), cap, stdin, extra_env))
        if arguments[:3] == ["docker", "image", "inspect"]:
            return json.dumps([self.image]).encode()
        if arguments[:2] == ["docker", "ps"]:
            if "label=com.docker.compose.service=postgres" in arguments:
                return (POSTGRES + "\n").encode()
            return b"" if self.stopped else ((NEW if self.recreated else OLD) + "\n").encode()
        if arguments[:2] == ["docker", "inspect"]:
            record = self.postgres() if arguments[2] == POSTGRES else self.backend()
            return json.dumps([record]).encode()
        if arguments[:2] == ["docker", "compose"]:
            if arguments[-2:] == ["--hash", "backend"] and stdin is not None:
                model = json.loads(stdin)
                assert arguments[-4:] == ["-", "config", "--hash", "backend"]
                assert model["name"] == "meet-production"
                values = model["services"]["backend"]["environment"]
                assert values["NONSECRET_ENV_FILE_VALUE"] == "resolved-fixture-value"
                flag = values["GEOCODER_ENABLED"]
                if flag == "true":
                    self.resolved_true_hash_calls += 1
                    if self.post_render_hash_drift and self.resolved_true_hash_calls > 1:
                        return ("backend " + "9" * 64 + "\n").encode()
                return ("backend " + (ON_HASH if flag == "true" else OFF_HASH) + "\n").encode()
            env_path = arguments[arguments.index("--env-file") + 1]
            if stdin is not None:
                override = json.loads(stdin)
                assert override == {"services": {"backend": {"env_file": [env_path]}}}
                assert "config" in arguments
            model = self.model(env_path)
            if arguments[-2:] == ["--format", "json"]:
                return json.dumps(model).encode()
            if arguments[-2:] == ["--hash", "backend"]:
                flag = model["services"]["backend"]["environment"]["GEOCODER_ENABLED"]
                return ("backend " + (RAW_ON_HASH if flag == "true" else RAW_OFF_HASH) + "\n").encode()
        if arguments[:1] == ["bash"]:
            assert Path(arguments[1]) == self.fixture.stage / "production-compose.sh"
            assert extra_env == {"PRODUCTION_ROOT": str(self.fixture.root),
                                 "PRODUCTION_STATE_DIR": str(self.fixture.runtime)}
            if arguments[2:] == WRAPPER:
                assert b"GEOCODER_ENABLED=true\n" in self.fixture.env.read_bytes()
                self.recreated = True
                if self.failure:
                    raise tool.Rejected(self.failure)
                return b""
            if arguments[2:] == ["stop", "-t", "10", "backend"]:
                assert any(item == ("reap",) for item in self.log)
                if self.stop_failure:
                    raise tool.Rejected("stop_failed")
                self.stopped = not self.stop_still_running
                return b""
        raise AssertionError("unexpected command shape")


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.signals = {number: signal.getsignal(number) for number in tool.SIGNALS}
        self.tmp = tempfile.TemporaryDirectory(dir="/root")
        self.home = Path(self.tmp.name)
        self.root, self.state, self.runtime, self.stage = [self.home / name
                                                        for name in ("root", "state", "runtime", "stage")]
        for path in (self.root, self.state, self.runtime, self.stage):
            path.mkdir(mode=0o700)
        self.base = (f"BACKEND_IMAGE={APPROVED.image}\nBACKEND_REVISION={APPROVED.source}\n"
                     f"BACKEND_VERSION={APPROVED.version}\nLOCATIONIQ_KEY={KEY}\n"
                     "GEOCODER_ENABLED=false\nTIMEPAD_ENABLED=true\nINGESTION_ENABLED=true\n"
                     "NONSECRET_ENV_FILE_VALUE=resolved-fixture-value\n").encode()
        self.env = self.root / ".env.production"
        write(self.env, self.base)
        write(self.state / ".deploy.lock", b"")
        self.deployment = self.state / (APPROVED.run_key + "-final-deploy")
        self.deployment.mkdir(mode=0o700)
        write(self.deployment / "terminal.json", json.dumps({
            "schemaVersion": 1, "runKey": APPROVED.run_key, "outcome": "committed"}).encode())
        write(self.deployment / "config.env.target", self.base)
        for active, saved in (("active-compose.yml", "config.base-compose.yml"),
                              ("active-runtime.override.yml", "target-runtime.override.yml")):
            write(self.runtime / active, b"fixture reviewed compose\n")
            write(self.deployment / saved, b"fixture reviewed compose\n")
        for name in ("production-compose.sh", "enable-test-vps-locationiq.py",
                     "configure-test-vps-locationiq.py", "test_vps_file_trust.py"):
            write(self.stage / name, Path(__file__).with_name(name).read_bytes())
        self.commands = FakeCommands(self)
        self.activation = tool.Activation(APPROVED, root=self.root, state=self.state,
                                          runtime=self.runtime, stage=self.stage, commands=self.commands)
        self.subprocess = patch.object(tool.subprocess, "Popen",
                                       side_effect=AssertionError("real command forbidden"))
        self.subprocess.start()

    def tearDown(self):
        self.subprocess.stop()
        for number, handler in self.signals.items():
            signal.signal(number, handler)
        signal.setitimer(signal.ITIMER_REAL, 0)
        self.tmp.cleanup()

    def calls(self, action):
        return [item for item in self.commands.log if isinstance(item[0], list) and action in item[0]]

    def rejected(self):
        result = self.activation.execute()
        self.assertEqual(result, {"outcome": "rejected", "published": False, "stop": "not_attempted"})
        self.assertEqual(self.env.read_bytes(), self.base)
        self.assertFalse(self.commands.recreated)
        self.assertFalse(self.calls("stop"))
        self.assertFalse(list(self.root.glob(".locationiq-enable-*")))

    def test_success_exact_tuple_render_hash_change_one_recreate(self):
        result = self.activation.execute()
        self.assertEqual(result, {"outcome": "committed", "published": True, "stop": "not_attempted"})
        self.assertEqual(self.env.read_bytes(),
                         self.base.replace(b"GEOCODER_ENABLED=false", b"GEOCODER_ENABLED=true"))
        self.assertEqual(len(self.calls("up")), 1)
        self.assertFalse(self.calls("stop"))
        self.assertFalse(list(self.root.glob(".locationiq-enable-*")))
        self.assertTrue(self.activation.committed)

    def test_hash_uses_resolved_env_file_model_not_raw_hash(self):
        model, config_hash = self.activation.render(self.env)
        self.assertEqual(config_hash, OFF_HASH)
        self.assertNotEqual(config_hash, RAW_OFF_HASH)
        self.assertEqual(model["services"]["backend"]["environment"]["NONSECRET_ENV_FILE_VALUE"],
                         "resolved-fixture-value")
        rendered_hash_calls = [
            item for item in self.commands.log
            if isinstance(item[0], list) and item[0][-2:] == ["--hash", "backend"]
            and item[2] is not None
        ]
        self.assertEqual(len(rendered_hash_calls), 1)
        self.assertEqual(json.loads(rendered_hash_calls[0][2]), model)

    def test_raw_hash_label_mismatch_rejects_before_publication(self):
        self.commands.label_hash_override = RAW_OFF_HASH
        self.rejected()

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose CLI unavailable; daemon not required")
    def test_daemonless_env_file_hash_uses_resolved_model(self):
        self.subprocess.stop()
        try:
            try:
                subprocess.run(["docker", "compose", "version"], check=True,
                               capture_output=True, timeout=10)
            except (OSError, subprocess.SubprocessError):
                self.skipTest("Docker Compose CLI unavailable; daemon not required")
            with tempfile.TemporaryDirectory(dir="/root") as temporary:
                fixture = Path(temporary)
                (fixture / "compose.yml").write_text(
                    "name: meet-production\nservices:\n  backend:\n"
                    "    image: example.invalid/locationiq-fixture:1\n"
                    "    env_file: [fixture.env]\n",
                    encoding="utf-8")
                (fixture / "fixture.env").write_text(
                    "NONSECRET_ENV_FILE_VALUE=resolved-fixture-value\n", encoding="utf-8")
                base = ["docker", "compose", "-p", "meet-production", "--project-directory",
                        str(fixture), "-f", str(fixture / "compose.yml")]
                raw = subprocess.run(base + ["config", "--hash", "backend"], check=True,
                                     capture_output=True, timeout=10).stdout.decode().strip()
                rendered = subprocess.run(base + ["config", "--format", "json"], check=True,
                                           capture_output=True, timeout=10).stdout
                model = json.loads(rendered)
                self.assertEqual(
                    model["services"]["backend"]["environment"]["NONSECRET_ENV_FILE_VALUE"],
                    "resolved-fixture-value")
                activation = tool.Activation(APPROVED, root=fixture,
                                             commands=tool.Commands())
                config_hash = activation.hash_model(model)
                self.assertRegex(config_hash, r"^[0-9a-f]{64}$")
                self.assertRegex(raw.split()[-1], r"^[0-9a-f]{64}$")
        finally:
            self.subprocess.start()

    def test_bad_tuple_formats(self):
        values = list(APPROVED.__dict__.values())
        for index, invalid in enumerate(("A" * 40, "tag", "../image", "01.2.3", "../1-1")):
            altered = values[:]
            altered[index] = invalid
            with self.assertRaises(tool.Rejected):
                tool.Approved(*altered)

    def test_wrong_image_or_source_reject_before_true(self):
        self.commands.image["Id"] = "sha256:" + "9" * 64
        self.rejected()

    def test_terminal_and_snapshot_admission(self):
        write(self.deployment / "terminal.json", b'{"schemaVersion":1,"outcome":"rolled-back","runKey":"123-1"}')
        self.rejected()
        write(self.deployment / "terminal.json", b'{"schemaVersion":1,"outcome":"committed","runKey":"123-1"}')
        write(self.deployment / "config.env.target", self.base.replace(APPROVED.source.encode(), b"8" * 40))
        self.rejected()

    def test_snapshot_release_only_and_unrelated_key_material_not_interpreted(self):
        write(self.deployment / "config.env.target",
              self.base + b"UNRELATED_OLD_FORMAT='retained value'\n")
        self.assertEqual(self.activation.execute()["outcome"], "committed")

    def test_off_key_alias_and_duplicate_rejections(self):
        for before in (self.base.replace(b"GEOCODER_ENABLED=false\n", b""),
                       self.base.replace(b"GEOCODER_ENABLED=false", b"GEOCODER_ENABLED=true"),
                       self.base.replace(KEY.encode(), b""),
                       self.base + b"_JAVA_OPTIONS=-Dapp.geocoder.enabled=true\n",
                       self.base + b"GEOCODER_ENABLED=false\n"):
            write(self.env, before)
            result = self.activation.execute()
            self.assertEqual(result["outcome"], "rejected")
            self.assertEqual(self.env.read_bytes(), before)
            self.assertFalse(self.commands.recreated)

    def test_live_key_or_off_mismatch_reject(self):
        config = self.commands.backend()["Config"]
        config["Env"] = [entry.replace(KEY, "different") for entry in config["Env"]]
        self.commands.runtime_override["Config"] = config
        self.rejected()

    def test_unsafe_file_active_config_and_transactions_reject(self):
        self.env.chmod(0o644)
        self.rejected()
        self.env.chmod(0o600)
        write(self.runtime / "active-compose.yml", b"changed")
        self.rejected()
        write(self.runtime / "active-compose.yml", b"fixture reviewed compose\n")
        (self.state / ".provider-transaction.current").symlink_to(self.home / "absent")
        self.rejected()

    def test_recreate_failure_reaped_before_single_stop_and_verified(self):
        self.commands.failure = "command_failed"
        result = self.activation.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertTrue(result["published"])
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertEqual(len(self.calls("up")), 1)
        self.assertEqual(len(self.calls("stop")), 1)
        order = [item[0] for item in self.commands.log]
        self.assertLess(order.index("reap"), order.index(self.calls("stop")[0][0]))
        self.assertIn(b"GEOCODER_ENABLED=true\n", self.env.read_bytes())

    def test_stop_completion_not_stopped_and_failed_stop(self):
        self.commands.failure = "command_deadline"
        self.commands.stop_still_running = True
        self.assertEqual(self.activation.execute()["stop"], "unknown")
        self.assertEqual(len(self.calls("stop")), 1)

    def test_failed_stop_is_not_claimed_stopped(self):
        self.commands.failure = "command_failed"
        self.commands.stop_failure = True
        self.assertEqual(self.activation.execute()["stop"], "unknown")
        self.assertEqual(len(self.calls("stop")), 1)

    def test_render_unrelated_drift_rejects_before_publication(self):
        self.commands.render_drift = True
        self.rejected()

    def test_postpublication_hash_drift_stops_before_recreate(self):
        self.commands.post_render_hash_drift = True
        result = self.activation.execute()
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertFalse(self.commands.recreated)
        self.assertIn(b"GEOCODER_ENABLED=true", self.env.read_bytes())

    def test_health_verification_failure_stops_no_retry(self):
        self.commands.post_verify_failure = True
        self.assertEqual(self.activation.execute()["stop"], "verified_stopped")
        self.assertEqual(len(self.calls("up")), 1)
        self.assertEqual(len(self.calls("stop")), 1)

    def test_unresolved_group_does_not_race_stop(self):
        self.commands.failure = "command_deadline"
        self.commands.group_unresolved = True
        result = self.activation.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertFalse(self.calls("stop"))

    def test_after_publish_fsync_failure_stops_no_restore(self):
        fsync = os.fsync
        def fail_parent(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("fixture")
            fsync(fd)
        with patch.object(tool.os, "fsync", side_effect=fail_parent):
            result = self.activation.execute()
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertIn(b"GEOCODER_ENABLED=true\n", self.env.read_bytes())
        self.assertFalse(self.calls("up"))

    def test_prepublication_temp_failure_unchanged(self):
        with patch.object(tool.os, "fsync", side_effect=OSError("fixture")):
            self.rejected()

    def test_signal_brackets_rename_and_repeated_signals_do_not_reenter(self):
        replace = os.replace
        def interrupted(_number, _frame):
            raise tool.Rejected("fixture_signal")
        for number in tool.SIGNALS:
            signal.signal(number, interrupted)
        def publish(*args, **kwargs):
            blocked = signal.pthread_sigmask(signal.SIG_BLOCK, set())
            self.assertTrue(tool.SIGNALS <= blocked)
            replace(*args, **kwargs)
            os.kill(os.getpid(), signal.SIGTERM)
        run = self.commands.run
        def repeated(arguments, **kwargs):
            if arguments[:1] == ["bash"] and "stop" in arguments:
                for number in tool.SIGNALS:
                    os.kill(os.getpid(), number)
            return run(arguments, **kwargs)
        with patch.object(tool.os, "replace", side_effect=publish), \
                patch.object(self.commands, "run", side_effect=repeated):
            result = self.activation.execute()
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertTrue(result["published"])
        self.assertEqual(self.commands.log.count(("begin_stop",)), 1)
        self.assertEqual(len(self.calls("stop")), 1)

    def test_helper_cleanup_failure_after_recreate_stops_under_lock(self):
        with patch.object(self.activation, "cleanup", side_effect=OSError("fixture cleanup")):
            result = self.activation.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertFalse(self.activation.committed)
        self.assertEqual(len(self.calls("stop")), 1)

    def test_environment_race_before_publication_is_not_overwritten(self):
        unchanged = self.activation.unchanged
        def race():
            self.env.write_bytes(self.base + b"OPERATOR=changed\n")
            unchanged()
        with patch.object(self.activation, "unchanged", side_effect=race):
            result = self.activation.execute()
        self.assertFalse(result["published"])
        self.assertEqual(self.env.read_bytes(), self.base + b"OPERATOR=changed\n")
        self.assertFalse(self.commands.recreated)

    def test_helper_cleanup_is_before_commit_and_under_lock(self):
        clean = self.activation.cleanup
        def check():
            self.assertFalse(self.activation.committed)
            import fcntl
            fd = os.open(self.state / ".deploy.lock", os.O_RDONLY)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
            clean()
        with patch.object(self.activation, "cleanup", side_effect=check):
            self.assertEqual(self.activation.execute()["outcome"], "committed")

    def test_no_root_bytecode(self):
        self.assertFalse(list(self.stage.rglob("*.pyc")))
        self.assertFalse(list(self.stage.rglob("__pycache__")))


class BudgetTests(unittest.TestCase):
    def test_absolute_budget_and_stop_not_reset(self):
        clock = Mock(return_value=100)
        commands = tool.Commands(clock)
        self.assertEqual((commands.end, commands.phase_end), (400, 370))
        clock.return_value = 365
        self.assertEqual(commands.remaining(10), 5)
        commands.begin_stop()
        self.assertEqual(commands.phase_end, 395)
        clock.return_value = 390
        commands.begin_stop()
        self.assertEqual(commands.phase_end, 395)
        self.assertEqual(commands.remaining(20), 5)
        clock.return_value = 396
        with self.assertRaises(tool.Rejected):
            commands.remaining(1)

    def test_subprocess_controlled_environment_no_inherited_redirects(self):
        commands = tool.Commands()
        child = Mock(pid=9999999, stdout=Mock(), stdin=None)
        child.wait.return_value = 0
        child.stdout.fileno.return_value = 1
        selector = Mock()
        selector.__enter__ = Mock(return_value=selector)
        selector.__exit__ = Mock(return_value=False)
        selector.select.return_value = [(Mock(fileobj=child.stdout), selectors.EVENT_READ)]
        with patch.dict(os.environ, {"PRODUCTION_ROOT": "/bad", "RUNTIME_BASE_COMPOSE": "/bad",
                                    "DOCKER_HOST": "tcp://remote:2375", "DOCKER_CONTEXT": "remote",
                                    "DOCKER_CONFIG": "/bad",
                                    "MEE_SMTP_FAKE_REMOTE": "true", "_JAVA_OPTIONS": "bad"}), \
                patch.object(tool.subprocess, "Popen", return_value=child) as popen, \
                patch.object(tool.selectors, "DefaultSelector", return_value=selector), \
                patch.object(tool.os, "read", return_value=b""), \
                patch.object(tool.os, "killpg", side_effect=ProcessLookupError):
            commands.run(["docker", "ps"])
        self.assertEqual(popen.call_args.kwargs["env"], tool.CHILD_ENV)
        self.assertEqual(popen.call_args.kwargs["env"]["DOCKER_HOST"],
                         "unix:///var/run/docker.sock")
        self.assertNotIn("DOCKER_CONTEXT", popen.call_args.kwargs["env"])
        self.assertNotIn("DOCKER_CONFIG", popen.call_args.kwargs["env"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_group_is_killed_and_reaped_before_tracking_cleared(self):
        commands = tool.Commands()
        child = Mock(pid=9999999, stdin=None)
        commands.child = child
        with patch.object(tool.os, "killpg", side_effect=[None, ProcessLookupError]) as kill:
            commands.reap()
        self.assertEqual(kill.call_args_list[0].args, (child.pid, signal.SIGKILL))
        child.wait.assert_called_once()
        self.assertIsNone(commands.child)

    def test_local_python_child_deadline_then_group_reap_no_docker(self):
        commands = tool.Commands()
        with self.assertRaisesRegex(tool.Rejected, "command_deadline"):
            commands.run([sys.executable, "-c", "import time; time.sleep(30)"],
                         cap=0.05, stdin=b"x" * tool.LIMIT)
        child = commands.child
        commands.begin_stop()
        commands.reap()
        self.assertIsNotNone(child.returncode)
        self.assertIsNone(commands.child)

    def test_large_stdin_and_stdout_are_drained_concurrently(self):
        payload = b"x" * tool.LIMIT
        code = ("import sys; sys.stdout.buffer.write(b'o' * 65536); "
                "sys.stdout.buffer.flush(); data=sys.stdin.buffer.read(); "
                "import hashlib; sys.stdout.buffer.write(str(len(data)).encode() + b':' + "
                "hashlib.sha256(data).hexdigest().encode())")
        output = tool.Commands().run([sys.executable, "-c", code], stdin=payload, cap=5)
        self.assertTrue(output.startswith(b"o" * 65536))
        expected = f"{len(payload)}:{hashlib.sha256(payload).hexdigest()}".encode()
        self.assertTrue(output.endswith(expected))

    def test_stdin_budget_rejected_before_child_creation(self):
        commands = tool.Commands()
        with patch.object(tool.subprocess, "Popen") as popen:
            with self.assertRaisesRegex(tool.Rejected, "command_input_budget"):
                commands.run(["docker", "compose"], stdin=b"x" * (tool.LIMIT + 1))
        popen.assert_not_called()

    def test_total_deadline_limits_stop_even_if_failure_late(self):
        clock = Mock(return_value=0)
        commands = tool.Commands(clock)
        clock.return_value = 299
        commands.begin_stop()
        self.assertEqual(commands.phase_end, 300)
        self.assertEqual(commands.remaining(20), 1)
        clock.return_value = 301
        with self.assertRaises(tool.Rejected):
            commands.remaining(1)

    def test_stdout_budget_nonzero_and_individual_deadline(self):
        for failure in ("budget", "nonzero", "deadline"):
            commands = tool.Commands()
            child = Mock(pid=9999999, stdin=None)
            child.wait.return_value = 1 if failure == "nonzero" else 0
            child.stdout.fileno.return_value = 1
            selector = Mock()
            selector.__enter__ = Mock(return_value=selector)
            selector.__exit__ = Mock(return_value=False)
            selector.select.return_value = [] if failure == "deadline" else [
                (Mock(fileobj=child.stdout), selectors.EVENT_READ)]
            with self.subTest(failure=failure), \
                    patch.object(tool.subprocess, "Popen", return_value=child), \
                    patch.object(tool.selectors, "DefaultSelector", return_value=selector), \
                    patch.object(tool.os, "read", return_value=b"x" * (tool.LIMIT + 1)
                                 if failure == "budget" else b""):
                with self.assertRaises(tool.Rejected):
                    commands.run(["docker", "ps"])
                self.assertIs(commands.child, child)

    def test_harness_and_child_import_suppress_root_bytecode(self):
        with tempfile.TemporaryDirectory(dir="/root") as temporary:
            stage = Path(temporary)
            for name in ("enable-test-vps-locationiq.py", "configure-test-vps-locationiq.py",
                         "test_vps_file_trust.py"):
                write(stage / name, Path(__file__).with_name(name).read_bytes())
            environment = dict(os.environ)
            environment.pop("PYTHONDONTWRITEBYTECODE", None)
            result = subprocess.run([sys.executable, str(stage / "enable-test-vps-locationiq.py")],
                                    capture_output=True, timeout=5, env=environment)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["outcome"], "rejected")
            self.assertNotIn(KEY.encode(), result.stdout + result.stderr)
            self.assertFalse(list(stage.rglob("*.pyc")))
            self.assertFalse(list(stage.rglob("__pycache__")))


class RecoveryAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.now = tool.datetime(2026, 12, 2, 8, 0, 0, tzinfo=tool.timezone.utc)
        self.value = {
            "incident": tool.RECOVERY_INCIDENT,
            "failure_evidence_sha256": tool.RECOVERY_EVIDENCE,
            "backend_id": "a" * 64,
            "created_at": "2026-12-01T22:30:00Z",
            "admitted_at": "2026-12-02T07:55:00Z",
            "expires_at": "2026-12-02T08:05:00Z",
        }

    def parse(self, value=None, *, raw=None):
        if raw is None:
            raw = json.dumps(self.value if value is None else value,
                             separators=(",", ":")).encode()
        return tool.parse_recovery_admission(raw, now=self.now)

    def test_exact_fresh_incident_admission(self):
        self.assertEqual(self.parse()["backend_id"], "a" * 64)

    def test_rejects_identity_timestamp_and_expiry_mutations(self):
        mutations = (
            ("incident", "other"),
            ("failure_evidence_sha256", "0" * 64),
            ("backend_id", "not-an-id"),
            ("backend_id", "a" * 64 + "\n../../state"),
            ("created_at", "2026-12-01T22:00:00Z"),
            ("admitted_at", "2026-12-02T07:40:00Z"),
            ("expires_at", "2026-12-02T08:20:00Z"),
        )
        for key, value in mutations:
            candidate = dict(self.value, **{key: value})
            with self.subTest(key=key), self.assertRaises(tool.Rejected):
                self.parse(candidate)

    def test_rejects_extra_missing_duplicate_malformed_and_oversize_input(self):
        for candidate in (
            dict(self.value, extra="value"),
            {key: value for key, value in self.value.items() if key != "backend_id"},
        ):
            with self.subTest(candidate=candidate), self.assertRaises(tool.Rejected):
                self.parse(candidate)
        duplicate = json.dumps(self.value, separators=(",", ":")).replace(
            '"incident":', '"incident":"46757262962-1","incident":', 1)
        with self.assertRaises(tool.Rejected):
            self.parse(raw=duplicate.encode())
        with self.assertRaises(tool.Rejected):
            self.parse(raw=b"{" + b" " * 2048)
        with self.assertRaises(tool.Rejected):
            self.parse(raw=b"{")

    def test_rejects_not_yet_admitted_and_expired_windows(self):
        for now in (tool.datetime(2026, 12, 2, 7, 54, 59, tzinfo=tool.timezone.utc),
                    tool.datetime(2026, 12, 2, 8, 5, 1, tzinfo=tool.timezone.utc)):
            with self.subTest(now=now), self.assertRaises(tool.Rejected):
                tool.parse_recovery_admission(json.dumps(self.value).encode(), now=now)

    def test_closed_recovery_model_and_preserved_backend_fields(self):
        model = {
            "name": "meet-production",
            "services": {
                "backend": {
                    "image": tool.IMAGE + "@" + tool.RECOVERY_DIGEST,
                    "pull_policy": "never",
                    "environment": {"GEOCODER_ENABLED": "false", "LOCATIONIQ_KEY": KEY},
                    "user": "10001:10001", "tmpfs": ["/tmp"],
                    "read_only": True, "init": True, "cap_drop": ["ALL"],
                    "security_opt": ["no-new-privileges:true"],
                    "restart": "unless-stopped", "mem_limit": "512m",
                    "logging": {"driver": "local", "options": {"max-size": "10m"}},
                    "volumes": [{"type": "volume", "source": "uploads_data",
                                 "target": "/data/uploads"}],
                    "ports": [{"target": 8080, "published": "8080",
                               "host_ip": "127.0.0.1"}],
                },
                "postgres": {},
            },
            "networks": {"default": {"name": tool.RECOVERY_NETWORK}},
            "volumes": {
                "postgres_data": {"name": "meet-production_postgres_data"},
                "uploads_data": {"name": "meet-production_uploads_data"},
            },
        }
        self.assertEqual(tool._recovery_model(model)[3], "8080")
        for key, changed in (
            ("privileged", True), ("network_mode", "host"), ("devices", ["/dev/null"]),
            ("dns", ["8.8.8.8"]), ("links", ["other:backend"]),
            ("sysctls", {"net.ipv4.ip_forward": "1"}),
            ("storage_opt", {"size": "1G"}), ("publish_all_ports", True),
            ("cap_add", ["SYS_ADMIN"]), ("extra_hosts", ["host:127.0.0.1"]),
        ):
            candidate = copy.deepcopy(model)
            candidate["services"]["backend"][key] = changed
            with self.subTest(key=key), self.assertRaises(tool.Rejected):
                tool._recovery_model(candidate)
        candidate = copy.deepcopy(model)
        candidate["services"]["backend"]["unknown_preserved_sentinel"] = True
        with self.assertRaises(tool.Rejected):
            tool._recovery_model(candidate)

    def test_recovery_model_accepts_only_named_alias_permutation(self):
        model = {
            "name": "meet-production",
            "services": {
                "backend": {
                    "pull_policy": "never", "environment": {},
                    "user": "10001:10001", "tmpfs": ["/tmp"],
                    "read_only": True, "init": True, "cap_drop": ["ALL"],
                    "security_opt": ["no-new-privileges:true"], "restart": "unless-stopped",
                    "mem_limit": "512m", "logging": {"driver": "local", "options": {}},
                    "volumes": [{"type": "volume", "source": "uploads_data",
                                 "target": "/data/uploads"}],
                    "ports": [{"target": 8080, "published": 8080, "host_ip": "127.0.0.1"}],
                    "networks": {"default": {"aliases": ["custom", "stable"]}},
                }, "postgres": {},
            },
            "networks": {"default": {"name": tool.RECOVERY_NETWORK}},
            "volumes": {
                "postgres_data": {"name": "meet-production_postgres_data"},
                "uploads_data": {"name": "meet-production_uploads_data"},
            },
        }
        self.assertEqual(tool._recovery_model(model)[2], ["custom", "stable"])
        model["services"]["backend"]["networks"]["default"]["aliases"] = ["backend"]
        with self.assertRaises(tool.Rejected):
            tool._recovery_model(model)

    def test_exact_json_equality_rejects_nested_boolean_integer_coercion(self):
        equal = tool._recovery_exact_equal
        self.assertTrue(equal({"known": [1, {"value": False}]},
                              {"known": [1, {"value": False}]}))
        for left, right in (
            ({"known": {"flag": True}}, {"known": {"flag": 1}}),
            ({"unknown": [{"flag": False}]}, {"unknown": [{"flag": 0}]}),
        ):
            with self.subTest(left=left, right=right):
                self.assertFalse(equal(left, right))

    def test_recovery_model_build_stop_grace_and_null_alias_contract(self):
        base = {
            "name": "meet-production",
            "services": {"backend": {
                "pull_policy": "never", "environment": {},
                "user": "10001:10001", "tmpfs": ["/tmp"],
                "read_only": True, "init": True, "cap_drop": ["ALL"],
                "security_opt": ["no-new-privileges:true"], "restart": "unless-stopped",
                "mem_limit": "512m", "logging": {"driver": "local", "options": {}},
                "volumes": [{"type": "volume", "source": "uploads_data",
                             "target": "/data/uploads"}],
                "ports": [{"target": 8080, "published": 8080, "host_ip": "127.0.0.1"}],
                "networks": {"default": {"aliases": None}},
            }, "postgres": {}},
            "networks": {"default": {"name": tool.RECOVERY_NETWORK}},
            "volumes": {
                "postgres_data": {"name": "meet-production_postgres_data"},
                "uploads_data": {"name": "meet-production_uploads_data"},
            },
        }
        self.assertEqual(tool._recovery_model(base)[2], [])
        candidate = copy.deepcopy(base)
        candidate["services"]["backend"]["build"] = {}
        self.assertEqual(tool._recovery_model(candidate)[2], [])
        for key, value in (("build", {"context": "."}),
                           ("stop_grace_period", "10s")):
            candidate = copy.deepcopy(base)
            candidate["services"]["backend"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(tool.Rejected):
                tool._recovery_model(candidate)

    def test_closed_hostconfig_projection_rejects_each_preserved_field_mutation(self):
        model = {"services": {"backend": {
            "logging": {"options": {"max-size": "10m"}},
        }}}
        host = {
            "ReadonlyRootfs": True, "Init": True, "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"], "Tmpfs": {"/tmp": ""},
            "Memory": 536870912,
            "RestartPolicy": {"Name": "unless-stopped", "MaximumRetryCount": 0},
            "LogConfig": {"Type": "local", "Config": {"max-size": "10m"}},
            "PortBindings": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]},
            "NetworkMode": tool.RECOVERY_NETWORK,
            "Privileged": False, "PublishAllPorts": False, "CapAdd": [],
            "Devices": [], "DeviceRequests": [], "DeviceCgroupRules": [],
            "Dns": [], "DnsOptions": [], "DnsSearch": [], "ExtraHosts": [],
            "GroupAdd": [], "Links": [], "VolumesFrom": [], "Sysctls": {},
            "StorageOpt": {}, "PidMode": "", "UTSMode": "", "UsernsMode": "",
            "IpcMode": "private",
        }
        self.assertEqual(tool._recovery_hostconfig(
            {"HostConfig": host}, model, "8080", 536870912), host)
        mutations = {
            "ReadonlyRootfs": False, "Init": False, "CapDrop": [],
            "SecurityOpt": [], "Tmpfs": {}, "Memory": 536870911,
            "RestartPolicy": {"Name": "always", "MaximumRetryCount": 0},
            "LogConfig": {"Type": "json-file", "Config": {}},
            "PortBindings": {}, "NetworkMode": "bridge",
            "Privileged": True, "PublishAllPorts": True, "CapAdd": ["ALL"],
            "Devices": [{"PathOnHost": "/dev/null"}], "DeviceRequests": [{"Count": -1}],
            "DeviceCgroupRules": ["c 1:3 rwm"], "Dns": ["8.8.8.8"],
            "DnsOptions": ["ndots:1"], "DnsSearch": ["invalid"],
            "ExtraHosts": ["host:127.0.0.1"], "GroupAdd": ["0"],
            "Links": ["/foreign:/backend"], "VolumesFrom": ["/foreign"],
            "Sysctls": {"net.ipv4.ip_forward": "1"}, "StorageOpt": {"size": "1G"},
            "PidMode": "host", "UTSMode": "host", "UsernsMode": "host",
            "IpcMode": "host",
        }
        for key, value in mutations.items():
            candidate = dict(host, **{key: value})
            with self.subTest(key=key), self.assertRaises(tool.Rejected):
                tool._recovery_hostconfig({"HostConfig": candidate}, model, "8080", 536870912)
        for key, value in (
                ("Memory", True),
                ("RestartPolicy", {"Name": "unless-stopped", "MaximumRetryCount": False}),
                ("Privileged", 0)):
            candidate = dict(host, **{key: value})
            with self.subTest(key=key, value=value), self.assertRaises(tool.Rejected):
                tool._recovery_hostconfig({"HostConfig": candidate}, model, "8080", 536870912)
        old_with_unknown = dict(host, UnknownHostOption={"preserved": True})
        new_with_unknown = dict(old_with_unknown, UnknownHostOption={"preserved": False})
        self.assertEqual(tool._recovery_hostconfig(
            {"HostConfig": old_with_unknown}, model, "8080", 536870912),
            old_with_unknown)
        self.assertNotEqual(old_with_unknown, new_with_unknown)

    def test_closed_network_projection_requires_every_preserved_endpoint_field(self):
        container = {"Id": "a" * 64, "Name": "/meet-production-backend-1"}
        endpoint = {
            "NetworkID": "b" * 64, "IPAMConfig": None, "Links": None, "DriverOpts": None,
            "Aliases": ["backend", "meet-production-backend-1", "a" * 64],
            "DNSNames": ["backend", "meet-production-backend-1", "a" * 64],
            "EndpointID": "c" * 64, "IPAddress": "172.20.0.2", "IPPrefixLen": 16,
            "Gateway": "172.20.0.1", "MacAddress": "02:42:ac:14:00:02",
            "GlobalIPv6Address": "", "GlobalIPv6PrefixLen": 0, "IPv6Gateway": "",
        }
        self.assertIsNone(tool._recovery_network_values(
            endpoint, container, [], running=True))
        mutations = {
            "NetworkID": "foreign", "IPAMConfig": {"IPv4Address": "172.20.0.3"},
            "Links": ["foreign"], "DriverOpts": {"com.docker.network.endpoint.exposedports": ""},
            "Aliases": ["backend"], "DNSNames": ["foreign"],
            "EndpointID": "bad", "IPAddress": "not-an-ip", "IPPrefixLen": 0,
            "Gateway": "bad", "MacAddress": "01:00:00:00:00:00",
            "GlobalIPv6Address": "2001:db8::1", "GlobalIPv6PrefixLen": 64,
            "IPv6Gateway": "2001:db8::2",
        }
        for key, value in mutations.items():
            candidate = dict(endpoint, **{key: value})
            with self.subTest(key=key), self.assertRaises(tool.Rejected):
                tool._recovery_network_values(candidate, container, [], running=True)
        for key in endpoint.keys() - {"DNSNames"}:
            candidate = dict(endpoint)
            del candidate[key]
            with self.subTest(missing=key), self.assertRaises(tool.Rejected):
                tool._recovery_network_values(candidate, container, [], running=True)

    def test_mount_projection_preserves_every_mount_field_and_sorts_destinations(self):
        mounts = [
            {"Type": "volume", "Name": "meet-production_uploads_data",
             "Source": "/var/lib/docker/volumes/uploads/_data",
             "Destination": "/data/uploads", "Driver": "local", "Mode": "z",
             "RW": True, "Propagation": ""},
            {"Type": "tmpfs", "Name": "", "Source": "", "Destination": "/tmp",
             "Driver": "", "Mode": "", "RW": True, "Propagation": ""},
        ]
        model = {"services": {"backend": {"tmpfs": ["/tmp"]}}}
        projected = tool._recovery_mounts({"Mounts": mounts}, model)
        self.assertEqual([item["Destination"] for item in projected],
                         ["/data/uploads", "/tmp"])
        fields = dict(mounts[0])
        for key in fields:
            candidate = copy.deepcopy(mounts)
            candidate[0][key] = not fields[key] if isinstance(fields[key], bool) else "changed"
            with self.subTest(field=key):
                try:
                    changed = tool._recovery_mounts({"Mounts": candidate}, model)
                except tool.Rejected:
                    continue
                self.assertNotEqual(projected, changed)
        with self.assertRaises(tool.Rejected):
            tool._recovery_mounts({"Mounts": [dict(mounts[0], Destination="/other")]}, model)
        with self.assertRaises(tool.Rejected):
            tool._recovery_mounts({"Mounts": [mounts[0], dict(mounts[0])]}, model)
        with self.assertRaises(tool.Rejected):
            tool._recovery_mounts({}, model)
        readonly_tmpfs = [dict(mounts[0]), dict(mounts[1], RW=False)]
        with self.assertRaises(tool.Rejected):
            tool._recovery_mounts({"Mounts": readonly_tmpfs}, model)

    @staticmethod
    def stop_recovery(old_id="a" * 64):
        recovery = object.__new__(tool.StoppedV3Recovery)
        recovery.lock_held = True
        recovery.published_state = "published"
        recovery.up_may_have_started = False
        recovery.up_completed = False
        recovery.old_id = old_id
        recovery.old_created = "2026-12-01T22:30:00Z"
        recovery.old_projection = {
            "working_dir": "/opt/meet-backend",
            "config_files": "/opt/meet-backend/compose.yml",
        }
        recovery.owned_replacement = None
        return recovery

    @staticmethod
    def stop_record(container_id, *, created="2026-12-01T22:30:00Z", replace=None):
        labels = {
            "com.docker.compose.project": "meet-production",
            "com.docker.compose.service": "backend",
            "com.docker.compose.container-number": "1",
            "com.docker.compose.oneoff": "False",
            "org.opencontainers.image.revision": tool.RECOVERY_SOURCE,
            "org.opencontainers.image.version": tool.RECOVERY_VERSION,
            "org.opencontainers.image.source": tool.SOURCE,
            "com.docker.compose.project.working_dir": "/opt/meet-backend",
            "com.docker.compose.project.config_files": "/opt/meet-backend/compose.yml",
        }
        if replace is not None:
            labels["com.docker.compose.replace"] = replace
        return {
            "Id": container_id, "Created": created, "Image": tool.RECOVERY_IMAGE_ID,
            "Config": {"Image": tool.IMAGE + "@" + tool.RECOVERY_DIGEST, "Labels": labels},
            "State": {"Running": True},
        }

    def test_owned_stop_predicate_allows_only_admitted_old_before_up(self):
        recovery = self.stop_recovery()
        target = self.stop_record(recovery.old_id)
        self.assertEqual(recovery._stop_target([recovery.old_id], target,
                                               discovery_wall=None, discovery_mono=None),
                         (recovery.old_id, True, False))
        with self.assertRaises(tool.Rejected):
            recovery._stop_target(["b" * 64], target,
                                  discovery_wall=None, discovery_mono=None)

    def test_ambiguous_up_requires_unique_replace_lineage_and_time_window(self):
        recovery = self.stop_recovery()
        replacement_id = "b" * 64
        recovery.up_may_have_started = True
        recovery.up_started_wall = tool.datetime(2026, 12, 2, 8, 0, 0,
                                                  tzinfo=tool.timezone.utc)
        recovery.up_started_mono = 100.0
        upper_wall = tool.datetime(2026, 12, 2, 8, 0, 2, tzinfo=tool.timezone.utc)
        candidate = self.stop_record(
            replacement_id, created="2026-12-02T08:00:01Z", replace=recovery.old_id)
        self.assertEqual(recovery._stop_target(
            [replacement_id], candidate, discovery_wall=upper_wall,
            discovery_mono=102.0), (replacement_id, True, True))
        for ids, record in (
            ([replacement_id, "c" * 64], candidate),
            ([replacement_id], self.stop_record(
                replacement_id, created="2026-12-02T08:00:01Z", replace="d" * 64)),
            ([replacement_id], self.stop_record(
                replacement_id, created="2026-12-02T07:59:59Z", replace=recovery.old_id)),
        ):
            with self.subTest(ids=ids, record=record), self.assertRaises(tool.Rejected):
                recovery._stop_target(ids, record, discovery_wall=upper_wall,
                                      discovery_mono=102.0)


class RecoveryFixture:
    def __init__(self, *, failure=None, old_ports=None, new_mutation=None,
                 custom_aliases=(), hostname=None, postgres_change_on_up=False,
                 staged_tool_change_on_up=False, receipt_change_on_up=False,
                 snapshot_change_on_up=False, old_mutation=None,
                 backend_ids_before=None):
        self.temporary = tempfile.TemporaryDirectory(dir="/root")
        self.home = Path(self.temporary.name)
        self.root, self.state, self.runtime, self.stage = [
            self.home / name for name in ("root", "state", "runtime", "stage")]
        for directory in (self.root, self.state, self.runtime, self.stage):
            directory.mkdir(mode=0o700)
        self.old_id = "a" * 64
        self.new_id = "b" * 64
        self.postgres_id = "c" * 64
        self.key = KEY
        self.env_bytes = (
            f"BACKEND_IMAGE={tool.IMAGE}@{tool.RECOVERY_DIGEST}\n"
            f"BACKEND_REVISION={tool.RECOVERY_SOURCE}\n"
            f"BACKEND_VERSION={tool.RECOVERY_VERSION}\n"
            f"LOCATIONIQ_KEY={self.key}\n"
            "GEOCODER_ENABLED=true\nTIMEPAD_ENABLED=true\n"
            "INGESTION_ENABLED=true\nNONSECRET_ENV_FILE_VALUE=fixture-value\n"
        ).encode()
        self.env_path = self.root / ".env.production"
        write(self.env_path, self.env_bytes)
        write(self.state / ".deploy.lock", b"")
        deployment = self.state / (tool.RECOVERY_RUN_KEY + "-final-deploy")
        deployment.mkdir(mode=0o700)
        write(deployment / "terminal.json", json.dumps({
            "schemaVersion": 1, "runKey": tool.RECOVERY_RUN_KEY,
            "outcome": "committed"}).encode())
        write(deployment / "config.env.target", self.env_bytes)
        self.compose_bytes = b"reviewed incident compose fixture\n"
        for active, snapshot in (("active-compose.yml", "config.base-compose.yml"),
                                 ("active-runtime.override.yml",
                                  "target-runtime.override.yml")):
            write(self.runtime / active, self.compose_bytes)
            write(deployment / snapshot, self.compose_bytes)
        for name in ("production-compose.sh", "enable-test-vps-locationiq.py",
                     "configure-test-vps-locationiq.py", "test_vps_file_trust.py"):
            write(self.stage / name, Path(__file__).with_name(name).read_bytes())
        self.old_ports = old_ports
        self.new_mutation = new_mutation
        self.old_mutation = old_mutation
        self.backend_ids_before = backend_ids_before
        self.custom_aliases = list(custom_aliases)
        self.hostname = hostname
        self.postgres_change_on_up = postgres_change_on_up
        self.staged_tool_change_on_up = staged_tool_change_on_up
        self.receipt_change_on_up = receipt_change_on_up
        self.snapshot_change_on_up = snapshot_change_on_up
        self.failure = failure
        now = tool.datetime.now(tool.timezone.utc).replace(microsecond=0)
        admission = {
            "incident": tool.RECOVERY_INCIDENT,
            "failure_evidence_sha256": tool.RECOVERY_EVIDENCE,
            "backend_id": self.old_id,
            "created_at": "2026-12-01T22:30:00Z",
            "admitted_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at": (now + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self.admission = json.dumps(admission, separators=(",", ":")).encode()
        self.commands = RecoveryFakeCommands(self)
        self.recovery = tool.StoppedV3Recovery(
            source=tool.RECOVERY_SOURCE, digest=tool.RECOVERY_DIGEST,
            image_id=tool.RECOVERY_IMAGE_ID, version=tool.RECOVERY_VERSION,
            run_key=tool.RECOVERY_RUN_KEY, tooling_sha="d" * 40,
            run_id="123456", run_attempt="1", admission=self.admission,
            root=self.root, state=self.state, runtime=self.runtime, stage=self.stage,
            commands=self.commands)

    def close(self):
        self.temporary.cleanup()

    def model(self, env_path):
        env = tool.env_file(Path(env_path).read_bytes())
        service = {
            "image": tool.IMAGE + "@" + tool.RECOVERY_DIGEST,
            "pull_policy": "never",
            "environment": env,
            "user": "10001:10001",
            "tmpfs": ["/tmp"],
            "read_only": True,
            "init": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "restart": "unless-stopped",
            "mem_limit": "512m",
            "logging": {"driver": "local", "options": {"max-size": "10m"}},
            "volumes": [{"type": "volume", "source": "uploads_data",
                         "target": "/data/uploads"}],
            "ports": [{"target": 8080, "published": "8080",
                       "host_ip": "127.0.0.1"}],
        }
        if self.custom_aliases:
            service["networks"] = {"default": {"aliases": list(self.custom_aliases)}}
        if self.hostname is not None:
            service["hostname"] = self.hostname
        return {
            "name": "meet-production",
            "services": {"backend": service, "postgres": {"image": "postgres:16"}},
            "networks": {"default": {"name": tool.RECOVERY_NETWORK}},
            "volumes": {
                "postgres_data": {"name": "meet-production_postgres_data"},
                "uploads_data": {"name": "meet-production_uploads_data"},
            },
        }

    def image_record(self):
        return {
            "Id": tool.RECOVERY_IMAGE_ID,
            "Config": {
                "Env": ["PATH=/usr/bin", "JAVA_TOOL_OPTIONS=" + tool.off.DEFAULT_JAVA_OPTIONS],
                "User": "10001:10001",
                "Entrypoint": ["java", "-jar", "app.jar"],
                "Cmd": None,
                "WorkingDir": "/app",
                "Healthcheck": {"Test": ["CMD", "curl", "--fail", "http://localhost:8080/health"],
                                "Interval": 30_000_000_000, "Timeout": 10_000_000_000,
                                "Retries": 3},
                "ExposedPorts": {"8080/tcp": {}},
                "Labels": {
                    "org.opencontainers.image.revision": tool.RECOVERY_SOURCE,
                    "org.opencontainers.image.version": tool.RECOVERY_VERSION,
                    "org.opencontainers.image.source": tool.SOURCE,
                },
            },
        }

    def backend_record(self, *, new=False, stopped_ports=None):
        cid = self.new_id if new else self.old_id
        values = {item.split("=", 1)[0]: item.split("=", 1)[1]
                  for item in self.image_record()["Config"]["Env"]}
        values.update(self.model(self.env_path)["services"]["backend"]["environment"])
        if new:
            values["GEOCODER_ENABLED"] = "false"
        config_hash = OFF_HASH if new else ON_HASH
        labels = {
            "com.docker.compose.project": "meet-production",
            "com.docker.compose.service": "backend",
            "com.docker.compose.container-number": "1",
            "com.docker.compose.oneoff": "False",
            "com.docker.compose.config-hash": config_hash,
            "com.docker.compose.project.working_dir": "/opt/meet-backend",
            "com.docker.compose.project.config_files": "/opt/meet-backend/compose.yml",
            "org.opencontainers.image.revision": tool.RECOVERY_SOURCE,
            "org.opencontainers.image.version": tool.RECOVERY_VERSION,
            "org.opencontainers.image.source": tool.SOURCE,
            "custom.fixture": "unchanged",
        }
        if new:
            labels["com.docker.compose.replace"] = self.old_id
        host = {
            "ReadonlyRootfs": True, "Init": True, "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"], "Tmpfs": {"/tmp": ""},
            "Memory": 536870912,
            "RestartPolicy": {"Name": "unless-stopped", "MaximumRetryCount": 0},
            "LogConfig": {"Type": "local", "Config": {"max-size": "10m"}},
            "PortBindings": {"8080/tcp": [
                {"HostIp": "127.0.0.1", "HostPort": "8080"}]},
            "NetworkMode": tool.RECOVERY_NETWORK,
            "Privileged": False, "PublishAllPorts": False, "CapAdd": [],
            "Devices": [], "DeviceRequests": [], "DeviceCgroupRules": [],
            "Dns": [], "DnsOptions": [], "DnsSearch": [], "ExtraHosts": [],
            "GroupAdd": [], "Links": [], "VolumesFrom": [], "Sysctls": {},
            "StorageOpt": {}, "PidMode": "", "UTSMode": "", "UsernsMode": "",
            "IpcMode": "private", "UnknownHostSentinel": {"typed": "preserved"},
        }
        network = {
            "NetworkID": "e" * 64,
            "IPAMConfig": None, "Links": None, "DriverOpts": None,
            "Aliases": ["backend", "meet-production-backend-1",
                        *self.custom_aliases, cid, cid[:12]],
            "DNSNames": ["backend", "meet-production-backend-1",
                         *self.custom_aliases, cid, cid[:12]],
            "EndpointID": ("f" if new else "9") * 64,
            "IPAddress": "172.20.0.3" if new else "172.20.0.2",
            "IPPrefixLen": 16, "Gateway": "172.20.0.1",
            "MacAddress": "02:42:ac:14:00:03" if new else "02:42:ac:14:00:02",
            "GlobalIPv6Address": "", "GlobalIPv6PrefixLen": 0, "IPv6Gateway": "",
            "UnknownEndpointSentinel": {"typed": "preserved"},
        }
        projection_ports = ({"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}
                            if new else stopped_ports)
        record = {
            "Id": cid,
            "Created": (self.commands.new_created if new else "2026-12-01T22:30:00Z"),
            "Name": "/meet-production-backend-1",
            "Image": tool.RECOVERY_IMAGE_ID,
            "Config": {
                "Image": tool.IMAGE + "@" + tool.RECOVERY_DIGEST,
                "User": "10001:10001",
                "Entrypoint": ["java", "-jar", "app.jar"], "Cmd": None,
                "WorkingDir": "/app", "Healthcheck": copy.deepcopy(
                    self.image_record()["Config"]["Healthcheck"]),
                "ExposedPorts": {"8080/tcp": {}},
                "Env": [name + "=" + value for name, value in values.items()],
                "Labels": labels, "Hostname": self.hostname or cid[:12],
                "UnknownConfigSentinel": {"typed": "preserved"},
            },
            "State": {
                "Status": "running" if new else "exited",
                "Running": new, "Paused": False, "Restarting": False, "Dead": False,
                "OOMKilled": False, "Error": "", "Pid": 1234 if new else 0,
                "ExitCode": 0 if new else 137,
                "Health": {"Status": "healthy"} if new else {"Status": "unhealthy"},
                "StartedAt": "2026-12-02T08:00:00Z" if new else "2026-12-01T22:30:00Z",
                "FinishedAt": "" if new else "2026-12-01T22:40:00Z",
            },
            "HostConfig": host,
            "Mounts": [
                {"Type": "volume", "Name": "meet-production_uploads_data",
                 "Source": "/var/lib/docker/volumes/meet-production_uploads_data/_data",
                 "Destination": "/data/uploads", "Driver": "local", "Mode": "z",
                 "RW": True, "Propagation": ""},
                {"Type": "tmpfs", "Name": "", "Source": "", "Destination": "/tmp",
                 "Driver": "", "Mode": "", "RW": True, "Propagation": ""},
            ],
            "NetworkSettings": {
                "Ports": projection_ports,
                "Networks": {tool.RECOVERY_NETWORK: network},
                "SandboxID": ("8" if new else "") * 64,
                "SandboxKey": "/var/run/docker/netns/123456789abc" if new else "",
                "UnknownNetworkSetting": {"typed": "preserved"},
            },
        }
        if new and self.new_mutation:
            self.new_mutation(record)
        if not new and self.old_mutation:
            self.old_mutation(record)
        return record

    def postgres_record(self):
        started = ("2026-12-02T08:01:00Z"
                   if self.commands.recreated and self.postgres_change_on_up
                   else "2026-12-01T20:00:00Z")
        return {
            "Id": self.postgres_id, "Image": "sha256:" + "7" * 64,
            "Config": {"Env": ["POSTGRES_DB=meet"], "Labels": {
                "com.docker.compose.project": "meet-production",
                "com.docker.compose.service": "postgres",
                "fixture": "preserved",
            }},
            "HostConfig": {"ReadonlyRootfs": False, "Memory": 1024},
            "State": {"Running": True, "Health": {"Status": "healthy"},
                      "StartedAt": started},
            "Mounts": [{"Type": "volume", "Name": "meet-production_postgres_data",
                        "Source": "/var/lib/docker/volumes/meet-production_postgres_data/_data",
                        "Destination": "/var/lib/postgresql/data", "RW": True}],
            "NetworkSettings": {"Ports": {"5432/tcp": None}},
        }


class RecoveryFakeCommands(tool.RecoveryCommands):
    def __init__(self, fixture):
        self.fixture = fixture
        self.log = []
        self.recreated = False
        self.stopped_ids = []
        self.fail_up_after_recreate = False
        self.no_backend_after_up = False
        self.old_only_after_up = False
        self.late_backend_after_failure_discovery = False
        self.late_backend_discovered = False
        self.old_running_after_up = False
        self.old_inspects = 0
        self.advance_after_inspect = 0
        self.advance_after_reap = 0
        self.advance_after_enumeration = 0
        self.stop_error = False
        self.inspect_error_after_stop = False
        self.inspect_replacement_error = False
        self.readback_mutation = None
        self.failure_replacement_mutation = None
        self.replacement_inspects = 0
        self.clock_value = 1000.0
        self.failure_inspects = 0
        self.backend_enumerations = 0
        self.failures = {}
        self.extra_backend_ids = []
        self.enumeration_error = False
        self.staged_read_count = 0
        self.old_running = False
        self.post_render_hash_drift = False
        self.off_hash_calls = 0
        self.new_created = "2026-12-02T08:00:00.000000Z"
        super().__init__(clock=lambda: self.clock_value)

    def reap_by(self, deadline):
        self.log.append(("reap_by", deadline))
        self.clock_value += self.advance_after_reap
        self.advance_after_reap = 0

    def run(self, arguments, cap=10, stdin=None, extra_env=None, before_start=None):
        self.log.append((list(arguments), cap, stdin, extra_env))
        fail_key = self.failures.get(tuple(arguments[:3]))
        if fail_key:
            raise tool.Rejected(fail_key)
        if arguments[:3] == ["docker", "image", "inspect"]:
            return json.dumps([self.fixture.image_record()]).encode()
        if arguments[:2] == ["docker", "compose"]:
            if arguments[-2:] == ["--hash", "backend"]:
                model = json.loads(stdin)
                flag = model["services"]["backend"]["environment"]["GEOCODER_ENABLED"]
                if flag == "false":
                    self.off_hash_calls += 1
                    if self.post_render_hash_drift and self.off_hash_calls > 1:
                        return ("backend " + "9" * 64 + "\n").encode()
                return ("backend " + (ON_HASH if flag == "true" else OFF_HASH) + "\n").encode()
            env_path = arguments[arguments.index("--env-file") + 1]
            return json.dumps(self.fixture.model(env_path)).encode()
        if arguments[:2] == ["docker", "ps"]:
            if "label=com.docker.compose.service=postgres" in arguments:
                return (self.fixture.postgres_id + "\n").encode()
            if "label=com.docker.compose.service=backend" in arguments:
                self.backend_enumerations += 1
                if self.enumeration_error:
                    raise tool.Rejected("backend_enumeration_timeout")
                if self.late_backend_after_failure_discovery and self.recreated:
                    if not self.late_backend_discovered:
                        self.late_backend_discovered = True
                        return b""
                    return (self.fixture.new_id + "\n").encode()
                if self.no_backend_after_up and self.recreated:
                    return b""
                if self.old_only_after_up and self.recreated:
                    return (self.fixture.old_id + "\n").encode()
                if self.stopped_ids:
                    return b""
                if self.recreated:
                    return ("\n".join([self.fixture.new_id, *self.extra_backend_ids]) + "\n").encode()
                if self.fixture.backend_ids_before is not None:
                    return ("\n".join(self.fixture.backend_ids_before) + "\n").encode()
                return (self.fixture.old_id + "\n").encode()
        if arguments[:2] == ["docker", "inspect"]:
            cid = arguments[2]
            if self.inspect_replacement_error and cid == self.fixture.new_id:
                raise tool.Rejected("replacement_inspect_timeout")
            if self.inspect_error_after_stop and self.stopped_ids and cid in self.stopped_ids:
                raise tool.Rejected("stop_readback_timeout")
            if cid == self.fixture.postgres_id:
                record = self.fixture.postgres_record()
            elif cid == self.fixture.old_id:
                self.old_inspects += 1
                record = self.fixture.backend_record(
                    stopped_ports=self.fixture.old_ports)
                if self.old_running or (self.old_running_after_up and self.recreated):
                    record["State"].update({
                        "Status": "running", "Running": True, "Health": {"Status": "healthy"},
                    })
                if cid in self.stopped_ids:
                    record["State"].update({
                        "Status": "exited", "Running": False, "Paused": False,
                        "Restarting": False, "Dead": False,
                    })
            else:
                record = self.fixture.backend_record(new=True)
                self.replacement_inspects += 1
                if self.replacement_inspects > 1 and self.failure_replacement_mutation:
                    self.failure_replacement_mutation(record)
                if cid in self.stopped_ids:
                    record["State"].update({
                        "Status": "exited", "Running": False, "Paused": False,
                        "Restarting": False, "Dead": False,
                    })
            if self.readback_mutation and cid in self.stopped_ids:
                self.readback_mutation(record)
            return json.dumps([record]).encode()
        if arguments[:1] == ["bash"]:
            if arguments[2:] == WRAPPER:
                if before_start:
                    before_start()
                self.recreated = True
                self.new_created = tool.datetime.now(tool.timezone.utc).isoformat(
                    timespec="microseconds").replace("+00:00", "Z")
                if self.fixture.staged_tool_change_on_up:
                    path = self.fixture.stage / "production-compose.sh"
                    path.write_bytes(path.read_bytes() + b"\n# fixture drift\n")
                if self.fixture.receipt_change_on_up:
                    path = self.fixture.state / (tool.RECOVERY_RUN_KEY + "-final-deploy") / "terminal.json"
                    path.write_bytes(path.read_bytes() + b" ")
                if self.fixture.snapshot_change_on_up:
                    path = self.fixture.runtime / "active-compose.yml"
                    path.write_bytes(path.read_bytes() + b"\n# fixture drift\n")
                if self.fail_up_after_recreate:
                    raise tool.Rejected("up_completion_unknown")
                return b""
        if arguments[:4] == ["docker", "stop", "--time", "10"]:
            if self.stop_error:
                raise tool.Rejected("stop_timeout")
            self.stopped_ids.append(arguments[4])
            return b""
        raise AssertionError(f"unmodeled recovery command: {arguments!r}")

    def failure_step(self, arguments, total_cap, *, cleanup_reserve=1):
        self.log.append(("failure_step", list(arguments), total_cap, cleanup_reserve,
                         self.clock_value))
        result = super().failure_step(
            arguments, total_cap, cleanup_reserve=cleanup_reserve)
        if arguments[:2] == ["docker", "ps"] and self.advance_after_enumeration:
            self.clock_value += self.advance_after_enumeration
            self.advance_after_enumeration = 0
        if arguments[:2] == ["docker", "inspect"] and self.advance_after_inspect:
            self.clock_value += self.advance_after_inspect
            self.advance_after_inspect = 0
        return result


class RecoveryExecutionTests(unittest.TestCase):
    def fixture(self, **kwargs):
        fixture = RecoveryFixture(**kwargs)
        self.addCleanup(fixture.close)
        return fixture

    def projections(self, fixture):
        recovery = fixture.recovery
        recovery._load_admission()
        candidate_model = copy.deepcopy(recovery.model)
        candidate_model["services"]["backend"]["environment"]["GEOCODER_ENABLED"] = "false"
        recovery.candidate_model = candidate_model
        recovery.candidate_hash = OFF_HASH
        replacement = fixture.backend_record(new=True)
        projection = tool._recovery_projection(
            replacement, stopped=False, model=candidate_model, image=recovery.image,
            config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory)
        recovery._compare_recovery(recovery.old_projection, projection)
        return recovery.old_projection, replacement, candidate_model, recovery

    def admitted_projection_pair(self, fixture):
        recovery = fixture.recovery
        recovery._load_admission()
        candidate_model = copy.deepcopy(recovery.model)
        candidate_model["services"]["backend"]["environment"]["GEOCODER_ENABLED"] = "false"
        recovery.candidate_model = candidate_model
        recovery.candidate_hash = OFF_HASH
        replacement = fixture.backend_record(new=True)
        projection = tool._recovery_projection(
            replacement, stopped=False, model=candidate_model, image=recovery.image,
            config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory)
        recovery._compare_recovery(recovery.old_projection, projection)
        return recovery.old_projection, replacement, candidate_model, recovery

    def test_prior_generation_old_replace_label_allows_admitted_replacement(self):
        fixture = self.fixture(
            old_ports={},
            old_mutation=lambda record: record["Config"]["Labels"].update({
                "com.docker.compose.replace": "d" * 64}))
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "committed")
        self.assertEqual(result["new_backend_id"], fixture.new_id)
        self.assertEqual(result["stop"], "not_attempted")
        self.assertEqual(len([call for call in fixture.commands.log
                              if isinstance(call[0], list) and call[0][:1] == ["bash"]]), 1)

    def test_complete_recovery_preserves_state_and_performs_one_exact_up(self):
        fixture = self.fixture(old_ports={})
        before = fixture.env_path.read_bytes()
        deployment = fixture.state / (tool.RECOVERY_RUN_KEY + "-final-deploy")
        preserved_paths = {
            deployment / "terminal.json": (deployment / "terminal.json").read_bytes(),
            deployment / "config.env.target": (deployment / "config.env.target").read_bytes(),
            fixture.runtime / "active-compose.yml": (fixture.runtime / "active-compose.yml").read_bytes(),
            fixture.runtime / "active-runtime.override.yml":
                (fixture.runtime / "active-runtime.override.yml").read_bytes(),
            fixture.stage / "production-compose.sh":
                (fixture.stage / "production-compose.sh").read_bytes(),
        }
        deployment = fixture.state / (tool.RECOVERY_RUN_KEY + "-final-deploy")
        preserved_paths = {
            deployment / "terminal.json": (deployment / "terminal.json").read_bytes(),
            deployment / "config.env.target": (deployment / "config.env.target").read_bytes(),
            fixture.runtime / "active-compose.yml": (fixture.runtime / "active-compose.yml").read_bytes(),
            fixture.runtime / "active-runtime.override.yml":
                (fixture.runtime / "active-runtime.override.yml").read_bytes(),
            fixture.stage / "production-compose.sh":
                (fixture.stage / "production-compose.sh").read_bytes(),
        }
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "committed")
        self.assertEqual(result["consumed"], "consumed")
        self.assertEqual(result["published"], "published")
        self.assertTrue(result["geocoder_off"])
        self.assertTrue(result["healthy"])
        self.assertTrue(result["postgres_preserved"])
        self.assertEqual(fixture.env_path.read_bytes(),
                         before.replace(b"GEOCODER_ENABLED=true\n",
                                        b"GEOCODER_ENABLED=false\n"))
        backend_up = [call for call in fixture.commands.log
                      if isinstance(call[0], list) and call[0][:1] == ["bash"]
                      and call[0][2:] == WRAPPER]
        self.assertEqual(len(backend_up), 1)
        self.assertEqual(backend_up[0][0][2:], WRAPPER)
        record = fixture.state / tool.RECOVERY_RECORD
        self.assertTrue(record.is_file())
        self.assertEqual(stat.S_IMODE(record.stat().st_mode), 0o600)
        self.assertEqual(json.loads(record.read_bytes())["old_backend_id"], fixture.old_id)
        self.assertFalse(list(fixture.root.glob(".locationiq-recovery-*")))
        for path, content in preserved_paths.items():
            self.assertEqual(path.read_bytes(), content)
        docker_calls = [call[0] for call in fixture.commands.log
                        if isinstance(call[0], list) and call[0][:1] == ["docker"]]
        allowed_docker = {("image", "inspect"), ("compose",), ("ps",), ("inspect",),
                          ("stop",)}
        self.assertTrue(all(tuple(call[1:2]) in allowed_docker or
                            tuple(call[1:3]) in allowed_docker for call in docker_calls),
                        docker_calls)
        for call in fixture.commands.log:
            if isinstance(call[0], list):
                if call[0][:1] == ["bash"]:
                    self.assertEqual(call[0][2:], WRAPPER)
                elif call[0][:1] == ["docker"]:
                    self.assertNotIn(call[0][1], ("pull", "build", "down", "exec"))
                    self.assertNotIn(["volume", "rm"], [
                        call[0][1:3]])
        postgres_calls = [call for call in fixture.commands.log
                          if isinstance(call[0], list) and call[0][:2] == ["docker", "inspect"]
                          and call[0][2] == fixture.postgres_id]
        self.assertGreaterEqual(len(postgres_calls), 2)

    def test_entry_tuple_env_and_consumed_state_rejections_are_prewrite(self):
        baseline = self.fixture(old_ports={})
        env = baseline.env_bytes
        mutations = {
            "wrong_run_key": {"run_key": "wrong-run"},
            "wrong_source": {"source": "0" * 40},
            "wrong_digest": {"digest": "sha256:" + "0" * 64},
            "wrong_image_id": {"image_id": "sha256:" + "0" * 64},
            "wrong_version": {"version": "9.9.9"},
            "wrong_attempt": {"run_attempt": "2"},
            "wrong_tooling": {"tooling_sha": "z" * 40},
            "wrong_run_id": {"run_id": "not-a-run-id"},
            "boolean_attempt": {"run_attempt": True},
            "floating_attempt": {"run_attempt": 1.0},
        }
        for name, changes in mutations.items():
            fixture = self.fixture(old_ports={})
            recovery_args = {
                "source": tool.RECOVERY_SOURCE, "digest": tool.RECOVERY_DIGEST,
                "image_id": tool.RECOVERY_IMAGE_ID, "version": tool.RECOVERY_VERSION,
                "run_key": tool.RECOVERY_RUN_KEY, "tooling_sha": "d" * 40,
                "run_id": "123456", "run_attempt": "1", "admission": fixture.admission,
                "root": fixture.root, "state": fixture.state, "runtime": fixture.runtime,
                "stage": fixture.stage, "commands": fixture.commands,
            }
            recovery_args.update(changes)
            with self.subTest(entry=name), self.assertRaises(tool.Rejected):
                tool.StoppedV3Recovery(**recovery_args)
            self.assertEqual(fixture.env_path.read_bytes(), env)
            self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                                 for call in fixture.commands.log))
            self.assertFalse((fixture.state / tool.RECOVERY_RECORD).exists())

        env_cases = {
            "missing_key": env.replace(f"LOCATIONIQ_KEY={KEY}\n".encode(), b""),
            "duplicate_key": env + f"LOCATIONIQ_KEY={KEY}\n".encode(),
            "duplicate_flag": env + b"GEOCODER_ENABLED=true\n",
            "wrong_flag": env.replace(b"GEOCODER_ENABLED=true\n",
                                      b"GEOCODER_ENABLED=false\n"),
            "tuple_drift": env.replace(tool.RECOVERY_SOURCE.encode(), b"0" * 40),
        }
        for name, raw in env_cases.items():
            fixture = self.fixture(old_ports={})
            fixture.env_path.write_bytes(raw)
            result = fixture.recovery.execute()
            with self.subTest(environment=name):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["consumed"], "not_consumed")
                self.assertEqual(result["published"], "not_published")
                self.assertEqual(fixture.env_path.read_bytes(), raw)
                self.assertFalse((fixture.state / tool.RECOVERY_RECORD).exists())
                self.assertFalse(fixture.commands.stopped_ids)
                self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                                     for call in fixture.commands.log))

    def test_trust_receipt_snapshot_transaction_and_lock_rejections_do_not_mutate(self):
        mutations = ("uncommitted", "receipt_run_key", "receipt_tuple", "missing_receipt",
                     "missing_snapshot",
                     "snapshot_mismatch", "provider_transaction", "smtp_transaction",
                     "preexisting_record", "unsafe_record_symlink", "lock_contention",
                     "unsafe_record_directory", "env_mode", "env_symlink", "env_hardlink",
                     "env_owner", "unsafe_root", "unsafe_relative_path", "acl_rejected")
        for name in mutations:
            fixture = self.fixture(old_ports={})
            deployment = fixture.state / (tool.RECOVERY_RUN_KEY + "-final-deploy")
            original_env = fixture.env_bytes
            held_fd = -1
            try:
                if name == "uncommitted":
                    write(deployment / "terminal.json", b'{"schemaVersion":1,"outcome":"failed"}')
                elif name == "receipt_run_key":
                    write(deployment / "terminal.json", json.dumps({
                        "schemaVersion": 1, "outcome": "committed",
                        "runKey": "wrong-run"}).encode())
                elif name == "receipt_tuple":
                    write(deployment / "config.env.target",
                          fixture.env_bytes.replace(tool.RECOVERY_VERSION.encode(), b"9.9.9"))
                elif name == "missing_receipt":
                    (deployment / "config.env.target").unlink()
                elif name == "missing_snapshot":
                    (deployment / "config.base-compose.yml").unlink()
                elif name == "snapshot_mismatch":
                    write(deployment / "target-runtime.override.yml", b"changed snapshot\n")
                elif name in ("provider_transaction", "smtp_transaction"):
                    suffix = ".provider-transaction.current" if name.startswith("provider") \
                        else ".smtp-transaction.current"
                    write(fixture.state / suffix, b"pending")
                elif name == "preexisting_record":
                    write(fixture.state / tool.RECOVERY_RECORD, b"consumed")
                elif name == "unsafe_record_symlink":
                    (fixture.state / tool.RECOVERY_RECORD).symlink_to(fixture.env_path)
                elif name == "unsafe_record_directory":
                    (fixture.state / tool.RECOVERY_RECORD).mkdir(mode=0o700)
                elif name == "lock_contention":
                    held_fd = os.open(fixture.state / ".deploy.lock", os.O_RDONLY)
                    tool.fcntl.flock(held_fd, tool.fcntl.LOCK_EX | tool.fcntl.LOCK_NB)
                elif name == "env_mode":
                    os.chmod(fixture.env_path, 0o644)
                elif name == "env_symlink":
                    fixture.env_path.unlink()
                    fixture.env_path.symlink_to(fixture.home / "env-target")
                    write(fixture.home / "env-target", original_env)
                elif name == "env_hardlink":
                    fixture.env_path.unlink()
                    write(fixture.home / "hardlink-target", original_env)
                    os.link(fixture.home / "hardlink-target", fixture.env_path)
                elif name == "env_owner":
                    os.chown(fixture.env_path, 65534, 65534)
                elif name == "unsafe_root":
                    os.chmod(fixture.root, 0o777)
                elif name == "acl_rejected":
                    with patch.object(tool, "no_acl",
                                      side_effect=tool.Rejected("unsafe_acl")):
                        result = fixture.recovery.execute()
                    self.assertNotEqual(result["outcome"], "committed")
                    self.assertEqual(fixture.env_path.read_bytes(), original_env)
                    self.assertFalse((fixture.state / tool.RECOVERY_RECORD).exists())
                    continue
                if name == "unsafe_relative_path":
                    relative = tool.StoppedV3Recovery(
                        source=tool.RECOVERY_SOURCE, digest=tool.RECOVERY_DIGEST,
                        image_id=tool.RECOVERY_IMAGE_ID, version=tool.RECOVERY_VERSION,
                        run_key=tool.RECOVERY_RUN_KEY, tooling_sha="d" * 40,
                        run_id="123456", run_attempt="1", admission=fixture.admission,
                        root=fixture.root / ".." / fixture.root.name,
                        state=fixture.state, runtime=fixture.runtime,
                        stage=fixture.stage, commands=fixture.commands)
                    result = relative.execute()
                else:
                    result = fixture.recovery.execute()
                with self.subTest(trust=name):
                    self.assertNotEqual(result["outcome"], "committed")
                    self.assertNotEqual(result["consumed"], "consumed")
                    self.assertEqual(result["published"], "not_published")
                    self.assertFalse(fixture.commands.stopped_ids)
                    self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                                         for call in fixture.commands.log))
                    record_path = fixture.state / tool.RECOVERY_RECORD
                    if name == "preexisting_record":
                        self.assertEqual(record_path.read_bytes(), b"consumed")
                    elif name == "unsafe_record_symlink":
                        self.assertTrue(record_path.is_symlink())
                        self.assertEqual(record_path.resolve(), fixture.env_path)
                    elif name == "unsafe_record_directory":
                        self.assertTrue(record_path.is_dir())
                    else:
                        self.assertFalse(record_path.exists())
                    if name not in ("env_symlink", "env_hardlink", "env_owner"):
                        self.assertEqual(fixture.env_path.read_bytes(), original_env)
            finally:
                if held_fd >= 0:
                    os.close(held_fd)

    def test_changed_staged_tool_witness_rejects_before_consumption(self):
        fixture = self.fixture(old_ports={})
        original_candidate = fixture.recovery._write_candidate
        def mutate_after_admission():
            path = fixture.stage / "production-compose.sh"
            path.write_bytes(path.read_bytes() + b"\n# unreviewed drift\n")
            return original_candidate()
        with patch.object(fixture.recovery, "_write_candidate",
                          side_effect=mutate_after_admission):
            result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "rejected")
        self.assertEqual(result["consumed"], "not_consumed")
        self.assertEqual(result["published"], "not_published")
        self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
        self.assertFalse((fixture.state / tool.RECOVERY_RECORD).exists())
        self.assertFalse(fixture.commands.stopped_ids)
        self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture.commands.log))

    def test_receipt_and_snapshot_witness_drift_rejects_before_consumption(self):
        for label in ("terminal_receipt", "config_receipt", "active_compose",
                      "runtime_override"):
            fixture = self.fixture(old_ports={})
            deployment = fixture.state / (tool.RECOVERY_RUN_KEY + "-final-deploy")
            targets = {
                "terminal_receipt": deployment / "terminal.json",
                "config_receipt": deployment / "config.env.target",
                "active_compose": fixture.runtime / "active-compose.yml",
                "runtime_override": fixture.runtime / "active-runtime.override.yml",
            }
            target = targets[label]
            original = fixture.recovery._write_candidate
            def mutate_then_write(path=target, write_candidate=original):
                path.write_bytes(path.read_bytes() + b"\n# raced witness\n")
                return write_candidate()
            with patch.object(fixture.recovery, "_write_candidate",
                              side_effect=mutate_then_write):
                result = fixture.recovery.execute()
            with self.subTest(witness=label):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["consumed"], "not_consumed")
                self.assertEqual(result["published"], "not_published")
                self.assertFalse(fixture.commands.stopped_ids)
                self.assertFalse(any(isinstance(call[0], list)
                                     and call[0][:1] == ["bash"]
                                     for call in fixture.commands.log))

    def test_fresh_stopped_admission_id_created_state_and_enumeration_matrix(self):
        cases = {
            "missing_id": {"backend_ids_before": []},
            "wrong_id": {"backend_ids_before": ["b" * 64]},
            "ambiguous_ids": {"backend_ids_before": ["a" * 64, "b" * 64]},
            "wrong_created": {"old_mutation": lambda record:
                              record.update({"Created": "2026-12-01T22:29:00Z"})},
            "running": {"old_mutation": lambda record: record["State"].update({
                "Status": "running", "Running": True})},
            "paused": {"old_mutation": lambda record: record["State"].update({
                "Status": "paused", "Paused": True})},
            "restarting": {"old_mutation": lambda record: record["State"].update({
                "Status": "restarting", "Restarting": True})},
            "dead": {"old_mutation": lambda record: record["State"].update({"Dead": True})},
            "changed_between_checks": {"old_mutation": self._mutate_only_recheck(
                lambda record: record["State"].update({
                    "Status": "running", "Running": True}))},
            "wrong_project": {"old_mutation": lambda record: record["Config"]["Labels"].update({
                "com.docker.compose.project": "foreign"})},
            "oneoff": {"old_mutation": lambda record: record["Config"]["Labels"].update({
                "com.docker.compose.oneoff": "True"})},
        }
        for name, options in cases.items():
            fixture = self.fixture(old_ports={}, **options)
            result = fixture.recovery.execute()
            with self.subTest(admission=name):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["published"], "not_published")
                self.assertEqual(result["consumed"], "not_consumed")
                self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
                self.assertFalse(fixture.commands.stopped_ids)
                self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                                     for call in fixture.commands.log))

    def test_public_state_required_types_and_stopped_status_matrix(self):
        state_fields = ("Status", "Running", "Paused", "Restarting", "Dead", "OOMKilled", "Error")
        for field in state_fields:
            fixture = self.fixture(old_ports={}, old_mutation=lambda record, key=field:
                                   record["State"].pop(key))
            result = fixture.recovery.execute()
            with self.subTest(missing=field):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["published"], "not_published")
                self.assertFalse(fixture.commands.stopped_ids)
        for field, invalid_values in {
                "Status": (None, True, 1, []),
                "Running": (None, "false", 0, 1, []),
                "Paused": (None, "false", 0, 1, []),
                "Restarting": (None, "false", 0, 1, []),
                "Dead": (None, "false", 0, 1, []),
                "OOMKilled": (None, "false", 0, 1, []),
                "Error": (None, False, 1, [])}.items():
            for value in invalid_values:
                fixture = self.fixture(old_ports={}, old_mutation=lambda record, key=field, v=value:
                                       record["State"].update({key: v}))
                result = fixture.recovery.execute()
                with self.subTest(field=field, value=value):
                    self.assertEqual(result["outcome"], "rejected")
                    self.assertEqual(result["published"], "not_published")
        for status in ("removing", "created", "dead", "running", "paused", "restarting", "mystery"):
            fixture = self.fixture(old_ports={}, old_mutation=lambda record, value=status:
                                   record["State"].update({"Status": value}))
            result = fixture.recovery.execute()
            with self.subTest(status=status):
                self.assertEqual(result["outcome"], "rejected")
                self.assertFalse(fixture.commands.stopped_ids)
        for field in ("Running", "Paused", "Restarting", "Dead", "OOMKilled"):
            fixture = self.fixture(old_ports={}, old_mutation=lambda record, key=field:
                                   record["State"].update({key: True}))
            self.assertEqual(fixture.recovery.execute()["outcome"], "rejected", field)
        fixture = self.fixture(old_ports={})
        old, replacement, model, recovery = self.projections(fixture)
        self.assertEqual(old["id"], fixture.old_id)
        self.assertEqual(replacement["State"]["ExitCode"], 0)
        public_stopped = fixture.backend_record(stopped_ports={})
        public_stopped["State"]["ExitCode"] = 23
        self.assertEqual(tool._recovery_projection(
            public_stopped, stopped=True, model=recovery.model, image=recovery.image,
            config_hash=ON_HASH, flag="true", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory)["id"], fixture.old_id)

    def test_recovery_state_rejects_unexpected_internal_extension_everywhere(self):
        for value in (False, True, None, "false", 0):
            fixture = self.fixture(old_ports={}, old_mutation=lambda record, v=value:
                                   record["State"].update({"RemovalInProgress": v}))
            result = fixture.recovery.execute()
            with self.subTest(admission_value=value):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["published"], "not_published")
            fixture = self.fixture(old_ports={}, new_mutation=lambda record, v=value:
                                   record["State"].update({"RemovalInProgress": v}))
            result = fixture.recovery.execute()
            with self.subTest(acceptance_value=value):
                self.assertEqual(result["stop"], "unknown")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
        for value in (False, True, None, "false", 0):
            fixture = self.fixture(old_ports={})
            fixture.commands.fail_up_after_recreate = True
            fixture.commands.readback_mutation = lambda record, v=value: record["State"].update(
                {"RemovalInProgress": v})
            result = fixture.recovery.execute()
            with self.subTest(readback_value=value):
                self.assertEqual(result["stop"], "unknown")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
                stop_calls = [entry for entry in fixture.commands.log
                              if entry[0] == "failure_step"
                              and entry[1][:4] == ["docker", "stop", "--time", "10"]]
                self.assertEqual(len(stop_calls), 1)

    def test_recovery_state_rejects_missing_or_non_object_state(self):
        for state_value, delete in ((None, False), ([], False), ("missing", True)):
            fixture = self.fixture(old_ports={}, old_mutation=lambda record, value=state_value,
                                   remove=delete: record.pop("State") if remove else
                                   record.update({"State": value}))
            result = fixture.recovery.execute()
            with self.subTest(state=state_value, delete=delete):
                self.assertEqual(result["outcome"], "rejected")
                self.assertEqual(result["published"], "not_published")
                self.assertFalse(fixture.commands.stopped_ids)

    def test_running_public_state_requires_healthy_health_object(self):
        for mutation in (
                lambda state: state.pop("Health"),
                lambda state: state.update({"Health": None}),
                lambda state: state.update({"Health": []}),
                lambda state: state.update({"Health": {"Status": None}}),
                lambda state: state.update({"Health": {"Status": "unhealthy"}})):
            fixture = self.fixture(old_ports={}, new_mutation=lambda record, change=mutation:
                                   change(record["State"]))
            result = fixture.recovery.execute()
            self.assertEqual(result["outcome"], "manual_intervention_required")
            self.assertEqual(result["stop"], "verified_stopped")
            self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])

    def test_stopped_readback_requires_full_public_state_and_one_inspect(self):
        invalid_states = [
            (f"missing_{field}", lambda record, field=field: record["State"].pop(field))
            for field in ("Status", "Running", "Paused", "Restarting", "Dead", "OOMKilled", "Error")
        ] + [
            (f"{field}_{value!r}", lambda record, field=field, value=value:
             record["State"].update({field: value}))
            for field, value in (
                ("Status", "removing"), ("Status", "dead"), ("Status", "running"),
                ("Running", True), ("Running", 0), ("Paused", True),
                ("Restarting", True), ("Dead", True), ("OOMKilled", True),
                ("Error", "daemon error"), ("Error", None))
        ] + [
            ("missing_state", lambda record: record.pop("State")),
            ("null_state", lambda record: record.update({"State": None})),
            ("list_state", lambda record: record.update({"State": []})),
        ]
        for name, mutate in invalid_states:
            fixture = self.fixture(old_ports={})
            fixture.commands.fail_up_after_recreate = True
            fixture.commands.readback_mutation = mutate
            result = fixture.recovery.execute()
            with self.subTest(readback_case=name):
                self.assertEqual(result["stop"], "unknown")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
                stop_calls = [entry for entry in fixture.commands.log
                              if entry[0] == "failure_step"
                              and entry[1][:4] == ["docker", "stop", "--time", "10"]]
                inspect_calls = [entry for entry in fixture.commands.log
                                 if entry[0] == "failure_step"
                                 and entry[1][:2] == ["docker", "inspect"]]
                self.assertEqual(len(stop_calls), 1)
                self.assertEqual(inspect_calls[-1][1], ["docker", "inspect", fixture.new_id])
                self.assertEqual(sum(call[1] == ["docker", "inspect", fixture.new_id]
                                     for call in inspect_calls), 2)

    @staticmethod
    def _mutate_only_recheck(change):
        count = [0]
        def mutate(record):
            count[0] += 1
            if count[0] == 2:
                change(record)
        return mutate

    def test_successful_replay_is_consumed_and_cannot_publish_or_up_again(self):
        fixture = self.fixture(old_ports={})
        first = fixture.recovery.execute()
        self.assertEqual(first["outcome"], "committed")
        writes_before = fixture.env_path.read_bytes()
        up_count = len([call for call in fixture.commands.log
                        if isinstance(call[0], list) and call[0][:1] == ["bash"]
                        and call[0][2:] == WRAPPER])
        replay = tool.StoppedV3Recovery(
            source=tool.RECOVERY_SOURCE, digest=tool.RECOVERY_DIGEST,
            image_id=tool.RECOVERY_IMAGE_ID, version=tool.RECOVERY_VERSION,
            run_key=tool.RECOVERY_RUN_KEY, tooling_sha="d" * 40,
            run_id="123457", run_attempt="1", admission=fixture.admission,
            root=fixture.root, state=fixture.state, runtime=fixture.runtime,
            stage=fixture.stage, commands=fixture.commands)
        result = replay.execute()
        self.assertEqual(result["outcome"], "rejected")
        self.assertEqual(result["consumed"], "not_consumed")
        self.assertEqual(fixture.env_path.read_bytes(), writes_before)
        self.assertEqual(len([call for call in fixture.commands.log
                              if isinstance(call[0], list) and call[0][:1] == ["bash"]
                              and call[0][2:] == WRAPPER]), up_count)

    def test_stopped_live_ports_variants_accept_but_contradiction_rejects_prewrite(self):
        accepted = (None, {}, {"8080/tcp": None}, {"8080/tcp": []})
        for ports in accepted:
            fixture = self.fixture(old_ports=ports)
            try:
                # Exercise the complete stopped admission and mutation path, not only shape.
                self.assertEqual(fixture.recovery.execute()["outcome"], "committed")
            finally:
                fixture.close()
        fixture = self.fixture(old_ports={"8080/tcp": [
            {"HostIp": "0.0.0.0", "HostPort": "8080"}]})
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "rejected")
        self.assertEqual(result["published"], "not_published")
        self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
        self.assertFalse(fixture.commands.recreated)

    def test_replacement_drift_rejects_after_publication_and_keeps_off(self):
        fixture = self.fixture(old_ports={},
                               new_mutation=lambda record:
                               record["HostConfig"].update(Privileged=True))
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["published"], "published")
        self.assertEqual(fixture.env_path.read_bytes().splitlines()[-4], b"GEOCODER_ENABLED=false")
        self.assertEqual(len([call for call in fixture.commands.log
                              if isinstance(call[0], list) and call[0][:1] == ["bash"]
                              and call[0][2:] == WRAPPER]), 1)

    def test_table_driven_preserved_runtime_mutations_stop_only_owned_replacement(self):
        def mutate(path, value):
            def change(record):
                target = record
                for segment in path[:-1]:
                    target = target[segment]
                target[path[-1]] = value
            return change

        cases = {
            "host-readonly": mutate(("HostConfig", "ReadonlyRootfs"), False),
            "host-unknown-sentinel": mutate(
                ("HostConfig", "UnknownHostSentinel"), {"typed": "drift"}),
            "config-unknown-sentinel": mutate(
                ("Config", "UnknownConfigSentinel"), {"typed": "drift"}),
            "ordinary-label": mutate(("Config", "Labels", "custom.fixture"), "drift"),
            "port-binding": mutate(("HostConfig", "PortBindings"), {}),
            "mount-source": mutate(
                ("Mounts", 0, "Source"), "/other/uploads"),
            "network-id": mutate(
                ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "NetworkID"),
                "d" * 64),
            "endpoint-ipam": mutate(
                ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK,
                 "IPAMConfig"), {"IPv4Address": "172.20.0.8"}),
            "endpoint-links": mutate(
                ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Links"),
                ["foreign"]),
            "endpoint-driver-options": mutate(
                ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "DriverOpts"),
                {"custom": "value"}),
            "alias-dropped": mutate(
                ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Aliases"),
                ["meet-production-backend-1", "b" * 64, "b" * 12]),
            "legacy-network-field": mutate(
                ("NetworkSettings", "UnknownNetworkSetting"), None),
            "unrelated-env": mutate(
                ("Config", "Env"), ["GEOCODER_ENABLED=false", "LOCATIONIQ_KEY=other"]),
        }
        for name, mutation in cases.items():
            fixture = self.fixture(old_ports={}, new_mutation=mutation)
            result = fixture.recovery.execute()
            stop_commands = [call[0] for call in fixture.commands.log
                             if isinstance(call[0], list) and call[0][:4] ==
                             ["docker", "stop", "--time", "10"]]
            with self.subTest(case=name):
                self.assertEqual(result["outcome"], "manual_intervention_required")
                self.assertEqual(result["published"], "published")
                self.assertEqual(stop_commands, [
                    ["docker", "stop", "--time", "10", fixture.new_id]])
                self.assertEqual(result["stop"], "verified_stopped")
                self.assertIn(b"GEOCODER_ENABLED=false", fixture.env_path.read_bytes())
            fixture.close()

    def test_complete_inspect_projection_rejects_one_field_drift_and_normalizes_only_permitted_order(self):
        fixture = self.fixture(old_ports={})
        old, replacement, model, recovery = self.projections(fixture)
        baseline = tool._recovery_projection(
            replacement, stopped=False, model=model, image=recovery.image,
            config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory)
        permutations = copy.deepcopy(replacement)
        permutations["Config"]["Env"].reverse()
        permutations["Mounts"].reverse()
        endpoint = permutations["NetworkSettings"]["Networks"][tool.RECOVERY_NETWORK]
        endpoint["Aliases"].reverse()
        endpoint["DNSNames"].reverse()
        self.assertEqual(tool._recovery_projection(
            permutations, stopped=False, model=model, image=recovery.image,
            config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory), baseline)
        host_mutations = {
            "ReadonlyRootfs": False, "Init": False, "CapDrop": [],
            "SecurityOpt": [], "Tmpfs": {}, "Memory": 1,
            "RestartPolicy": {"Name": "always", "MaximumRetryCount": 0},
            "LogConfig": {"Type": "other", "Config": {}}, "PortBindings": {},
            "NetworkMode": "bridge", "Privileged": True, "PublishAllPorts": True,
            "CapAdd": ["ALL"], "Devices": ["/dev/null"], "DeviceRequests": [{"Count": 1}],
            "DeviceCgroupRules": ["c 1:3 rwm"], "Dns": ["8.8.8.8"],
            "DnsOptions": ["ndots:1"], "DnsSearch": ["invalid"],
            "ExtraHosts": ["host:127.0.0.1"], "GroupAdd": ["0"],
            "Links": ["foreign"], "VolumesFrom": ["foreign"],
            "Sysctls": {"net.ipv4.ip_forward": "1"}, "StorageOpt": {"size": "1G"},
            "PidMode": "host", "UTSMode": "host", "UsernsMode": "host",
            "IpcMode": "host", "UnknownHostSentinel": {"typed": "drift"},
        }
        cases = []
        for field, value in host_mutations.items():
            cases.append((f"HostConfig.{field}",
                          ("HostConfig", field), value))
        cases.extend((
            ("Config.ordinary-label", ("Config", "Labels", "custom.fixture"), "drift"),
            ("Config.unclassified-field", ("Config", "UnknownConfigSentinel", "typed"), "drift"),
            ("NetworkSettings.legacy-field",
             ("NetworkSettings", "UnknownNetworkSetting", "typed"), "drift"),
            ("endpoint.NetworkID",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "NetworkID"), "d" * 64),
            ("endpoint.IPAMConfig",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPAMConfig"),
             {"IPv4Address": "172.20.0.8"}),
            ("endpoint.Links",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Links"), ["foreign"]),
            ("endpoint.DriverOpts",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "DriverOpts"),
             {"foreign": "value"}),
            ("endpoint.unclassified-field",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK,
              "UnknownEndpointSentinel", "typed"), "drift"),
            ("mount.Source", ("Mounts", 0, "Source"), "/other/uploads"),
            ("mount.Driver", ("Mounts", 0, "Driver"), "foreign"),
            ("mount.Mode", ("Mounts", 0, "Mode"), "rw"),
            ("mount.Propagation", ("Mounts", 0, "Propagation"), "rshared"),
            ("tmpfs.read-only", ("Mounts", 1, "RW"), False),
            ("healthcheck.bool-retries", ("Config", "Healthcheck", "Retries"), True),
            ("configured-port", ("HostConfig", "PortBindings"), {}),
            ("runtime-port", ("NetworkSettings", "Ports"),
             {"8080/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}]}),
            ("custom-alias-dropped",
             ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Aliases"),
             ["meet-production-backend-1", fixture.new_id, fixture.new_id[:12]]),
        ))
        for name, path, value in cases:
            candidate = copy.deepcopy(replacement)
            target = candidate
            for segment in path[:-1]:
                target = target[segment]
            target[path[-1]] = value
            with self.subTest(field=name), self.assertRaises(tool.Rejected):
                projected = tool._recovery_projection(
                    candidate, stopped=False, model=model, image=recovery.image,
                    config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
                    port=recovery.port, memory=recovery.memory)
                recovery._compare_recovery(old, projected)

    def test_exhaustive_hostconfig_and_preserved_object_field_mutations(self):
        fixture = self.fixture(old_ports={})
        old, replacement, model, recovery = self.admitted_projection_pair(fixture)
        host_mutations = {
            "ReadonlyRootfs": False, "Init": False, "CapDrop": [],
            "SecurityOpt": [], "Tmpfs": {}, "Memory": 1,
            "RestartPolicy": {"Name": "always", "MaximumRetryCount": 0},
            "LogConfig": {"Type": "json-file", "Config": {}},
            "PortBindings": {}, "NetworkMode": "bridge",
            "Privileged": True, "PublishAllPorts": True, "CapAdd": ["ALL"],
            "Devices": ["/dev/null"], "DeviceRequests": [{"Count": -1}],
            "DeviceCgroupRules": ["c 1:3 rwm"], "Dns": ["8.8.8.8"],
            "DnsOptions": ["ndots:1"], "DnsSearch": ["invalid"],
            "ExtraHosts": ["host:127.0.0.1"], "GroupAdd": ["0"],
            "Links": ["foreign"], "VolumesFrom": ["foreign"],
            "Sysctls": {"net.ipv4.ip_forward": "1"}, "StorageOpt": {"size": "1G"},
            "PidMode": "host", "UTSMode": "host", "UsernsMode": "host",
            "IpcMode": "host", "UnknownHostSentinel": {"typed": "drift"},
        }
        cases = [(("HostConfig", name), value) for name, value in host_mutations.items()]
        cases.extend((
            (("Config", "UnknownConfigSentinel", "typed"), "different"),
            (("Config", "Labels", "custom.fixture"), "different"),
            (("NetworkSettings", "UnknownNetworkSetting", "typed"), "different"),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK,
              "UnknownEndpointSentinel", "typed"), "different"),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "NetworkID"), "d" * 64),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPAMConfig"),
             {"IPv4Address": "172.20.0.8"}),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Links"), ["foreign"]),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "DriverOpts"),
             {"foreign": "value"}),
            (("Mounts", 0, "Source"), "/other/uploads"),
            (("Mounts", 0, "Type"), "bind"),
            (("Mounts", 0, "Name"), "other"),
            (("Mounts", 0, "Destination"), "/different"),
            (("Mounts", 0, "Driver"), "foreign"),
            (("Mounts", 0, "Mode"), "rw"),
            (("Mounts", 0, "RW"), False),
            (("Mounts", 0, "Propagation"), "rshared"),
            (("NetworkSettings", "Ports"),
             {"8080/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8080"}]}),
            (("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Aliases"),
             ["meet-production-backend-1", fixture.new_id, fixture.new_id[:12]]),
        ))
        for path, value in cases:
            candidate = copy.deepcopy(replacement)
            target = candidate
            for segment in path[:-1]:
                target = target[segment]
            target[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(tool.Rejected):
                projected = tool._recovery_projection(
                    candidate, stopped=False, model=model, image=recovery.image,
                    config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
                    port=recovery.port, memory=recovery.memory)
                recovery._compare_recovery(old, projected)

    def test_stopped_ports_all_documented_variants_and_only_ports_are_optional(self):
        variants = (None, {}, {"8080/tcp": None}, {"8080/tcp": []},
                    {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]})
        for ports in variants:
            fixture = self.fixture(old_ports=ports)
            _old, _record, _model, _recovery = self.projections(fixture)
            fixture.close()
        fixture = self.fixture(old_ports={})
        old, replacement, model, recovery = self.projections(fixture)
        record = fixture.backend_record(stopped_ports={})
        for path in (("HostConfig", "ReadonlyRootfs"),
                     ("NetworkSettings", "SandboxID"),
                     ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "NetworkID")):
            candidate = copy.deepcopy(record)
            target = candidate
            for segment in path[:-1]:
                target = target[segment]
            target.pop(path[-1])
            with self.subTest(missing=path), self.assertRaises(tool.Rejected):
                tool._recovery_projection(
                    candidate, stopped=True, model=recovery.model, image=recovery.image,
                    config_hash=ON_HASH, flag="true", aliases=recovery.aliases,
                    port=recovery.port, memory=recovery.memory)
        candidate = copy.deepcopy(record)
        candidate["HostConfig"]["ReadonlyRootfs"] = None
        with self.assertRaises(tool.Rejected):
            tool._recovery_projection(
                candidate, stopped=True, model=recovery.model, image=recovery.image,
                config_hash=ON_HASH, flag="true", aliases=recovery.aliases,
                port=recovery.port, memory=recovery.memory)

    def test_permitted_generated_fields_and_custom_alias_are_individually_proved(self):
        fixture = self.fixture(old_ports={}, custom_aliases=("fixture-api",),
                               hostname="incident-backend")
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "committed")
        self.assertTrue(result["healthy"])

        no_replace = self.fixture(old_ports={}, new_mutation=lambda record:
                                  record["Config"]["Labels"].pop(
                                      "com.docker.compose.replace"))
        self.assertEqual(no_replace.recovery.execute()["outcome"], "committed")

    def test_required_paths_missing_null_and_missing_dns_drift_are_distinct(self):
        fixture = self.fixture(old_ports={})
        old, replacement, model, recovery = self.admitted_projection_pair(fixture)
        paths = (
            ("Config", "Env"), ("Config", "Labels"), ("Config", "Hostname"),
            ("State", "Status"), ("State", "Running"), ("HostConfig", "Init"),
            ("NetworkSettings", "Ports"), ("NetworkSettings", "Networks"),
            ("NetworkSettings", "SandboxID"), ("NetworkSettings", "SandboxKey"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "NetworkID"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPAMConfig"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Links"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "DriverOpts"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "EndpointID"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPAddress"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPPrefixLen"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "Gateway"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "MacAddress"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "GlobalIPv6Address"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "GlobalIPv6PrefixLen"),
            ("NetworkSettings", "Networks", tool.RECOVERY_NETWORK, "IPv6Gateway"),
        )
        for path in paths:
            for value, delete in ((None, False), ("missing", True)):
                if path[-1] in ("IPAMConfig", "Links", "DriverOpts") and not delete:
                    value = {}
                candidate = copy.deepcopy(replacement)
                target = candidate
                for segment in path[:-1]:
                    target = target[segment]
                if delete:
                    target.pop(path[-1])
                else:
                    target[path[-1]] = value
                with self.subTest(path=path, delete=delete), self.assertRaises(tool.Rejected):
                    projected = tool._recovery_projection(
                        candidate, stopped=False, model=model, image=recovery.image,
                        config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
                        port=recovery.port, memory=recovery.memory)
                    recovery._compare_recovery(old, projected)
        dns_missing = copy.deepcopy(replacement)
        del dns_missing["NetworkSettings"]["Networks"][tool.RECOVERY_NETWORK]["DNSNames"]
        projected = tool._recovery_projection(
            dns_missing, stopped=False, model=model, image=recovery.image,
            config_hash=OFF_HASH, flag="false", aliases=recovery.aliases,
            port=recovery.port, memory=recovery.memory)
        with self.assertRaises(tool.Rejected):
            recovery._compare_recovery(old, projected)

    def test_model_rejects_each_required_hardening_and_network_default_drift(self):
        fixture = self.fixture(old_ports={})
        base = fixture.model(fixture.env_path)
        cases = {
            "user": ("user", "0:0"), "read_only": ("read_only", False),
            "init": ("init", False), "cap_drop": ("cap_drop", []),
            "security_opt": ("security_opt", []), "tmpfs": ("tmpfs", []),
            "restart": ("restart", "always"), "mem_limit": ("mem_limit", "0"),
            "logging": ("logging", {"driver": "json-file", "options": {}}),
            "pull_policy": ("pull_policy", "always"),
            "network_mode": ("network_mode", "host"),
        }
        for name, (key, value) in cases.items():
            candidate = copy.deepcopy(base)
            candidate["services"]["backend"][key] = value
            with self.subTest(field=name), self.assertRaises(tool.Rejected):
                tool._recovery_model(candidate)
        networks = {
            "extra-network": {"default": {"name": tool.RECOVERY_NETWORK},
                              "extra": {"name": "other"}},
            "wrong-name": {"default": {"name": "other"}},
            "ipv6": {"default": {"name": tool.RECOVERY_NETWORK, "enable_ipv6": True}},
            "internal": {"default": {"name": tool.RECOVERY_NETWORK, "internal": True}},
            "ipam": {"default": {"name": tool.RECOVERY_NETWORK, "ipam": {"config": []}}},
            "driver-options": {"default": {"name": tool.RECOVERY_NETWORK,
                                           "driver_opts": {"com.docker.network.bridge.name": "br0"}}},
        }
        for name, value in networks.items():
            candidate = copy.deepcopy(base)
            candidate["networks"] = value
            with self.subTest(network=name), self.assertRaises(tool.Rejected):
                tool._recovery_model(candidate)

    def test_up_timeout_stops_only_lineage_proved_replacement_and_remains_unknown(self):
        fixture = self.fixture(old_ports={})
        fixture.commands.fail_up_after_recreate = True
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["failure_stage"], "up_completion_unknown")
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
        self.assertEqual(len([item for item in fixture.commands.log
                              if isinstance(item[0], list) and item[0][:4] ==
                              ["docker", "stop", "--time", "10"]]), 1)

    def test_unowned_or_missing_replacement_produces_zero_stops(self):
        bad_lineage = self.fixture(old_ports={}, new_mutation=lambda record:
                                   record["Config"]["Labels"].update({
                                       "com.docker.compose.replace": "d" * 64}))
        bad_lineage.commands.fail_up_after_recreate = True
        result = bad_lineage.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(bad_lineage.commands.stopped_ids, [])

        missing = self.fixture(old_ports={})
        missing.commands.no_backend_after_up = True
        missing.commands.fail_up_after_recreate = True
        result = missing.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(missing.commands.stopped_ids, [])

    def test_old_stopped_before_up_is_observed_without_stop(self):
        fixture = self.fixture(old_ports={})
        with patch.object(fixture.recovery, "_launch_up",
                          side_effect=tool.Rejected("up_not_started")):
            result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["published"], "published")
        self.assertEqual(result["stop"], "observed_stopped")
        self.assertEqual(fixture.commands.stopped_ids, [])
        self.assertFalse(any(isinstance(item[0], list) and item[0][:1] == ["bash"]
                             and item[0][2:] == WRAPPER for item in fixture.commands.log))

    def test_stop_reserve_boundary_timeout_and_readback_are_never_retried(self):
        reserve = self.fixture(old_ports={})
        reserve.commands.fail_up_after_recreate = True
        reserve.commands.advance_after_inspect = 8
        result = reserve.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(reserve.commands.stopped_ids, [])

        stop_timeout = self.fixture(old_ports={})
        stop_timeout.commands.fail_up_after_recreate = True
        stop_timeout.commands.stop_error = True
        result = stop_timeout.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(stop_timeout.commands.stopped_ids, [])
        self.assertEqual(len([item for item in stop_timeout.commands.log
                              if isinstance(item[0], list) and item[0][:4] ==
                              ["docker", "stop", "--time", "10"]]), 1)

        readback_timeout = self.fixture(old_ports={})
        readback_timeout.commands.fail_up_after_recreate = True
        readback_timeout.commands.inspect_error_after_stop = True
        result = readback_timeout.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(readback_timeout.commands.stopped_ids, [readback_timeout.new_id])
        self.assertEqual(len([item for item in readback_timeout.commands.log
                              if isinstance(item[0], list) and item[0][:4] ==
                              ["docker", "stop", "--time", "10"]]), 1)

    def test_candidate_write_and_fsync_fail_before_consumption_without_service_mutation(self):
        for fail_at in ("write", "fsync"):
            with self.subTest(fail_at=fail_at):
                fixture = self.fixture(old_ports={})
                recovery = fixture.recovery
                original_fsync = tool.os.fsync
                if fail_at == "write":
                    class FailedStream:
                        def __enter__(self):
                            return self
                        def __exit__(self, *args):
                            pass
                        def write(self, _):
                            raise OSError("injected candidate write failure")
                        def flush(self):
                            pass
                    with patch.object(tool.os, "fdopen", return_value=FailedStream()):
                        result = recovery.execute()
                else:
                    calls = 0
                    def fail_candidate_fsync(fd):
                        nonlocal calls
                        calls += 1
                        if calls == 1:
                            raise OSError("injected candidate fsync failure")
                        return original_fsync(fd)
                    with patch.object(tool.os, "fsync", side_effect=fail_candidate_fsync):
                        result = recovery.execute()
                self.assertEqual(result["consumed"], "not_consumed")
                self.assertEqual(result["published"], "not_published")
                self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
                self.assertFalse((fixture.state / tool.RECOVERY_RECORD).exists())
                self.assertFalse(fixture.commands.stopped_ids)
                self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                                     for call in fixture.commands.log))

    def test_consumed_record_write_and_fsync_failures_are_once_only_and_never_publish(self):
        for fail_at in ("record_write", "record_fsync"):
            with self.subTest(fail_at=fail_at):
                fixture = self.fixture(old_ports={})
                real_write, real_fsync = tool.os.write, tool.os.fsync
                if fail_at == "record_write":
                    fired = False
                    def fail_record_write(fd, data):
                        nonlocal fired
                        if not fired and os.fstat(fd).st_nlink == 1:
                            fired = True
                            raise OSError("injected consumed record write failure")
                        return real_write(fd, data)
                    patcher = patch.object(tool.os, "write", side_effect=fail_record_write)
                else:
                    calls = 0
                    def fail_record_fsync(fd):
                        nonlocal calls
                        calls += 1
                        if calls == 2:
                            raise OSError("injected consumed record fsync failure")
                        return real_fsync(fd)
                    patcher = patch.object(tool.os, "fsync", side_effect=fail_record_fsync)
                with patcher:
                    result = fixture.recovery.execute()
                self.assertIn(result["consumed"], ("unknown", "consumed"))
                self.assertNotEqual(result["published"], "published")
                self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
                self.assertTrue((fixture.state / tool.RECOVERY_RECORD).exists())
                self.assertFalse(fixture.commands.stopped_ids)
                self.assertEqual(sum(call[0] == "failure_step" for call in fixture.commands.log), 0)

    def test_rename_before_and_after_failure_classification_never_restores_on(self):
        fixture_before = self.fixture(old_ports={})
        original_replace = tool.os.replace
        def fail_before(*args, **kwargs):
            raise OSError("rename failed before publication")
        with patch.object(tool.os, "replace", side_effect=fail_before):
            before = fixture_before.recovery.execute()
        self.assertEqual(before["published"], "unknown")
        self.assertEqual(fixture_before.env_path.read_bytes(), fixture_before.env_bytes)
        self.assertTrue((fixture_before.state / tool.RECOVERY_RECORD).exists())
        self.assertFalse(fixture_before.commands.stopped_ids)
        self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture_before.commands.log))
        self.assertFalse(list(fixture_before.root.glob(".locationiq-recovery-*")))

        fixture_after = self.fixture(old_ports={})
        def fail_after(*args, **kwargs):
            original_replace(*args, **kwargs)
            raise OSError("rename bookkeeping uncertain")
        with patch.object(tool.os, "replace", side_effect=fail_after):
            after = fixture_after.recovery.execute()
        self.assertEqual(after["published"], "unknown")
        self.assertIn(b"GEOCODER_ENABLED=false", fixture_after.env_path.read_bytes())
        self.assertNotIn(b"GEOCODER_ENABLED=true", fixture_after.env_path.read_bytes())
        self.assertEqual(fixture_after.commands.stopped_ids, [])
        self.assertTrue((fixture_after.state / tool.RECOVERY_RECORD).exists())
        self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture_after.commands.log))

    def test_recovery_parent_directory_fsync_failure_keeps_off_and_retains_record(self):
        fixture = self.fixture(old_ports={})
        original_fsync = tool.os.fsync
        def fail_publication_parent(fd):
            if fixture.recovery.parent == fd:
                raise OSError("injected recovery parent-directory fsync failure")
            return original_fsync(fd)
        with patch.object(tool.os, "fsync", side_effect=fail_publication_parent):
            result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["consumed"], "consumed")
        self.assertEqual(result["published"], "unknown")
        self.assertEqual(result["stop"], "unknown")
        self.assertIn(b"GEOCODER_ENABLED=false", fixture.env_path.read_bytes())
        self.assertNotIn(b"GEOCODER_ENABLED=true", fixture.env_path.read_bytes())
        self.assertTrue((fixture.state / tool.RECOVERY_RECORD).exists())
        self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture.commands.log))
        self.assertEqual(fixture.commands.stopped_ids, [])

    def test_consumed_record_durable_then_pre_rename_failure_never_publishes_or_ups(self):
        fixture = self.fixture(old_ports={})
        def fail_before_rename(*_args, **_kwargs):
            raise OSError("injected crash boundary after durable consume")
        with patch.object(tool.os, "replace", side_effect=fail_before_rename):
            result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["consumed"], "consumed")
        self.assertEqual(result["published"], "unknown")
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(fixture.env_path.read_bytes(), fixture.env_bytes)
        self.assertTrue((fixture.state / tool.RECOVERY_RECORD).is_file())
        self.assertFalse(fixture.commands.stopped_ids)
        self.assertFalse(any(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture.commands.log))
    def test_failure_entry_reaps_before_prepublication_eligibility_guard(self):
        fixture = self.fixture(old_ports={})
        recovery = fixture.recovery
        deadline = fixture.commands.clock() + 30
        recovery._failure_stop(deadline)
        self.assertIn("reap_by", [entry[0] for entry in fixture.commands.log])
        self.assertFalse(any(entry[0] == "failure_step"
                             for entry in fixture.commands.log))

        unquiescent = self.fixture(old_ports={})
        recovery = unquiescent.recovery
        recovery.published_state = "unknown"
        recovery.consumed_state = "consumed"
        recovery.lock_held = True
        with patch.object(unquiescent.commands, "reap_by",
                          side_effect=tool.Rejected("child_not_quiescent")):
            recovery._failure_stop(unquiescent.commands.clock() + 30)
        self.assertEqual(recovery.stop, "unknown")
        self.assertFalse(any(entry[0] == "failure_step"
                             for entry in unquiescent.commands.log))

    def test_postpublication_rerender_preservation_and_cleanup_failures_are_injected(self):
        rerender_fixture = self.fixture(old_ports={})
        rerender_fixture.commands.post_render_hash_drift = True
        rerendered = rerender_fixture.recovery.execute()
        self.assertEqual(rerendered["failure_stage"], "published_render")
        self.assertEqual(rerender_fixture.commands.stopped_ids, [])

        preservation_fixture = self.fixture(old_ports={})
        preservation_fixture.commands.fixture.postgres_change_on_up = True
        preserved = preservation_fixture.recovery.execute()
        self.assertEqual(preserved["failure_stage"], "preservation")
        self.assertEqual(preservation_fixture.commands.stopped_ids, [preservation_fixture.new_id])

        cleanup_fixture = self.fixture(old_ports={})
        cleanup_fixture.staged_tool_change_on_up = True
        cleanup = cleanup_fixture.recovery.execute()
        self.assertEqual(cleanup["outcome"], "manual_intervention_required")
        self.assertEqual(cleanup_fixture.commands.stopped_ids, [cleanup_fixture.new_id])

    def test_ambiguous_enumeration_and_lost_lock_never_stop_replacement(self):
        ambiguous = self.fixture(old_ports={})
        ambiguous.commands.fail_up_after_recreate = True
        ambiguous.commands.extra_backend_ids = ["e" * 64]
        result = ambiguous.recovery.execute()
        self.assertNotEqual(result["outcome"], "committed")
        self.assertEqual(ambiguous.commands.stopped_ids, [])

        lost = self.fixture(old_ports={})
        lost.commands.fail_up_after_recreate = True
        recovery_fail = lost.recovery.fail
        def fail_after_lock_loss():
            lost.recovery.lock_held = False
            recovery_fail()
        with patch.object(lost.recovery, "fail", side_effect=fail_after_lock_loss):
            result = lost.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertNotEqual(result["outcome"], "committed")
        self.assertEqual(lost.commands.stopped_ids, [])

    def test_published_old_id_stop_is_exactly_once_only_when_running(self):
        fixture = self.fixture(old_ports={})
        recovery = fixture.recovery
        recovery._load_admission()
        recovery.lock_held = True
        recovery.published_state = "published"
        recovery.consumed_state = "consumed"
        fixture.commands.old_running = True
        recovery.fail()
        stops = [item[1] for item in fixture.commands.log
                 if item[0] == "failure_step"
                 and item[1][:4] == ["docker", "stop", "--time", "10"]]
        self.assertEqual(stops, [["docker", "stop", "--time", "10", fixture.old_id]])
        self.assertEqual(fixture.commands.stopped_ids, [fixture.old_id])
        self.assertEqual(recovery.stop, "verified_stopped")

    def test_exact_28_and_23_second_reserve_gates_and_whole_step_caps(self):
        at_28 = self.fixture(old_ports={})
        at_28.commands.fail_up_after_recreate = True
        at_28.commands.advance_after_reap = 2.0
        result = at_28.recovery.execute()
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertEqual(at_28.commands.stopped_ids, [at_28.new_id])
        steps = [entry for entry in at_28.commands.log if entry[0] == "failure_step"]
        self.assertEqual([(entry[2], entry[3]) for entry in steps],
                         [(2, 1), (3, 2), (20, 2), (2, 1)])
        self.assertEqual(sum(entry[0] == "reap_by" for entry in at_28.commands.log), 1)

        below_28 = self.fixture(old_ports={})
        below_28.commands.fail_up_after_recreate = True
        below_28.commands.advance_after_reap = 2.001
        result = below_28.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertFalse(any(entry[0] == "failure_step" for entry in below_28.commands.log))
        self.assertEqual(below_28.commands.stopped_ids, [])

        at_23 = self.fixture(old_ports={})
        at_23.commands.fail_up_after_recreate = True
        at_23.commands.old_only_after_up = True
        at_23.commands.old_running_after_up = True
        at_23.commands.advance_after_inspect = 7.0
        result = at_23.recovery.execute()
        self.assertEqual(
            result["stop"], "verified_stopped",
            [entry for entry in at_23.commands.log
             if entry[0] in ("reap_by", "failure_step")])
        self.assertEqual(at_23.commands.stopped_ids, [at_23.old_id])

        below_23 = self.fixture(old_ports={})
        below_23.commands.fail_up_after_recreate = True
        below_23.commands.advance_after_inspect = 7.001
        result = below_23.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(below_23.commands.stopped_ids, [])
        self.assertFalse(any(entry[0] == "failure_step" and
                             entry[1][:4] == ["docker", "stop", "--time", "10"]
                             for entry in below_23.commands.log))

    def test_already_stopped_target_uses_readback_reserve_below_stop_reserve(self):
        fixture = self.fixture(old_ports={})
        fixture.commands.fail_up_after_recreate = True
        fixture.commands.old_only_after_up = True
        fixture.commands.old_running_after_up = False
        fixture.commands.advance_after_inspect = 7.001

        result = fixture.recovery.execute()

        self.assertEqual(result["stop"], "observed_stopped")
        self.assertEqual(fixture.commands.stopped_ids, [])
        self.assertTrue(any(entry[0] == "failure_step" and
                            entry[1][:2] == ["docker", "inspect"]
                            for entry in fixture.commands.log))

    def test_failure_step_cap_includes_child_group_termination_and_reap(self):
        now = [50.0]
        commands = tool.RecoveryCommands(clock=lambda: now[0])
        commands.end = 100.0
        commands.phase_end = 100.0
        child = Mock(pid=1234)
        child.stdout = io.BytesIO(b"")
        child.stdin = io.BytesIO()
        calls = []

        def killpg(pid, sig):
            calls.append((pid, sig))
            if sig == 0:
                raise ProcessLookupError()

        def interrupted_step(arguments, *, cap, **kwargs):
            self.assertEqual(arguments, ["docker", "inspect", "a" * 64])
            self.assertEqual(cap, 18)
            commands.child = child
            now[0] = 51.0
            raise tool.Rejected("step_timeout")

        with patch.object(commands, "run", side_effect=interrupted_step), \
                patch.object(tool.os, "killpg", side_effect=killpg):
            with self.assertRaises(tool.Rejected):
                commands.failure_step(
                    ["docker", "inspect", "a" * 64], 20, cleanup_reserve=2)
        self.assertEqual(calls, [(1234, signal.SIGKILL), (1234, 0)])
        child.wait.assert_called_once_with(timeout=19.0)
        self.assertTrue(child.stdout.closed)
        self.assertTrue(child.stdin.closed)
        self.assertIsNone(commands.child)

    def test_each_failure_step_budget_reaps_child_within_its_total_cap(self):
        for total_cap, cleanup_reserve in ((2, 1), (3, 2), (20, 2), (2, 1)):
            with self.subTest(total_cap=total_cap, cleanup_reserve=cleanup_reserve):
                now = [50.0]
                commands = tool.RecoveryCommands(clock=lambda: now[0])
                commands.end = commands.phase_end = 100.0
                child = Mock(pid=4321)
                child.stdout = io.BytesIO()
                child.stdin = io.BytesIO()
                commands.child = child
                def fail_run(_arguments, *, cap, **_kwargs):
                    self.assertEqual(cap, total_cap - cleanup_reserve)
                    now[0] += 0.25
                    raise tool.Rejected("step_error")
                with patch.object(commands, "run", side_effect=fail_run), \
                        patch.object(tool.os, "killpg",
                                     side_effect=[None, ProcessLookupError()]):
                    with self.assertRaises(tool.Rejected):
                        commands.failure_step(
                            ["docker", "inspect", "a" * 64], total_cap,
                            cleanup_reserve=cleanup_reserve)
                child.wait.assert_called_once()
                self.assertLessEqual(now[0] - 50.0, total_cap)
                self.assertIsNone(commands.child)

    def test_ambiguous_up_old_only_and_empty_are_unknown_without_rescan(self):
        old_only = self.fixture(old_ports={})
        old_only.commands.fail_up_after_recreate = True
        old_only.commands.old_only_after_up = True
        old_only.commands.old_running_after_up = True
        result = old_only.recovery.execute()
        self.assertEqual(result["failure_stage"], "up_completion_unknown")
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["stop"], "verified_stopped")
        self.assertEqual(old_only.commands.stopped_ids, [old_only.old_id])
        self.assertEqual(sum(call[0] == "failure_step" and call[1][:2] == ["docker", "ps"]
                             for call in old_only.commands.log), 1)

        empty = self.fixture(old_ports={})
        empty.commands.fail_up_after_recreate = True
        empty.commands.no_backend_after_up = True
        result = empty.recovery.execute()
        self.assertEqual(result["failure_stage"], "up_completion_unknown")
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(empty.commands.stopped_ids, [])
        self.assertEqual(sum(call[0] == "failure_step" and call[1][:2] == ["docker", "ps"]
                             for call in empty.commands.log), 1)

    def test_late_daemon_completion_after_empty_discovery_is_unknown_without_rescan(self):
        fixture = self.fixture(old_ports={})
        fixture.commands.fail_up_after_recreate = True
        fixture.commands.late_backend_after_failure_discovery = True
        result = fixture.recovery.execute()
        self.assertEqual(result["outcome"], "manual_intervention_required")
        self.assertEqual(result["failure_stage"], "up_completion_unknown")
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(fixture.commands.stopped_ids, [])
        failure_discoveries = [call for call in fixture.commands.log
                               if call[0] == "failure_step"
                               and call[1][:2] == ["docker", "ps"]]
        self.assertEqual(len(failure_discoveries), 1)
        self.assertTrue(fixture.commands.late_backend_discovered)
        self.assertEqual(sum(isinstance(call[0], list) and call[0][:1] == ["bash"]
                             for call in fixture.commands.log), 1)

    def test_ambiguous_up_ownership_matrix_never_stops_unproved_candidate(self):
        cases = {
            "foreign_replace": lambda record:
                record["Config"]["Labels"].update({"com.docker.compose.replace": "d" * 64}),
            "missing_replace": lambda record:
                record["Config"]["Labels"].pop("com.docker.compose.replace"),
            "wrong_created": lambda record: record.update({"Created": "2026-12-01T00:00:00Z"}),
            "wrong_ancestry": lambda record:
                record["Config"]["Labels"].update({"com.docker.compose.project.working_dir": "/foreign"}),
        }
        for name, mutation in cases.items():
            fixture = self.fixture(old_ports={}, new_mutation=mutation)
            fixture.commands.fail_up_after_recreate = True
            result = fixture.recovery.execute()
            with self.subTest(case=name):
                self.assertEqual(result["stop"], "unknown")
                self.assertEqual(fixture.commands.stopped_ids, [])

        two = self.fixture(old_ports={})
        two.commands.fail_up_after_recreate = True
        two.commands.extra_backend_ids = ["e" * 64]
        result = two.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(two.commands.stopped_ids, [])

        inspect = self.fixture(old_ports={})
        inspect.commands.fail_up_after_recreate = True
        inspect.commands.inspect_replacement_error = True
        result = inspect.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(inspect.commands.stopped_ids, [])

    def test_recorded_owned_replacement_is_stopped_despite_acceptance_and_file_drift(self):
        cases = {
            "unhealthy": lambda record: record["State"]["Health"].update({"Status": "unhealthy"}),
            "wrong_off": lambda record: record["Config"]["Env"].append("GEOCODER_ENABLED=true"),
            "wrong_hash": lambda record: record["Config"]["Labels"].update({
                "com.docker.compose.config-hash": "0" * 64}),
        }
        for name, mutation in cases.items():
            fixture = self.fixture(old_ports={}, new_mutation=mutation)
            result = fixture.recovery.execute()
            with self.subTest(case=name):
                self.assertEqual(result["stop"], "verified_stopped")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])

        for name, options in (
                ("receipt", {"receipt_change_on_up": True}),
                ("snapshot", {"snapshot_change_on_up": True}),
                ("staged_wrapper", {"staged_tool_change_on_up": True})):
            fixture = self.fixture(old_ports={}, **options)
            result = fixture.recovery.execute()
            with self.subTest(file_drift=name):
                self.assertEqual(result["stop"], "verified_stopped")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
                stop_position = next(index for index, call in enumerate(fixture.commands.log)
                                     if call[0] == "failure_step"
                                     and call[1][:4] == ["docker", "stop", "--time", "10"])
                post_drift_renders = [call for call in fixture.commands.log[stop_position:]
                                      if isinstance(call[0], list)
                                      and call[0][:2] == ["docker", "compose"]]
                self.assertEqual(post_drift_renders, [])

    def test_recorded_identity_change_and_readback_mutation_never_retry_stop(self):
        changed = self.fixture(old_ports={})
        changed.commands.fail_up_after_recreate = True
        changed.commands.failure_replacement_mutation = lambda record: record.update({
            "Created": "2026-12-01T00:00:00Z"})
        # Successful validation records ownership; force a later failure by changing
        # the witnessed candidate file after up, then alter identity on fresh inspect.
        changed.commands.fail_up_after_recreate = False
        changed.staged_tool_change_on_up = True
        changed.commands.failure_replacement_mutation = lambda record: record.update({
            "Created": "2026-12-01T00:00:00Z"})
        result = changed.recovery.execute()
        self.assertEqual(result["stop"], "unknown")
        self.assertEqual(changed.commands.stopped_ids, [])

        for name, mutation in (
                ("wrong_id", lambda record: record.update({"Id": "f" * 64})),
                ("dead", lambda record: record["State"].update({"Dead": True}))):
            fixture = self.fixture(old_ports={})
            fixture.commands.fail_up_after_recreate = True
            fixture.commands.readback_mutation = mutation
            result = fixture.recovery.execute()
            with self.subTest(readback=name):
                self.assertEqual(result["stop"], "unknown")
                self.assertEqual(fixture.commands.stopped_ids, [fixture.new_id])
                self.assertEqual(sum(call[0] == "failure_step" and
                                     call[1][:4] == ["docker", "stop", "--time", "10"]
                                     for call in fixture.commands.log), 1)

    def test_main_never_prints_exception_or_key_material(self):
        import contextlib
        output = io.StringIO()
        fake = Mock(published=False)
        fake.commands.remaining.return_value = 270
        fake.execute.side_effect = tool.Rejected(KEY)
        with patch.object(tool.sys, "argv", ["helper", *APPROVED.__dict__.values()]), \
                patch.object(tool, "Activation", return_value=fake), \
                contextlib.redirect_stdout(output):
            self.assertEqual(tool.main(), 1)
        self.assertNotIn(KEY, output.getvalue())
        self.assertEqual(json.loads(output.getvalue()),
                         {"outcome": "rejected", "published": False, "stop": "not_attempted"})


if __name__ == "__main__":
    if os.geteuid() != 0:
        raise SystemExit("Linux/root isolated fixtures required.")
    unittest.main()
