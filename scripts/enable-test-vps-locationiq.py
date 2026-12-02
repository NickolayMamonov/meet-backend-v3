#!/usr/bin/env python3
"""One exact-image OFF->ON activation. No credential transfer or HTTP probes."""

import sys

sys.dont_write_bytecode = True

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import selectors
import signal
import stat
import subprocess
import tempfile
import time

from test_vps_file_trust import Rejected, directory, identity, no_acl, private_file

SPEC = importlib.util.spec_from_file_location(
    "locationiq_off", Path(__file__).with_name("configure-test-vps-locationiq.py"))
off = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(off)

ROOT = Path("/opt/meet-backend")
STATE = Path("/var/lib/meet-test-vps-deploy")
RUNTIME = Path("/var/lib/meet-production")
IMAGE = "ghcr.io/nickolaymamonov/meet-backend-v3"
SOURCE = "https://github.com/NickolayMamonov/meet-backend-v3"
LIMIT = 1_048_576
SIGNALS = {signal.SIGALRM, signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
CHILD_ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
             "LC_ALL": "C", "HOME": "/root", "PYTHONDONTWRITEBYTECODE": "1",
             # Override persisted currentContext for inspections and the wrapper.
             "DOCKER_HOST": "unix:///var/run/docker.sock"}


@dataclass(frozen=True)
class Approved:
    source: str
    digest: str
    image_id: str
    version: str
    run_key: str

    def __post_init__(self):
        patterns = (r"[0-9a-f]{40}", r"sha256:[0-9a-f]{64}", r"sha256:[0-9a-f]{64}",
                    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)",
                    r"[1-9][0-9]*-[1-9][0-9]*")
        values = (self.source, self.digest, self.image_id, self.version, self.run_key)
        if any(len(value) > 128 or not re.fullmatch(pattern, value)
               for pattern, value in zip(patterns, values)):
            raise Rejected("invalid_approved_tuple")

    @property
    def image(self):
        return IMAGE + "@" + self.digest


class Commands:
    """One absolute budget and a tracked process group, including inspections."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.end = clock() + 300
        self.phase_end = self.end - 30
        self.stopping = False
        self.child = None

    def remaining(self, cap):
        remaining = min(cap, self.phase_end - self.clock())
        if remaining <= 0:
            raise Rejected("phase_deadline")
        return remaining

    def begin_stop(self):
        if not self.stopping:
            self.stopping = True
            self.phase_end = min(self.end, self.clock() + 30)

    def reap(self):
        if self.child is None:
            return
        child = self.child
        # The CLI leader may already have exited while descendants hold pipes.
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=self.remaining(5))
        while True:
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                break
            if self.remaining(0.05) <= 0:
                raise Rejected("child_group_unresolved")
            time.sleep(min(0.01, self.remaining(0.01)))
        child.stdout.close()
        if child.stdin is not None and not child.stdin.closed:
            child.stdin.close()
        self.child = None

    def run(self, arguments, cap=10, stdin=None, extra_env=None, before_start=None):
        if stdin is not None and len(stdin) > LIMIT:
            raise Rejected("command_input_budget")
        end = self.clock() + self.remaining(cap)
        environment = dict(CHILD_ENV)
        if extra_env:
            environment.update(extra_env)
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            if before_start is not None:
                before_start()
            child = subprocess.Popen(arguments, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     env=environment, start_new_session=True)
            self.child = child
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        output = bytearray()
        try:
            input_offset = 0
            stdout_eof = False
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                if stdin:
                    # Pump both pipes: Compose may emit its model before reading stdin.
                    os.set_blocking(child.stdin.fileno(), False)
                    selector.register(child.stdin, selectors.EVENT_WRITE)
                elif child.stdin is not None:
                    child.stdin.close()
                while not stdout_eof or (stdin and input_offset < len(stdin)):
                    remaining = min(end, self.phase_end) - self.clock()
                    events = selector.select(remaining) if remaining > 0 else ()
                    if not events:
                        raise Rejected("command_deadline")
                    for key, _ in events:
                        if key.fileobj is child.stdout:
                            chunk = os.read(child.stdout.fileno(),
                                            min(65536, LIMIT + 1 - len(output)))
                            if not chunk:
                                selector.unregister(child.stdout)
                                stdout_eof = True
                            else:
                                output.extend(chunk)
                                if len(output) > LIMIT:
                                    raise Rejected("command_budget")
                        else:
                            try:
                                written = os.write(child.stdin.fileno(),
                                                   stdin[input_offset:input_offset + 65536])
                            except BlockingIOError:
                                continue
                            if written == 0:
                                raise Rejected("command_stdin_closed")
                            input_offset += written
                            if input_offset == len(stdin):
                                selector.unregister(child.stdin)
                                child.stdin.close()
                if child.wait(timeout=min(self.remaining(cap), max(0.001, end - self.clock()))) != 0:
                    raise Rejected("command_failed")
            # Refuse lingering descendants even after a successful leader.
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                child.stdout.close()
                self.child = None
            else:
                raise Rejected("child_group_unresolved")
            return bytes(output)
        except BaseException:
            # Caller enters the single stop phase before terminating this group.
            raise


def decode(raw):
    return json.loads(raw, object_pairs_hook=off.unique_object)


def environment(items):
    result = {}
    for item in items:
        name, value = item.split("=", 1)
        if name in result or off.ambiguous(name, value):
            raise Rejected("ambiguous_environment")
        result[name] = value
    return result


def env_file(raw):
    if not raw.endswith(b"\n") or b"$" in raw or b"\0" in raw:
        raise Rejected("invalid_environment")
    entries = []
    for line in raw.decode("utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", line):
            raise Rejected("noncanonical_environment")
        entries.append(line)
    return environment(entries)


def release_fields(raw):
    result = {}
    for line in raw.decode("utf-8").splitlines():
        match = re.fullmatch(r"(BACKEND_IMAGE|BACKEND_REVISION|BACKEND_VERSION)=(.*)", line)
        if match:
            name, value = match.groups()
            if name in result:
                raise Rejected("duplicate_release_field")
            result[name] = value
    return result


def one_record(raw):
    records = decode(raw)
    if not isinstance(records, list) or len(records) != 1:
        raise Rejected("unexpected_inspection")
    return records[0]


def _object(value, code):
    if type(value) is not dict:
        raise Rejected(code)
    return value


def _list(value, code):
    if type(value) is not list:
        raise Rejected(code)
    return value


def _string(value, code, *, nonempty=False):
    if not isinstance(value, str) or (nonempty and not value):
        raise Rejected(code)
    return value


def _path(mapping, key, code):
    mapping = _object(mapping, code)
    if key not in mapping:
        raise Rejected(code)
    return mapping[key]


def _duration_ns(value):
    if isinstance(value, bool):
        raise Rejected("unsupported_healthcheck")
    if isinstance(value, int):
        if value <= 0:
            raise Rejected("unsupported_healthcheck")
        return value
    if not isinstance(value, str):
        raise Rejected("unsupported_healthcheck")
    units = {"ns": 1, "us": 1_000, "µs": 1_000, "ms": 1_000_000,
             "s": 1_000_000_000, "m": 60_000_000_000,
             "h": 3_600_000_000_000}
    position = 0
    total = 0
    for match in re.finditer(r"([1-9][0-9]*)(ns|us|µs|ms|s|m|h)", value):
        if match.start() != position:
            raise Rejected("unsupported_healthcheck")
        total += int(match[1]) * units[match[2]]
        position = match.end()
    if position != len(value) or total <= 0:
        raise Rejected("unsupported_healthcheck")
    return total


def _memory_bytes(value):
    if isinstance(value, bool):
        raise Rejected("unsupported_memory")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        match = re.fullmatch(r"(0|[1-9][0-9]*)([bBkKmMgG]?)", value)
        if not match:
            raise Rejected("unsupported_memory")
        scale = {"": 1, "b": 1, "k": 1024, "m": 1024 ** 2,
                 "g": 1024 ** 3}[match[2].lower()]
        result = int(match[1]) * scale
    else:
        raise Rejected("unsupported_memory")
    if result <= 0:
        raise Rejected("unsupported_memory")
    return result


def _duration_model(model, key, docker_key, result):
    if key in model:
        result[docker_key] = _duration_ns(model[key])


def _expected_healthcheck(service, image_config):
    if "healthcheck" not in service:
        inherited = image_config.get("Healthcheck")
        if inherited is None:
            raise Rejected("missing_image_healthcheck")
        return copy.deepcopy(inherited)
    model = _object(service["healthcheck"], "unsupported_healthcheck")
    if model.get("disable", False) is True:
        raise Rejected("unsupported_healthcheck")
    test = _list(_path(model, "test", "unsupported_healthcheck"),
                 "unsupported_healthcheck")
    if not test or any(not isinstance(item, str) for item in test):
        raise Rejected("unsupported_healthcheck")
    result = {"Test": test}
    for key, docker_key in (("interval", "Interval"), ("timeout", "Timeout"),
                            ("start_period", "StartPeriod"),
                            ("start_interval", "StartInterval")):
        _duration_model(model, key, docker_key, result)
    if "retries" in model:
        if type(model["retries"]) is not int or model["retries"] < 0:
            raise Rejected("unsupported_healthcheck")
        result["Retries"] = model["retries"]
    if "start_interval" not in model and "StartInterval" in image_config.get("Healthcheck", {}):
        result["StartInterval"] = image_config["Healthcheck"]["StartInterval"]
    return result


def _network_aliases(value, code):
    aliases = _list(value, code)
    if any(not isinstance(item, str) or not item for item in aliases) or len(set(aliases)) != len(aliases):
        raise Rejected(code)
    return aliases


def _single_ports(service):
    ports = _list(service.get("ports", []), "unsupported_ports")
    if len(ports) != 1:
        raise Rejected("unsupported_ports")
    port = _object(ports[0], "unsupported_ports")
    if set(port) - {"target", "published", "host_ip", "protocol", "mode", "name",
                    "app_protocol"}:
        raise Rejected("unsupported_ports")
    target, published = port.get("target"), port.get("published")
    host_ip, protocol = port.get("host_ip"), port.get("protocol", "tcp")
    mode = port.get("mode", "ingress")
    if (target != 8080 or isinstance(target, bool)
            or not isinstance(published, (str, int)) or isinstance(published, bool)
            or not re.fullmatch(r"[1-9][0-9]{0,4}", str(published))
            or int(published) > 65535 or host_ip != "127.0.0.1"
            or protocol != "tcp" or mode != "ingress"
            or port.get("app_protocol") not in (None, "http")):
        raise Rejected("unsupported_ports")
    return str(published)


def _model_volumes(service, model):
    volumes = _list(service.get("volumes", []), "unsupported_mounts")
    if len(volumes) != 1:
        raise Rejected("unsupported_mounts")
    volume = _object(volumes[0], "unsupported_mounts")
    if set(volume) - {"type", "source", "target", "read_only", "bind", "volume"}:
        raise Rejected("unsupported_mounts")
    if (volume.get("type") != "volume" or volume.get("source") not in model.get("volumes", {})
            or volume.get("target") != "/data/uploads" or volume.get("read_only", False) is not False):
        raise Rejected("unsupported_mounts")
    declaration = _object(model["volumes"][volume["source"]], "unsupported_mounts")
    if declaration.get("name") != "meet-production_uploads_data":
        raise Rejected("unsupported_mounts")


def _validate_recovery_model(model):
    model = _object(model, "invalid_recovery_model")
    if model.get("name") != "meet-production":
        raise Rejected("invalid_recovery_model")
    services = _object(model.get("services"), "invalid_recovery_model")
    service = _object(services.get("backend"), "invalid_recovery_model")
    if set(services) != {"backend", "postgres"}:
        raise Rejected("unsupported_project_services")
    allowed = {
        "image", "pull_policy", "build", "environment", "env_file", "depends_on",
        "ports", "volumes", "user", "tmpfs", "read_only", "init", "cap_drop",
        "security_opt", "healthcheck", "stop_grace_period", "mem_limit", "restart",
        "logging", "hostname", "container_name", "expose", "networks",
    }
    if set(service) - allowed:
        raise Rejected("unsupported_backend_model")
    if service.get("pull_policy") != "never":
        raise Rejected("invalid_backend_pull_policy")
    if service.get("build") not in (None, {}):
        raise Rejected("unsupported_backend_build")
    if service.get("depends_on") not in (None, {}, {"postgres": {"condition": "service_healthy"}}):
        raise Rejected("unsupported_backend_dependencies")
    if service.get("user") != "10001:10001":
        raise Rejected("invalid_backend_user")
    if service.get("read_only") is not True or service.get("init") is not True:
        raise Rejected("invalid_backend_hardening")
    if service.get("cap_drop") != ["ALL"] or service.get("security_opt") != ["no-new-privileges:true"]:
        raise Rejected("invalid_backend_hardening")
    tmpfs = service.get("tmpfs")
    if tmpfs not in (["/tmp"], {"/tmp": ""}, {"/tmp": {}}):
        raise Rejected("invalid_backend_tmpfs")
    if service.get("restart") != "unless-stopped":
        raise Rejected("invalid_backend_restart")
    if _memory_bytes(service.get("mem_limit")) <= 0:
        raise Rejected("invalid_backend_memory")
    logging = _object(service.get("logging"), "invalid_backend_logging")
    if logging.get("driver") != "local" or not isinstance(logging.get("options"), dict):
        raise Rejected("invalid_backend_logging")
    if any(not isinstance(k, str) or not isinstance(v, str) for k, v in logging["options"].items()):
        raise Rejected("invalid_backend_logging")
    if "network_mode" in service:
        raise Rejected("unsupported_network_mode")
    unsupported_nondefault = {
        "privileged": False, "publish_all_ports": False, "cap_add": [],
        "devices": [], "device_cgroup_rules": [], "dns": [], "dns_opt": [],
        "dns_search": [], "extra_hosts": [], "group_add": [], "links": [],
        "volumes_from": [], "sysctls": {}, "storage_opt": {}, "pid": "",
        "uts": "", "userns_mode": "", "ipc": "private",
    }
    for key, default in unsupported_nondefault.items():
        if key in service and service[key] != default:
            raise Rejected("unsupported_backend_" + key)
    if "container_name" in service and (not isinstance(service["container_name"], str)
                                         or not service["container_name"]):
        raise Rejected("unsupported_container_name")
    if "hostname" in service and (not isinstance(service["hostname"], str)
                                   or not service["hostname"]):
        raise Rejected("unsupported_hostname")
    networks = _object(model.get("networks"), "unsupported_networks")
    if set(networks) != {"default"}:
        raise Rejected("unsupported_networks")
    default_network = _object(networks["default"], "unsupported_networks")
    if (default_network.get("name") != RECOVERY_NETWORK
            or default_network.get("driver") not in (None, "bridge")
            or default_network.get("enable_ipv6") not in (None, False)
            or default_network.get("external") not in (None, False)
            or default_network.get("internal") not in (None, False)
            or default_network.get("driver_opts") not in (None, {})
            or default_network.get("ipam") not in (None, {})):
        raise Rejected("unsupported_networks")
    if set(default_network) - {"name", "driver", "enable_ipv6", "external", "internal",
                               "driver_opts", "ipam", "labels", "attachable"}:
        raise Rejected("unsupported_networks")
    if default_network.get("attachable") not in (None, False):
        raise Rejected("unsupported_networks")
    _model_volumes(service, model)
    aliases = []
    configured_networks = service.get("networks")
    if configured_networks is not None:
        configured_networks = _object(configured_networks, "unsupported_service_networks")
        if set(configured_networks) != {"default"}:
            raise Rejected("unsupported_service_networks")
        options = configured_networks["default"]
        if options is None:
            options = {}
        options = _object(options, "unsupported_service_networks")
        if set(options) - {"aliases"}:
            raise Rejected("unsupported_service_networks")
        aliases = _network_aliases(options.get("aliases", []), "invalid_network_aliases")
    if (len(set(aliases)) != len(aliases)
            or any(item in {"backend"} for item in aliases)):
        raise Rejected("invalid_network_aliases")
    if any(item == item[:12] or re.fullmatch(r"[0-9a-f]{64}", item) for item in aliases):
        raise Rejected("invalid_network_aliases")
    expose = _list(service.get("expose", []), "unsupported_expose")
    if any(not isinstance(item, str) or item not in ("8080", "8080/tcp") for item in expose):
        raise Rejected("unsupported_expose")
    return service, default_network, aliases


def _expected_environment(image_config, service):
    expected = environment(_list(image_config.get("Env", []), "invalid_image_environment"))
    overrides = _object(service.get("environment"), "invalid_backend_environment")
    for name, value in overrides.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise Rejected("invalid_backend_environment")
        if name in expected:
            expected[name] = value
        else:
            expected[name] = value
    if any(off.ambiguous(name, value) for name, value in expected.items()):
        raise Rejected("ambiguous_backend_environment")
    return expected


def _labels_without_dynamic(record):
    labels = _object(_path(_path(record, "Config", "invalid_config"), "Labels", "invalid_labels"),
                     "invalid_labels")
    copied = dict(labels)
    copied.pop("com.docker.compose.config-hash", None)
    copied.pop("com.docker.compose.replace", None)
    return copied


def _valid_ipv4(value):
    if not isinstance(value, str) or not value:
        return False
    pieces = value.split(".")
    return len(pieces) == 4 and all(
        re.fullmatch(r"0|[1-9][0-9]{0,2}", part) and int(part) <= 255 for part in pieces)


def _valid_mac(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", value):
        return False
    return int(value[:2], 16) & 1 == 0


class Activation:
    def __init__(self, approved, *, root=ROOT, state=STATE, runtime=RUNTIME,
                 stage=None, commands=None):
        self.approved = approved
        self.root, self.state, self.runtime = root, state, runtime
        self.stage = stage or Path(__file__).resolve().parent
        self.commands = commands or Commands()
        self.witnesses = {}
        self.temporary = None
        self.published = False
        self.failed = False
        self.committed = False
        self.cleanup_failed = False
        self.parent = -1
        self.stop = "not_attempted"

    def read(self, path, *, tool=False):
        parent = directory(path.parent)
        try:
            if tool:
                fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
                try:
                    info = os.fstat(fd)
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_gid != 0
                            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) & 0o022):
                        raise Rejected("unsafe_tool")
                    no_acl(fd)
                    data = os.read(fd, LIMIT + 1)
                    if len(data) > LIMIT or identity(info) != identity(os.fstat(fd)):
                        raise Rejected("tool_changed")
                finally:
                    os.close(fd)
            else:
                fd, data, info = private_file(parent, path.name)
                os.close(fd)
            return data, identity(info)
        finally:
            os.close(parent)

    def remember(self, path, *, tool=False):
        value = self.read(path, tool=tool)
        self.witnesses[path] = (value, tool)
        return value[0]

    def unchanged(self):
        self.commands.remaining(10)
        for path, (value, tool) in self.witnesses.items():
            if self.read(path, tool=tool) != value:
                raise Rejected("admission_changed")

    def compose(self, env_path, arguments, candidate=False):
        base = ["docker", "compose", "-p", "meet-production", "--project-directory", str(self.root),
                "--env-file", str(env_path), "-f", str(self.runtime / "active-compose.yml"),
                "-f", str(self.runtime / "active-runtime.override.yml")]
        stdin = None
        if candidate:
            # --env-file affects interpolation, not service env_file. Append a
            # render-only candidate env file; never pass this override to up/stop.
            base += ["-f", "-"]
            stdin = json.dumps({"services": {"backend": {"env_file": [str(env_path)]}}}).encode()
        return self.commands.run(base + arguments, stdin=stdin)

    def hash_model(self, model):
        rendered = json.dumps(model, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if len(rendered) > LIMIT:
            raise Rejected("render_input_budget")
        raw_hash = self.commands.run([
            "docker", "compose", "-p", "meet-production", "--project-directory", str(self.root),
            "-f", "-", "config", "--hash", "backend"], stdin=rendered).decode().strip()
        match = re.fullmatch(r"backend ([0-9a-f]{64})", raw_hash)
        if not match:
            raise Rejected("invalid_render")
        return match[1]

    def render(self, env_path, candidate=False):
        model = decode(self.compose(env_path, ["config", "--format", "json"], candidate))
        if (model.get("name") != "meet-production"
                or model["services"]["backend"]["image"] != self.approved.image):
            raise Rejected("invalid_render")
        return model, self.hash_model(model)

    def wrapper(self, arguments, cap):
        return self.commands.run(["bash", str(self.stage / "production-compose.sh"), *arguments],
                                 cap=cap, extra_env={"PRODUCTION_ROOT": str(self.root),
                                                   "PRODUCTION_STATE_DIR": str(self.runtime)})

    def backend(self, flag, model, config_hash, image):
        ids = self.commands.run(["docker", "ps", "--no-trunc", "-q", "--filter",
                                 "label=com.docker.compose.service=backend"]).splitlines()
        if len(ids) != 1 or not re.fullmatch(rb"[0-9a-f]{64}", ids[0]):
            raise Rejected("single_backend_required")
        record = one_record(self.commands.run(["docker", "inspect", ids[0].decode()]))
        config, host = record["Config"], record["HostConfig"]
        labels = config["Labels"]
        expected_env = environment(image["Config"]["Env"])
        expected_env.update(model["services"]["backend"]["environment"])
        actual_env = environment(config["Env"])
        if (record["Id"] != ids[0].decode() or record["Image"] != self.approved.image_id
                or config["Image"] != self.approved.image or config["User"] != "10001:10001"
                or config["Entrypoint"] != ["java", "-jar", "app.jar"]
                or config.get("Cmd") not in (None, [])
                or labels.get("com.docker.compose.project") != "meet-production"
                or labels.get("com.docker.compose.service") != "backend"
                or labels.get("com.docker.compose.config-hash") != config_hash
                or record["State"]["Running"] is not True
                or record["State"]["Health"]["Status"] != "healthy"
                or actual_env != expected_env or actual_env.get("GEOCODER_ENABLED") != flag
                or actual_env.get("LOCATIONIQ_KEY") != self.key
                or host["ReadonlyRootfs"] is not True
                or host["RestartPolicy"]["Name"] != "unless-stopped"
                or host["LogConfig"]["Type"] != "local" or host["Memory"] <= 0
                or "ALL" not in host["CapDrop"]
                or "no-new-privileges:true" not in host["SecurityOpt"] or "/tmp" not in host["Tmpfs"]
                or labels.get("org.opencontainers.image.revision") != self.approved.source
                or labels.get("org.opencontainers.image.version") != self.approved.version
                or labels.get("org.opencontainers.image.source") != SOURCE):
            raise Rejected("runtime_contract")
        ports = record["NetworkSettings"]["Ports"]
        bindings = ports.get("8080/tcp", [])
        if (len(bindings) != 1 or bindings[0]["HostIp"] != "127.0.0.1"
                or not re.fullmatch(r"[1-9][0-9]{0,4}", bindings[0]["HostPort"])
                or int(bindings[0]["HostPort"]) > 65535
                or any(value for name, value in ports.items() if name != "8080/tcp")):
            raise Rejected("runtime_ports")
        uploads = [mount for mount in record["Mounts"] if mount["Destination"] == "/data/uploads"]
        if (len(uploads) != 1 or uploads[0].get("Type") != "volume"
                or uploads[0].get("Name") != "meet-production_uploads_data"):
            raise Rejected("runtime_mounts")
        return record

    def fingerprint(self, record):
        # Only container identity/start/config hash and the enable flag may change.
        config = copy.deepcopy(record["Config"])
        config["Env"] = sorted(item for item in config["Env"]
                               if not item.startswith("GEOCODER_ENABLED="))
        config["Labels"].pop("com.docker.compose.config-hash", None)
        # Compose may record which container this recreation replaced.
        config["Labels"].pop("com.docker.compose.replace", None)
        config.pop("Hostname", None)
        return (config, record["HostConfig"], record["Mounts"],
                record["NetworkSettings"]["Ports"])

    def postgres(self):
        ids = self.commands.run(["docker", "ps", "--no-trunc", "-q", "--filter",
                                 "label=com.docker.compose.project=meet-production",
                                 "--filter", "label=com.docker.compose.service=postgres"]).splitlines()
        if len(ids) != 1 or not re.fullmatch(rb"[0-9a-f]{64}", ids[0]):
            raise Rejected("single_postgres_required")
        record = one_record(self.commands.run(["docker", "inspect", ids[0].decode()]))
        mounts = [item for item in record["Mounts"]
                  if item["Destination"] == "/var/lib/postgresql/data"]
        if (record["Id"] != ids[0].decode() or record["State"]["Running"] is not True
                or record["State"]["Health"]["Status"] != "healthy"
                or record["Config"]["Labels"].get("com.docker.compose.project") != "meet-production"
                or record["Config"]["Labels"].get("com.docker.compose.service") != "postgres"
                or any(record["NetworkSettings"]["Ports"].values())
                or len(mounts) != 1 or mounts[0].get("Name") != "meet-production_postgres_data"):
            raise Rejected("postgres_contract")
        return (record["Id"], record["Image"], record["Config"], record["HostConfig"],
                record["Mounts"], record["NetworkSettings"]["Ports"])

    def cleanup(self):
        if self.temporary is not None:
            self.temporary.unlink()
            self.temporary = None

    def fail(self):
        if self.failed:
            return
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            self.failed = True
            for number in SIGNALS:
                signal.signal(number, signal.SIG_IGN)
            self.commands.begin_stop()
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        try:
            self.commands.reap()
            if self.published:
                self.unchanged()
                self.wrapper(["stop", "-t", "10", "backend"], cap=20)
                self.stop = "command_completed"
                ids = self.commands.run(["docker", "ps", "--no-trunc", "-q", "--filter",
                                         "label=com.docker.compose.service=backend"]).strip()
                if not ids:
                    self.stop = "verified_stopped"
                else:
                    self.stop = "unknown"
        except BaseException:
            self.stop = "unknown" if self.published else "not_attempted"
        finally:
            try:
                self.commands.reap()
            except BaseException:
                if self.published:
                    self.stop = "unknown"
            try:
                self.cleanup()
            except BaseException:
                self.cleanup_failed = True

    def execute(self):
        state_fd = lock_fd = -1
        self.parent = directory(self.root)
        try:
            state_fd = directory(self.state)
            lock_fd, _, _ = private_file(state_fd, ".deploy.lock", deployment_lock=True)
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                self.activate()
                self.cleanup()
                self.commands.remaining(1)
                self.committed = True
                return {"outcome": "committed", "published": True, "stop": "not_attempted"}
            except BaseException:
                self.fail()
                return {"outcome": "manual_intervention_required" if self.published or self.cleanup_failed else "rejected",
                        "published": self.published, "stop": self.stop}
        finally:
            for fd in (lock_fd, state_fd, self.parent):
                if fd >= 0:
                    os.close(fd)

    def activate(self):
        for name in (".provider-transaction.current", ".smtp-transaction.current"):
            if os.path.lexists(self.state / name):
                raise Rejected("unresolved_transaction")
        for name in ("production-compose.sh", "enable-test-vps-locationiq.py",
                     "configure-test-vps-locationiq.py", "test_vps_file_trust.py"):
            self.remember(self.stage / name, tool=True)
        deployment = self.state / (self.approved.run_key + "-final-deploy")
        terminal = decode(self.remember(deployment / "terminal.json"))
        if (terminal.get("schemaVersion") != 1 or terminal.get("outcome") != "committed"
                or terminal.get("runKey") != self.approved.run_key):
            raise Rejected("deployment_not_committed")
        saved = release_fields(self.remember(deployment / "config.env.target"))
        before = self.remember(self.root / ".env.production")
        current = env_file(before)
        for values in (saved, current):
            if (values.get("BACKEND_IMAGE") != self.approved.image
                    or values.get("BACKEND_REVISION") != self.approved.source
                    or values.get("BACKEND_VERSION") != self.approved.version):
                raise Rejected("deployment_tuple_mismatch")
        if current.get("GEOCODER_ENABLED") != "false" or not current.get("LOCATIONIQ_KEY"):
            raise Rejected("explicit_off_key_required")
        self.key = off.validate_key(current["LOCATIONIQ_KEY"].encode())
        if off.candidate(before, self.key) != before:
            raise Rejected("noncanonical_off")
        for active, snapshot in (("active-compose.yml", "config.base-compose.yml"),
                                 ("active-runtime.override.yml", "target-runtime.override.yml")):
            if self.remember(self.runtime / active) != self.remember(deployment / snapshot):
                raise Rejected("active_compose_mismatch")
        image = one_record(self.commands.run(["docker", "image", "inspect", self.approved.image]))
        if (image["Id"] != self.approved.image_id or image["Config"]["User"] != "10001:10001"
                or image["Config"]["Labels"].get("org.opencontainers.image.revision") != self.approved.source
                or image["Config"]["Labels"].get("org.opencontainers.image.version") != self.approved.version
                or image["Config"]["Labels"].get("org.opencontainers.image.source") != SOURCE):
            raise Rejected("image_tuple_mismatch")
        model, old_hash = self.render(self.root / ".env.production")
        old = self.backend("false", model, old_hash, image)
        postgres = self.postgres()
        # Full-line replacement only; reject accidental matches in other values.
        lines = before.splitlines(keepends=True)
        after = b"".join(line.replace(b"GEOCODER_ENABLED=false", b"GEOCODER_ENABLED=true", 1)
                         if line.rstrip(b"\r\n") == b"GEOCODER_ENABLED=false" else line for line in lines)
        fd, name = tempfile.mkstemp(prefix=".locationiq-enable-", dir=self.root)
        self.temporary = Path(name)
        try:
            os.fchmod(fd, 0o600)
            os.fchown(fd, 0, 0)
            with os.fdopen(os.dup(fd), "wb") as stream:
                stream.write(after)
                stream.flush()
            os.fsync(fd)
        finally:
            os.close(fd)
        expected, expected_hash = self.render(self.temporary, candidate=True)
        candidate_witness = self.read(self.temporary)
        if candidate_witness[0] != after:
            raise Rejected("candidate_changed")
        allowed = copy.deepcopy(model)
        allowed["services"]["backend"]["environment"]["GEOCODER_ENABLED"] = "true"
        if expected != allowed:
            raise Rejected("render_changes_unrelated_state")
        self.unchanged()
        if self.backend("false", model, old_hash, image) != old:
            raise Rejected("runtime_changed")
        if self.read(self.temporary) != candidate_witness:
            raise Rejected("candidate_changed")
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            os.replace(self.temporary, self.root / ".env.production")
            self.published = True
            self.temporary = None
            self.witnesses.pop(self.root / ".env.production")
            self.remember(self.root / ".env.production")
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        os.fsync(self.parent)
        actual, actual_hash = self.render(self.root / ".env.production")
        if actual != expected or actual_hash != expected_hash:
            raise Rejected("published_render_mismatch")
        self.unchanged()
        self.wrapper(["up", "-d", "--no-deps", "--no-build", "--pull", "never",
                      "--force-recreate", "--wait", "--wait-timeout", "180", "backend"], cap=210)
        replacement = self.backend("true", expected, expected_hash, image)
        if (replacement["Id"] == old["Id"]
                or replacement["Config"]["Labels"].get("com.docker.compose.replace") not in (None, old["Id"])
                or self.fingerprint(replacement) != self.fingerprint(old)):
            raise Rejected("replacement_contract")
        if self.postgres() != postgres:
            raise Rejected("postgres_changed")
        self.unchanged()


RECOVERY_INCIDENT = "46757262962-1"
RECOVERY_EVIDENCE = "3aeb3a32833962381c392925d8a2a098bacbd020db4f9025a3d163869dda3c40"
RECOVERY_SOURCE = "268007f1777eeafa9779fdcada3bffabbb9e5774"
RECOVERY_VERSION = "1.7.1"
RECOVERY_DIGEST = "sha256:126f4fe440a88ffa2d7733c7297d9d492af557866456df8955f62bc2715540eb"
RECOVERY_IMAGE_ID = RECOVERY_DIGEST
RECOVERY_RUN_KEY = "46196561585-1"
RECOVERY_RECORD = "locationiq-recovery-46757262962-1.json"
RECOVERY_NETWORK = "meet-production_default"
RECOVERY_CREATED_START = datetime(2026, 12, 1, 22, 12, 33, tzinfo=timezone.utc)
RECOVERY_CREATED_END = datetime(2026, 12, 1, 22, 47, 12, tzinfo=timezone.utc)
RECOVERY_ADMISSION_KEYS = frozenset({
    "incident", "failure_evidence_sha256", "backend_id", "created_at",
    "admitted_at", "expires_at",
})
RECOVERY_FAILURE_STAGES = frozenset({
    "input", "lock", "receipt", "environment", "image", "stopped_admission",
    "model", "postgres", "recheck", "consumed_record", "candidate",
    "publication", "published_render", "up", "replacement", "preservation",
    "cleanup", "failure_stop", "up_completion_unknown",
})


def _recovery_time(value, *, canonical=False):
    pattern = (r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ" if canonical else
               r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z")
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise Rejected("invalid_recovery_timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise Rejected("invalid_recovery_timestamp") from None
    if canonical and parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise Rejected("invalid_recovery_timestamp")
    return parsed


def parse_recovery_admission(raw, *, now=None):
    if not isinstance(raw, bytes) or not raw or len(raw) > 2048:
        raise Rejected("recovery_admission_budget")
    try:
        value = decode(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Rejected("recovery_admission_json") from None
    if type(value) is not dict or set(value) != RECOVERY_ADMISSION_KEYS:
        raise Rejected("recovery_admission_shape")
    if (value["incident"] != RECOVERY_INCIDENT
            or value["failure_evidence_sha256"] != RECOVERY_EVIDENCE
            or not isinstance(value["backend_id"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", value["backend_id"])):
        raise Rejected("recovery_admission_identity")
    created = _recovery_time(value["created_at"])
    admitted = _recovery_time(value["admitted_at"], canonical=True)
    expires = _recovery_time(value["expires_at"], canonical=True)
    if not RECOVERY_CREATED_START <= created <= RECOVERY_CREATED_END:
        raise Rejected("recovery_container_outside_incident")
    if expires <= admitted or (expires - admitted).total_seconds() > 900:
        raise Rejected("recovery_admission_window")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or not admitted <= current <= expires:
        raise Rejected("recovery_admission_expired")
    return {name: value[name] for name in (
        "incident", "failure_evidence_sha256", "backend_id", "created_at",
        "admitted_at", "expires_at")}


def _recovery_object(value, code):
    if type(value) is not dict:
        raise Rejected(code)
    return value


def _recovery_list(value, code):
    if type(value) is not list:
        raise Rejected(code)
    return value


def _recovery_string(value, code, *, nonempty=False):
    if not isinstance(value, str) or (nonempty and not value):
        raise Rejected(code)
    return value


def _recovery_required(mapping, key, code):
    mapping = _recovery_object(mapping, code)
    if key not in mapping:
        raise Rejected(code)
    return mapping[key]


def _recovery_memory_bytes(value):
    if isinstance(value, bool):
        raise Rejected("unsupported_memory")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        match = re.fullmatch(r"(0|[1-9][0-9]*)([bBkKmMgG]?)", value)
        if not match:
            raise Rejected("unsupported_memory")
        result = int(match[1]) * {
            "": 1, "b": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3,
        }[match[2].lower()]
    else:
        raise Rejected("unsupported_memory")
    if result <= 0:
        raise Rejected("unsupported_memory")
    return result


def _recovery_duration_ns(value):
    if isinstance(value, bool):
        raise Rejected("unsupported_healthcheck")
    if isinstance(value, int):
        if value <= 0:
            raise Rejected("unsupported_healthcheck")
        return value
    if not isinstance(value, str):
        raise Rejected("unsupported_healthcheck")
    units = {"ns": 1, "us": 1_000, "µs": 1_000, "ms": 1_000_000,
             "s": 1_000_000_000, "m": 60_000_000_000,
             "h": 3_600_000_000_000}
    end = total = 0
    for match in re.finditer(r"([1-9][0-9]*)(ns|us|µs|ms|s|m|h)", value):
        if match.start() != end:
            raise Rejected("unsupported_healthcheck")
        total += int(match[1]) * units[match[2]]
        end = match.end()
    if end != len(value) or total <= 0:
        raise Rejected("unsupported_healthcheck")
    return total


def _recovery_valid_ipv4(value):
    if not isinstance(value, str) or not value:
        return False
    pieces = value.split(".")
    return (len(pieces) == 4 and all(re.fullmatch(r"0|[1-9][0-9]{0,2}", part)
                                     and int(part) <= 255 for part in pieces))


def _recovery_valid_mac(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", value):
        return False
    return int(value[:2], 16) & 1 == 0


def _recovery_identity_env(items, code):
    values = environment(_recovery_list(items, code))
    if any(off.ambiguous(name, value) for name, value in values.items()):
        raise Rejected(code)
    return values


def _recovery_model_environment(value, code):
    value = _recovery_object(value, code)
    if any(not isinstance(name, str) or not isinstance(item, str)
           or off.ambiguous(name, item) for name, item in value.items()):
        raise Rejected(code)
    return value


def _recovery_ports(service):
    ports = _recovery_list(service.get("ports", []), "unsupported_ports")
    if len(ports) != 1:
        raise Rejected("unsupported_ports")
    port = _recovery_object(ports[0], "unsupported_ports")
    if set(port) - {"target", "published", "host_ip", "protocol", "mode", "name", "app_protocol"}:
        raise Rejected("unsupported_ports")
    target, published = port.get("target"), port.get("published")
    host_ip, protocol, mode = port.get("host_ip"), port.get("protocol", "tcp"), port.get("mode", "ingress")
    if (type(target) is not int or target != 8080
            or not isinstance(published, (str, int)) or isinstance(published, bool)
            or not re.fullmatch(r"[1-9][0-9]{0,4}", str(published))
            or int(published) > 65535 or host_ip != "127.0.0.1"
            or protocol != "tcp" or mode != "ingress"
            or port.get("app_protocol") not in (None, "http")):
        raise Rejected("unsupported_ports")
    return str(published)


def _recovery_model(model):
    model = _recovery_object(model, "invalid_recovery_model")
    if model.get("name") != "meet-production":
        raise Rejected("invalid_recovery_model")
    services = _recovery_object(model.get("services"), "invalid_recovery_model")
    service = _recovery_object(services.get("backend"), "invalid_recovery_model")
    if set(services) != {"backend", "postgres"}:
        raise Rejected("unsupported_project_services")
    allowed = {
        "image", "pull_policy", "build", "environment", "env_file", "depends_on",
        "ports", "volumes", "user", "tmpfs", "read_only", "init", "cap_drop",
        "security_opt", "healthcheck", "stop_grace_period", "mem_limit", "restart",
        "logging", "hostname", "container_name", "expose", "networks",
    }
    if set(service) - allowed:
        raise Rejected("unsupported_backend_model")
    if (service.get("pull_policy") != "never"
            or "build" in service and service["build"] not in (None, {})):
        raise Rejected("unsupported_backend_image_policy")
    if "stop_grace_period" in service:
        raise Rejected("unsupported_backend_stop_grace_period")
    if service.get("depends_on") not in (None, {}, {"postgres": {"condition": "service_healthy"}}):
        raise Rejected("unsupported_backend_dependencies")
    if (service.get("user") != "10001:10001" or service.get("read_only") is not True
            or service.get("init") is not True or service.get("cap_drop") != ["ALL"]
            or service.get("security_opt") != ["no-new-privileges:true"]):
        raise Rejected("invalid_backend_hardening")
    if service.get("tmpfs") not in (["/tmp"], {"/tmp": ""}, {"/tmp": {}}):
        raise Rejected("invalid_backend_tmpfs")
    if service.get("restart") != "unless-stopped":
        raise Rejected("invalid_backend_restart")
    memory = _recovery_memory_bytes(service.get("mem_limit"))
    logging = _recovery_object(service.get("logging"), "invalid_backend_logging")
    if logging.get("driver") != "local" or not isinstance(logging.get("options"), dict):
        raise Rejected("invalid_backend_logging")
    if any(not isinstance(key, str) or not isinstance(value, str)
           for key, value in logging["options"].items()):
        raise Rejected("invalid_backend_logging")
    if "network_mode" in service:
        raise Rejected("unsupported_network_mode")
    nondefaults = {
        "privileged": False, "publish_all_ports": False, "cap_add": [],
        "devices": [], "device_cgroup_rules": [], "dns": [], "dns_opt": [],
        "dns_search": [], "extra_hosts": [], "group_add": [], "links": [],
        "volumes_from": [], "sysctls": {}, "storage_opt": {}, "pid": "",
        "uts": "", "userns_mode": "", "ipc": "private",
    }
    for key, default in nondefaults.items():
        if key in service and service[key] != default:
            raise Rejected("unsupported_backend_" + key)
    for key in ("container_name", "hostname"):
        if key in service and (not isinstance(service[key], str) or not service[key]):
            raise Rejected("unsupported_backend_" + key)
    networks = _recovery_object(model.get("networks"), "unsupported_networks")
    if set(networks) != {"default"}:
        raise Rejected("unsupported_networks")
    default_network = _recovery_object(networks["default"], "unsupported_networks")
    if (default_network.get("name") != RECOVERY_NETWORK
            or default_network.get("driver") not in (None, "bridge")
            or default_network.get("enable_ipv6") not in (None, False)
            or default_network.get("external") not in (None, False)
            or default_network.get("internal") not in (None, False)
            or default_network.get("driver_opts") not in (None, {})
            or default_network.get("ipam") not in (None, {})):
        raise Rejected("unsupported_networks")
    if set(default_network) - {"name", "driver", "enable_ipv6", "external", "internal",
                               "driver_opts", "ipam", "labels", "attachable"}:
        raise Rejected("unsupported_networks")
    if default_network.get("attachable") not in (None, False):
        raise Rejected("unsupported_networks")
    volume_map = _recovery_object(model.get("volumes"), "unsupported_mounts")
    postgres_volume = _recovery_object(volume_map.get("postgres_data"), "unsupported_postgres_volume")
    if postgres_volume.get("name") != "meet-production_postgres_data":
        raise Rejected("unsupported_postgres_volume")
    uploads_volume = _recovery_object(volume_map.get("uploads_data"), "unsupported_uploads_volume")
    if uploads_volume.get("name") != "meet-production_uploads_data":
        raise Rejected("unsupported_uploads_volume")
    volumes = _recovery_list(service.get("volumes", []), "unsupported_mounts")
    if len(volumes) != 1:
        raise Rejected("unsupported_mounts")
    volume = _recovery_object(volumes[0], "unsupported_mounts")
    if (set(volume) - {"type", "source", "target", "read_only", "bind", "volume"}
            or volume.get("type") != "volume"
            or volume.get("source") not in volume_map
            or volume.get("target") != "/data/uploads"
            or volume.get("read_only", False) is not False):
        raise Rejected("unsupported_mounts")
    declared = _recovery_object(volume_map[volume["source"]], "unsupported_mounts")
    if declared.get("name") != "meet-production_uploads_data":
        raise Rejected("unsupported_mounts")
    aliases = []
    configured_networks = service.get("networks")
    if configured_networks is not None:
        configured_networks = _recovery_object(configured_networks, "unsupported_service_networks")
        if set(configured_networks) != {"default"}:
            raise Rejected("unsupported_service_networks")
        options = configured_networks["default"]
        if options is None:
            options = {}
        options = _recovery_object(options, "unsupported_service_networks")
        if set(options) - {"aliases"}:
            raise Rejected("unsupported_service_networks")
        aliases_value = options.get("aliases", [])
        aliases = [] if aliases_value is None else _recovery_list(
            aliases_value, "invalid_network_aliases")
        if (any(not isinstance(alias, str) or not alias for alias in aliases)
                or len(set(aliases)) != len(aliases)
                or "backend" in aliases):
            raise Rejected("invalid_network_aliases")
    expose = _recovery_list(service.get("expose", []), "unsupported_expose")
    if any(not isinstance(item, str) or item not in ("8080", "8080/tcp") for item in expose):
        raise Rejected("unsupported_expose")
    port = _recovery_ports(service)
    return service, default_network, aliases, port, memory


def _recovery_healthcheck(service, image_config):
    if "healthcheck" not in service:
        inherited = image_config.get("Healthcheck")
        if not isinstance(inherited, dict):
            raise Rejected("missing_image_healthcheck")
        return copy.deepcopy(inherited)
    model = _recovery_object(service["healthcheck"], "unsupported_healthcheck")
    if model.get("disable", False) is True:
        raise Rejected("unsupported_healthcheck")
    test = _recovery_list(model.get("test"), "unsupported_healthcheck")
    if not test or any(not isinstance(item, str) for item in test):
        raise Rejected("unsupported_healthcheck")
    expected = {"Test": test}
    for model_key, docker_key in (("interval", "Interval"), ("timeout", "Timeout"),
                                  ("start_period", "StartPeriod"),
                                  ("start_interval", "StartInterval")):
        if model_key in model:
            expected[docker_key] = _recovery_duration_ns(model[model_key])
    if "retries" in model:
        if type(model["retries"]) is not int or model["retries"] < 0:
            raise Rejected("unsupported_healthcheck")
        expected["Retries"] = model["retries"]
    if "start_interval" not in model and "StartInterval" in image_config.get("Healthcheck", {}):
        expected["StartInterval"] = image_config["Healthcheck"]["StartInterval"]
    return expected


def _recovery_expected_exposed(service, image_config, port):
    result = copy.deepcopy(image_config.get("ExposedPorts") or {})
    if type(result) is not dict:
        raise Rejected("invalid_image_ports")
    for exposed in service.get("expose", []):
        key = exposed if "/" in exposed else exposed + "/tcp"
        result[key] = {}
    result["8080/tcp"] = {}
    return result


def _recovery_network_values(network, record, aliases, *, running):
    network = _recovery_object(network, "invalid_network")
    if "NetworkID" not in network or not re.fullmatch(r"[0-9a-f]{64}", str(network["NetworkID"])):
        raise Rejected("invalid_network_id")
    for field in ("IPAMConfig", "Links", "DriverOpts"):
        if field not in network or network[field] not in (None, {}, []):
            raise Rejected("unsupported_network_endpoint")
    expected_aliases = set(aliases) | {"backend", record["Name"].lstrip("/")}
    actual_aliases = _recovery_list(network.get("Aliases"), "invalid_network_aliases")
    if any(not isinstance(item, str) for item in actual_aliases) or len(actual_aliases) != len(set(actual_aliases)):
        raise Rejected("invalid_network_aliases")
    actual_aliases = set(actual_aliases)
    actual_aliases.discard(record["Id"])
    actual_aliases.discard(record["Id"][:12])
    if record["Id"] in aliases or record["Id"][:12] in aliases:
        raise Rejected("invalid_network_aliases")
    if actual_aliases != expected_aliases:
        raise Rejected("invalid_network_aliases")
    if "DNSNames" not in network:
        pass
    else:
        dns = network["DNSNames"]
        if dns is None:
            if running:
                raise Rejected("invalid_dns_names")
        else:
            dns = _recovery_list(dns, "invalid_dns_names")
            if any(not isinstance(item, str) for item in dns) or len(dns) != len(set(dns)):
                raise Rejected("invalid_dns_names")
            dns_set = set(dns)
            dns_set.discard(record["Id"])
            dns_set.discard(record["Id"][:12])
            if dns_set != expected_aliases:
                raise Rejected("invalid_dns_names")
    endpoint_id = _recovery_string(_recovery_required(network, "EndpointID", "invalid_endpoint"),
                                   "invalid_endpoint")
    address = _recovery_string(_recovery_required(network, "IPAddress", "invalid_endpoint"),
                               "invalid_endpoint")
    prefix = _recovery_required(network, "IPPrefixLen", "invalid_endpoint")
    gateway = _recovery_string(_recovery_required(network, "Gateway", "invalid_endpoint"),
                               "invalid_endpoint")
    mac = _recovery_string(_recovery_required(network, "MacAddress", "invalid_endpoint"),
                           "invalid_endpoint")
    ipv6 = _recovery_string(_recovery_required(network, "GlobalIPv6Address", "invalid_endpoint"),
                            "invalid_endpoint")
    ipv6_prefix = _recovery_required(network, "GlobalIPv6PrefixLen", "invalid_endpoint")
    ipv6_gateway = _recovery_string(_recovery_required(network, "IPv6Gateway", "invalid_endpoint"),
                                    "invalid_endpoint")
    if (not isinstance(prefix, int) or isinstance(prefix, bool)
            or not isinstance(ipv6_prefix, int) or isinstance(ipv6_prefix, bool)):
        raise Rejected("invalid_endpoint")
    if running:
        if (not re.fullmatch(r"[0-9a-f]{64}", endpoint_id) or not _recovery_valid_ipv4(address)
                or not 1 <= prefix <= 32 or not _recovery_valid_ipv4(gateway)
                or not _recovery_valid_mac(mac)):
            raise Rejected("invalid_endpoint")
    else:
        if (endpoint_id and not re.fullmatch(r"[0-9a-f]{64}", endpoint_id)
                or address and (not _recovery_valid_ipv4(address) or not 1 <= prefix <= 32)
                or not address and prefix != 0
                or gateway and not _recovery_valid_ipv4(gateway)
                or mac and not _recovery_valid_mac(mac)):
            raise Rejected("invalid_endpoint")
    if ipv6 or ipv6_prefix != 0 or ipv6_gateway:
        raise Rejected("unsupported_ipv6")


def _recovery_mounts(record, model):
    mounts = _recovery_list(_recovery_required(record, "Mounts", "invalid_mounts"), "invalid_mounts")
    normalized = []
    destinations = set()
    for item in mounts:
        mount = _recovery_object(item, "invalid_mounts")
        destination = _recovery_string(_recovery_required(mount, "Destination", "invalid_mounts"),
                                       "invalid_mounts", nonempty=True)
        if destination in destinations:
            raise Rejected("duplicate_mount_destination")
        destinations.add(destination)
        if destination == "/data/uploads":
            if (mount.get("Type") != "volume" or mount.get("Name") != "meet-production_uploads_data"
                    or mount.get("RW") is not True):
                raise Rejected("uploads_mount_contract")
        elif (destination == "/tmp" and mount.get("Type") == "tmpfs"
              and mount.get("RW") is True):
            pass
        else:
            raise Rejected("unexpected_mount")
        normalized.append(mount)
    if "/data/uploads" not in destinations:
        raise Rejected("uploads_mount_contract")
    expected_tmpfs = model.get("services", {}).get("backend", {}).get("tmpfs")
    if expected_tmpfs not in (["/tmp"], {"/tmp": ""}, {"/tmp": {}}):
        raise Rejected("invalid_model_tmpfs")
    return sorted(normalized, key=lambda mount: mount["Destination"])


def _recovery_hostconfig(record, model, port, memory):
    host = _recovery_object(_recovery_required(record, "HostConfig", "invalid_host_config"),
                            "invalid_host_config")
    required = {
        "ReadonlyRootfs", "Init", "CapDrop", "SecurityOpt", "Tmpfs", "Memory",
        "RestartPolicy", "LogConfig", "PortBindings", "NetworkMode", "Privileged",
        "PublishAllPorts", "CapAdd", "Devices", "DeviceRequests", "DeviceCgroupRules",
        "Dns", "DnsOptions", "DnsSearch", "ExtraHosts", "GroupAdd", "Links",
        "VolumesFrom", "Sysctls", "StorageOpt", "PidMode", "UTSMode", "UsernsMode", "IpcMode",
    }
    if not required <= set(host):
        raise Rejected("missing_host_config_field")
    backend = model["services"]["backend"]
    log = backend["logging"]
    if (not _recovery_exact_equal(host["ReadonlyRootfs"], True)
            or not _recovery_exact_equal(host["Init"], True)
            or not _recovery_exact_equal(host["CapDrop"], ["ALL"])
            or not _recovery_exact_equal(host["SecurityOpt"], ["no-new-privileges:true"])
            or not _recovery_exact_equal(host["Tmpfs"], {"/tmp": ""})
            or not _recovery_exact_equal(host["Memory"], memory)
            or not _recovery_exact_equal(
                host["RestartPolicy"], {"Name": "unless-stopped", "MaximumRetryCount": 0})
            or not _recovery_exact_equal(
                host["LogConfig"], {"Type": "local", "Config": log["options"]})
            or not _recovery_exact_equal(host["NetworkMode"], RECOVERY_NETWORK)
            or not _recovery_exact_equal(host["PortBindings"], {
                "8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": port}],
            })):
        raise Rejected("host_config_contract")
    defaults = {
        "Privileged": False, "PublishAllPorts": False,
        "CapAdd": (None, []), "Devices": (None, []), "DeviceRequests": (None, []),
        "DeviceCgroupRules": (None, []), "Dns": (None, []), "DnsOptions": (None, []),
        "DnsSearch": (None, []), "ExtraHosts": (None, []), "GroupAdd": (None, []),
        "Links": (None, []), "VolumesFrom": (None, []),
        "Sysctls": (None, {}), "StorageOpt": (None, {}),
        "PidMode": "", "UTSMode": "", "UsernsMode": "", "IpcMode": "private",
    }
    for key, expected in defaults.items():
        value = host[key]
        if isinstance(expected, tuple):
            if not any(_recovery_exact_equal(value, option) for option in expected):
                raise Rejected("host_config_nondefault")
        elif not _recovery_exact_equal(value, expected):
            raise Rejected("host_config_nondefault")
    return host


def _recovery_exact_equal(left, right):
    """Compare decoded JSON while distinguishing booleans from integers."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return (left.keys() == right.keys()
                and all(_recovery_exact_equal(left[key], right[key]) for key in left))
    if isinstance(left, list):
        return (len(left) == len(right)
                and all(_recovery_exact_equal(a, b) for a, b in zip(left, right)))
    return left == right


def _recovery_config(record, model, image, config_hash, flag, aliases, port):
    record = _recovery_object(record, "invalid_backend")
    config = _recovery_object(_recovery_required(record, "Config", "invalid_config"), "invalid_config")
    service = model["services"]["backend"]
    image_config = _recovery_object(image.get("Config"), "invalid_image")
    actual_env = _recovery_identity_env(_recovery_required(config, "Env", "invalid_env"),
                                       "invalid_env")
    expected_env = _recovery_identity_env(image_config.get("Env", []), "invalid_image_env")
    overrides = _recovery_object(service.get("environment"), "invalid_model_env")
    for name, value in overrides.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise Rejected("invalid_model_env")
        expected_env[name] = value
    if (expected_env.get("GEOCODER_ENABLED") != flag or not expected_env.get("LOCATIONIQ_KEY")
            or actual_env != expected_env):
        raise Rejected("runtime_environment_mismatch")
    if (record.get("Image") != RECOVERY_IMAGE_ID or config.get("Image") != IMAGE + "@" + RECOVERY_DIGEST
            or config.get("User") != "10001:10001"
            or config.get("Entrypoint") != ["java", "-jar", "app.jar"]):
        raise Rejected("runtime_image_contract")
    if "Cmd" not in config or config["Cmd"] not in (None, []):
        raise Rejected("runtime_command_contract")
    if "WorkingDir" not in image_config or "WorkingDir" not in config:
        raise Rejected("missing_runtime_workdir")
    expected_workdir = image_config["WorkingDir"]
    if config["WorkingDir"] != expected_workdir:
        raise Rejected("runtime_workdir_contract")
    actual_healthcheck = _recovery_object(
        _recovery_required(config, "Healthcheck", "missing_runtime_healthcheck"),
        "invalid_runtime_healthcheck")
    expected_healthcheck = _recovery_healthcheck(service, image_config)
    if "StartInterval" not in expected_healthcheck:
        actual_interval = actual_healthcheck.get("StartInterval", 0)
        if type(actual_interval) is not int or actual_interval != 0:
            raise Rejected("runtime_healthcheck_contract")
        actual_healthcheck = dict(actual_healthcheck)
        actual_healthcheck.pop("StartInterval", None)
    if not _recovery_exact_equal(actual_healthcheck, expected_healthcheck):
        raise Rejected("runtime_healthcheck_contract")
    if config.get("ExposedPorts") != _recovery_expected_exposed(service, image_config, port):
        raise Rejected("runtime_exposed_ports")
    labels = _recovery_object(_recovery_required(config, "Labels", "invalid_labels"), "invalid_labels")
    if labels.get("com.docker.compose.config-hash") != config_hash:
        raise Rejected("runtime_hash_mismatch")
    replace = labels.get("com.docker.compose.replace")
    if replace is not None and not re.fullmatch(r"[0-9a-f]{64}", replace):
        raise Rejected("runtime_replace_label")
    for key, expected in (
            ("com.docker.compose.project", "meet-production"),
            ("com.docker.compose.service", "backend"),
            ("com.docker.compose.container-number", "1"),
            ("com.docker.compose.oneoff", "False"),
            ("org.opencontainers.image.revision", RECOVERY_SOURCE),
            ("org.opencontainers.image.version", RECOVERY_VERSION),
            ("org.opencontainers.image.source", SOURCE)):
        if labels.get(key) != expected:
            raise Rejected("runtime_identity_label")
    workdir = _recovery_string(
        labels.get("com.docker.compose.project.working_dir"), "runtime_project_paths",
        nonempty=True)
    files = _recovery_string(
        labels.get("com.docker.compose.project.config_files"), "runtime_project_paths",
        nonempty=True)
    for key, value in labels.items():
        if key in ("com.docker.compose.config-hash", "com.docker.compose.replace"):
            continue
        if not isinstance(key, str) or not isinstance(value, str):
            raise Rejected("invalid_labels")
    hostname = service.get("hostname", record["Id"][:12])
    if config.get("Hostname") != hostname:
        raise Rejected("runtime_hostname")
    expected_name = "/" + service.get("container_name", "meet-production-backend-1")
    if record.get("Name") != expected_name:
        raise Rejected("runtime_name")
    return actual_env, labels, replace, workdir, files


def _recovery_projection(record, *, stopped, model, image, config_hash, flag, aliases, port, memory):
    config_env, labels, replace, workdir, files = _recovery_config(
        record, model, image, config_hash, flag, aliases, port)
    state = _recovery_object(_recovery_required(record, "State", "invalid_state"), "invalid_state")
    for key in ("Status", "Running", "Paused", "Restarting", "Dead", "OOMKilled", "Error",
                "RemovalInProgress"):
        if key not in state:
            raise Rejected("missing_state_field")
    if (type(state["Running"]) is not bool or type(state["Paused"]) is not bool
            or type(state["Restarting"]) is not bool or type(state["Dead"]) is not bool
            or type(state["OOMKilled"]) is not bool or type(state["RemovalInProgress"]) is not bool
            or not isinstance(state["Error"], str)):
        raise Rejected("invalid_state_field")
    if stopped:
        if (state["Status"] != "exited" or state["Running"] or state["Paused"]
                or state["Restarting"] or state["Dead"] or state["OOMKilled"]
                or state["RemovalInProgress"] or state["Error"]):
            raise Rejected("backend_not_stopped")
    else:
        if (state["Status"] != "running" or not state["Running"] or state["Paused"]
                or state["Restarting"] or state["Dead"] or state["OOMKilled"]
                or state["RemovalInProgress"] or state["Error"]
                or state.get("Health", {}).get("Status") != "healthy"):
            raise Rejected("backend_not_healthy")
    host = _recovery_hostconfig(record, model, port, memory)
    mounts = _recovery_mounts(record, model)
    network_settings = _recovery_object(
        _recovery_required(record, "NetworkSettings", "invalid_network_settings"),
        "invalid_network_settings")
    if "Ports" not in network_settings:
        raise Rejected("missing_network_ports")
    live_ports = network_settings["Ports"]
    expected_ports = {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": port}]}
    if stopped:
        if live_ports not in (None, {}, {"8080/tcp": None}, {"8080/tcp": []}, expected_ports):
            raise Rejected("stopped_ports_contract")
    elif live_ports != expected_ports:
        raise Rejected("running_ports_contract")
    networks = _recovery_object(
        _recovery_required(network_settings, "Networks", "invalid_networks"),
        "invalid_networks")
    if set(networks) != {RECOVERY_NETWORK}:
        raise Rejected("invalid_network_membership")
    endpoint = _recovery_object(networks[RECOVERY_NETWORK], "invalid_network_endpoint")
    _recovery_network_values(endpoint, record, aliases, running=not stopped)
    if record.get("Id") is None or not re.fullmatch(r"[0-9a-f]{64}", record["Id"]):
        raise Rejected("invalid_backend_id")
    created = _recovery_time(_recovery_required(record, "Created", "invalid_created"))
    config_copy = copy.deepcopy(_recovery_object(record["Config"], "invalid_config"))
    config_copy.pop("Env")
    config_copy.pop("Labels")
    config_copy.pop("Hostname")
    if config_copy.get("Cmd") is None:
        config_copy["Cmd"] = []
    labels_copy = dict(labels)
    labels_copy.pop("com.docker.compose.config-hash", None)
    labels_copy.pop("com.docker.compose.replace", None)
    network_copy = copy.deepcopy(network_settings)
    network_copy.pop("Ports")
    sandbox_id = _recovery_string(
        _recovery_required(network_settings, "SandboxID", "invalid_sandbox"),
        "invalid_sandbox")
    sandbox_key = _recovery_string(
        _recovery_required(network_settings, "SandboxKey", "invalid_sandbox"),
        "invalid_sandbox")
    if sandbox_id and not re.fullmatch(r"[0-9a-f]{64}", sandbox_id):
        raise Rejected("invalid_sandbox")
    if sandbox_key and not re.fullmatch(r"/var/run/docker/netns/[0-9a-f]{12}", sandbox_key):
        raise Rejected("invalid_sandbox")
    if stopped:
        if bool(sandbox_id) != bool(sandbox_key):
            raise Rejected("invalid_sandbox")
    elif not sandbox_id or not sandbox_key:
        raise Rejected("invalid_sandbox")
    network_copy.pop("SandboxID")
    network_copy.pop("SandboxKey")
    endpoint_copy = copy.deepcopy(endpoint)
    for key in ("EndpointID", "IPAddress", "IPPrefixLen", "Gateway", "MacAddress",
                "GlobalIPv6Address", "GlobalIPv6PrefixLen", "IPv6Gateway"):
        endpoint_copy.pop(key)
    endpoint_copy["Aliases"] = sorted(set(endpoint["Aliases"]) - {record["Id"], record["Id"][:12]})
    if "DNSNames" in endpoint and endpoint["DNSNames"] is not None:
        endpoint_copy["DNSNames"] = sorted(
            set(endpoint["DNSNames"]) - {record["Id"], record["Id"][:12]})
    network_copy["Networks"][RECOVERY_NETWORK] = endpoint_copy
    _recovery_required(_recovery_object(record["Config"], "invalid_config"),
                       "Hostname", "missing_hostname")
    return {
        "id": record["Id"], "created": record["Created"], "created_time": created,
        "name": record["Name"], "image": record["Image"],
        "image_ref": record["Config"]["Image"],
        "env": config_env, "labels": labels_copy, "replace": replace,
        "working_dir": workdir, "config_files": files, "host": host,
        "config": config_copy, "mounts": mounts, "network": network_copy,
        "hostname": record["Config"]["Hostname"], "network_id": endpoint["NetworkID"],
        "state": state,
    }


class RecoveryCommands(Commands):
    """Keep the plan's 30-second failure reserve in whole, child-cleaned steps."""

    def reap_by(self, deadline):
        child = self.child
        if child is None:
            return
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise Rejected("child_group_unresolved")
        try:
            child.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            raise Rejected("child_group_unresolved") from None
        while True:
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                break
            if deadline <= self.clock():
                raise Rejected("child_group_unresolved")
            time.sleep(min(0.01, deadline - self.clock()))
        child.stdout.close()
        if child.stdin is not None and not child.stdin.closed:
            child.stdin.close()
        self.child = None

    def failure_step(self, arguments, total_cap, *, cleanup_reserve=1):
        start = self.clock()
        deadline = min(self.phase_end, self.end, start + total_cap)
        available = deadline - start
        work_cap = available - cleanup_reserve
        if work_cap <= 0:
            raise Rejected("failure_reserve_exhausted")
        try:
            return self.run(arguments, cap=work_cap)
        except BaseException:
            if self.child is not None:
                self.reap_by(deadline)
            raise


class StoppedV3Recovery(Activation):
    """One incident-bound stopped-backend OFF recovery, separate from enable."""

    def __init__(self, *, source, digest, image_id, version, run_key, tooling_sha,
                 run_id, run_attempt, admission, root=ROOT, state=STATE, runtime=RUNTIME,
                 stage=None, commands=None):
        approved = Approved(source, digest, image_id, version, run_key)
        if (source != RECOVERY_SOURCE or digest != RECOVERY_DIGEST
                or image_id != RECOVERY_IMAGE_ID or version != RECOVERY_VERSION
                or run_key != RECOVERY_RUN_KEY or not re.fullmatch(r"[0-9a-f]{40}", tooling_sha)
                or not re.fullmatch(r"[1-9][0-9]{0,19}", str(run_id))
                or str(run_attempt) != "1"):
            raise Rejected("recovery_tuple_mismatch")
        self.admission = parse_recovery_admission(admission)
        self.tooling_sha = tooling_sha
        self.run_id = str(run_id)
        self.run_attempt = 1
        super().__init__(approved, root=root, state=state, runtime=runtime, stage=stage,
                         commands=commands or RecoveryCommands())
        self.consumed_state = "not_consumed"
        self.published_state = "not_published"
        self.failure_stage = "input"
        self.old_id = self.admission["backend_id"]
        self.old_created = self.admission["created_at"]
        self.new_id = None
        self.stop = "not_attempted"
        self.geocoder_off = None
        self.healthy = None
        self.postgres_preserved = None
        self.up_may_have_started = False
        self.up_completed = False
        self.up_started_wall = None
        self.up_started_mono = None
        self.owned_replacement = None
        self.lock_held = False
        self.failure_entered = False
        self.consumed_fd = -1
        self.env_path = self.root / ".env.production"

    def _time_valid(self):
        parse_recovery_admission(
            json.dumps(self.admission, separators=(",", ":")).encode(),
            now=datetime.now(timezone.utc))

    def _recover_result(self, outcome):
        result = {
            "incident": RECOVERY_INCIDENT,
            "run_id": self.run_id,
            "run_attempt": self.run_attempt,
            "old_backend_id": self.old_id,
            "new_backend_id": self.new_id,
            "outcome": outcome,
            "consumed": self.consumed_state,
            "published": self.published_state,
            "stop": self.stop,
            "geocoder_off": self.geocoder_off,
            "healthy": self.healthy,
            "postgres_preserved": self.postgres_preserved,
            "failure_stage": self.failure_stage,
        }
        raw = json.dumps(result, separators=(",", ":")).encode("utf-8")
        if len(raw) > 4096:
            return {
                "incident": RECOVERY_INCIDENT, "run_id": self.run_id, "run_attempt": 1,
                "old_backend_id": self.old_id, "new_backend_id": None,
                "outcome": "manual_intervention_required",
                "consumed": "unknown", "published": "unknown", "stop": "unknown",
                "geocoder_off": None, "healthy": None, "postgres_preserved": None,
                "failure_stage": "cleanup",
            }
        return result

    def _backend_ids(self):
        raw = self.commands.run([
            "docker", "ps", "-a", "--no-trunc", "-q",
            "--filter", "label=com.docker.compose.project=meet-production",
            "--filter", "label=com.docker.compose.service=backend"])
        ids = raw.splitlines()
        if any(not re.fullmatch(rb"[0-9a-f]{64}", item) for item in ids):
            raise Rejected("invalid_backend_enumeration")
        return [item.decode("ascii") for item in ids]

    def _backend_record(self, container_id):
        return one_record(self.commands.run(["docker", "inspect", container_id]))

    def _postgres_snapshot(self):
        ids = self.commands.run([
            "docker", "ps", "--no-trunc", "-q",
            "--filter", "label=com.docker.compose.project=meet-production",
            "--filter", "label=com.docker.compose.service=postgres"]).splitlines()
        if len(ids) != 1 or not re.fullmatch(rb"[0-9a-f]{64}", ids[0]):
            raise Rejected("single_postgres_required")
        record = one_record(self.commands.run(["docker", "inspect", ids[0].decode("ascii")]))
        state = _recovery_object(_recovery_required(record, "State", "invalid_postgres"),
                                 "invalid_postgres")
        config = _recovery_object(_recovery_required(record, "Config", "invalid_postgres"),
                                  "invalid_postgres")
        labels = _recovery_object(_recovery_required(config, "Labels", "invalid_postgres"),
                                  "invalid_postgres")
        ports = _recovery_object(
            _recovery_required(_recovery_required(record, "NetworkSettings", "invalid_postgres"),
                               "Ports", "invalid_postgres"), "invalid_postgres")
        mounts = _recovery_list(_recovery_required(record, "Mounts", "invalid_postgres"),
                                "invalid_postgres")
        data_mounts = [mount for mount in mounts if mount.get("Destination") == "/var/lib/postgresql/data"]
        if (record.get("Id") != ids[0].decode("ascii")
                or labels.get("com.docker.compose.project") != "meet-production"
                or labels.get("com.docker.compose.service") != "postgres"
                or state.get("Running") is not True
                or state.get("Health", {}).get("Status") != "healthy"
                or not isinstance(state.get("StartedAt"), str)
                or any(value not in (None, []) for value in ports.values())
                or len(data_mounts) != 1
                or data_mounts[0].get("Type") != "volume"
                or data_mounts[0].get("Name") != "meet-production_postgres_data"):
            raise Rejected("postgres_contract")
        return (record["Id"], record["Image"], state["StartedAt"], config,
                record["HostConfig"], mounts, ports)

    def _load_admission(self):
        self.failure_stage = "receipt"
        self._time_valid()
        for name in (".provider-transaction.current", ".smtp-transaction.current", RECOVERY_RECORD):
            if os.path.lexists(self.state / name):
                raise Rejected("recovery_state_already_exists")
        for name in ("production-compose.sh", "enable-test-vps-locationiq.py",
                     "configure-test-vps-locationiq.py", "test_vps_file_trust.py"):
            self.remember(self.stage / name, tool=True)
        deployment = self.state / (RECOVERY_RUN_KEY + "-final-deploy")
        terminal = decode(self.remember(deployment / "terminal.json"))
        if (terminal.get("schemaVersion") != 1 or terminal.get("outcome") != "committed"
                or terminal.get("runKey") != RECOVERY_RUN_KEY):
            raise Rejected("deployment_not_committed")
        saved = release_fields(self.remember(deployment / "config.env.target"))
        before = self.remember(self.env_path)
        current = env_file(before)
        for values in (saved, current):
            if (values.get("BACKEND_IMAGE") != IMAGE + "@" + RECOVERY_DIGEST
                    or values.get("BACKEND_REVISION") != RECOVERY_SOURCE
                    or values.get("BACKEND_VERSION") != RECOVERY_VERSION):
                raise Rejected("deployment_tuple_mismatch")
        if current.get("GEOCODER_ENABLED") != "true" or not current.get("LOCATIONIQ_KEY"):
            raise Rejected("explicit_on_key_required")
        self.key = off.validate_key(current["LOCATIONIQ_KEY"].encode("ascii"))
        if off.candidate(before, self.key) == before:
            raise Rejected("recovery_candidate_unchanged")
        for active, snapshot in (("active-compose.yml", "config.base-compose.yml"),
                                 ("active-runtime.override.yml", "target-runtime.override.yml")):
            if self.remember(self.runtime / active) != self.remember(deployment / snapshot):
                raise Rejected("active_compose_mismatch")
        self.image = one_record(self.commands.run([
            "docker", "image", "inspect", self.approved.image]))
        config = _recovery_object(self.image.get("Config"), "invalid_image")
        labels = _recovery_object(config.get("Labels"), "invalid_image")
        if (self.image.get("Id") != RECOVERY_IMAGE_ID
                or config.get("User") != "10001:10001"
                or config.get("Entrypoint") != ["java", "-jar", "app.jar"]
                or labels.get("org.opencontainers.image.revision") != RECOVERY_SOURCE
                or labels.get("org.opencontainers.image.version") != RECOVERY_VERSION
                or labels.get("org.opencontainers.image.source") != SOURCE):
            raise Rejected("image_tuple_mismatch")
        self.failure_stage = "model"
        self.model, self.old_hash = self.render(self.env_path)
        self.service, self.default_network, self.aliases, self.port, self.memory = \
            _recovery_model(self.model)
        # Ensure the resolved ON model contains the existing unique key/flag.
        resolved_env = _recovery_model_environment(
            self.service.get("environment"), "invalid_model_env")
        if (resolved_env.get("GEOCODER_ENABLED") != "true"
                or resolved_env.get("LOCATIONIQ_KEY") != self.key):
            raise Rejected("resolved_on_environment_mismatch")
        self.failure_stage = "stopped_admission"
        ids = self._backend_ids()
        if ids != [self.old_id]:
            raise Rejected("stopped_backend_ambiguous")
        self.old_record = self._backend_record(self.old_id)
        if self.old_record.get("Created") != self.old_created:
            raise Rejected("admitted_container_identity_changed")
        self.old_projection = _recovery_projection(
            self.old_record, stopped=True, model=self.model, image=self.image,
            config_hash=self.old_hash, flag="true", aliases=self.aliases,
            port=self.port, memory=self.memory)
        if self.old_projection["created_time"] != _recovery_time(self.old_created):
            raise Rejected("admitted_container_identity_changed")
        self.postgres_before = self._postgres_snapshot()
        self._time_valid()
        self.unchanged()
        if self._backend_ids() != [self.old_id]:
            raise Rejected("stopped_backend_changed")
        check = self._backend_record(self.old_id)
        checked = _recovery_projection(
            check, stopped=True, model=self.model, image=self.image,
            config_hash=self.old_hash, flag="true", aliases=self.aliases,
            port=self.port, memory=self.memory)
        if checked != self.old_projection or self._postgres_snapshot() != self.postgres_before:
            raise Rejected("admission_recheck_changed")

    def _write_candidate(self):
        before = self.witnesses[self.env_path][0][0]
        lines = before.splitlines(keepends=True)
        positions = [index for index, line in enumerate(lines)
                     if line.rstrip(b"\r\n") == b"GEOCODER_ENABLED=true"]
        if len(positions) != 1:
            raise Rejected("explicit_on_not_unique")
        index = positions[0]
        ending = b"\r\n" if lines[index].endswith(b"\r\n") else b"\n"
        lines[index] = b"GEOCODER_ENABLED=false" + ending
        candidate = b"".join(lines)
        if (candidate == before
                or candidate.replace(b"GEOCODER_ENABLED=false", b"GEOCODER_ENABLED=true", 1) != before):
            raise Rejected("candidate_delta_invalid")
        fd, name = tempfile.mkstemp(prefix=".locationiq-recovery-", dir=self.root)
        self.temporary = Path(name)
        try:
            os.fchmod(fd, 0o600)
            os.fchown(fd, 0, 0)
            with os.fdopen(os.dup(fd), "wb") as stream:
                stream.write(candidate)
                stream.flush()
            os.fsync(fd)
        finally:
            os.close(fd)
        return candidate

    def _consumed_record(self):
        self.failure_stage = "consumed_record"
        self._time_valid()
        path_fd = directory(self.state)
        record = {
            "schema": 1, "incident": RECOVERY_INCIDENT,
            "failure_evidence_sha256": RECOVERY_EVIDENCE,
            "old_backend_id": self.old_id, "old_created": self.old_created,
            "deployment_run_key": RECOVERY_RUN_KEY, "image": IMAGE + "@" + RECOVERY_DIGEST,
            "source": RECOVERY_SOURCE, "version": RECOVERY_VERSION,
            "tooling_sha": self.tooling_sha, "recovery_run_id": self.run_id,
            "recovery_run_attempt": self.run_attempt,
            "admitted_at": self.admission["admitted_at"],
            "expires_at": self.admission["expires_at"],
        }
        raw = json.dumps(record, separators=(",", ":")).encode("utf-8")
        if len(raw) > 4096:
            os.close(path_fd)
            raise Rejected("consumed_record_budget")
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        fd = -1
        try:
            fd = os.open(RECOVERY_RECORD,
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=path_fd)
            self.consumed_state = "unknown"
            self.consumed_fd = fd
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_gid != 0
                    or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
                raise Rejected("unsafe_consumed_record")
            no_acl(fd)
            view = memoryview(raw)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise Rejected("consumed_record_write_failed")
                view = view[written:]
            os.fsync(fd)
            os.fsync(path_fd)
            self.consumed_state = "consumed"
        finally:
            if fd >= 0:
                os.close(fd)
                self.consumed_fd = -1
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
            os.close(path_fd)

    def _publish_candidate(self):
        self._time_valid()
        self.unchanged()
        before = self.witnesses[self.env_path][0][0]
        candidate = self.temporary.read_bytes()
        model, config_hash = self.render(self.temporary, candidate=True)
        allowed = copy.deepcopy(self.model)
        allowed["services"]["backend"]["environment"]["GEOCODER_ENABLED"] = "false"
        if (candidate == before or candidate != off.candidate(before, self.key)
                or model != allowed):
            raise Rejected("candidate_model_mismatch")
        self.candidate_model, self.candidate_hash, self.candidate_bytes = model, config_hash, candidate
        self._time_valid()
        self.unchanged()
        # Revalidate the original stopped backend and PostgreSQL before consuming.
        if self._backend_ids() != [self.old_id]:
            raise Rejected("prepublication_backend_changed")
        latest = self._backend_record(self.old_id)
        projection = _recovery_projection(
            latest, stopped=True, model=self.model, image=self.image,
            config_hash=self.old_hash, flag="true", aliases=self.aliases,
            port=self.port, memory=self.memory)
        if projection != self.old_projection or self._postgres_snapshot() != self.postgres_before:
            raise Rejected("prepublication_recheck_changed")
        self._consumed_record()
        self._time_valid()
        self.unchanged()
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
        try:
            self.published_state = "unknown"
            os.replace(self.temporary, self.env_path.name, dst_dir_fd=self.parent)
            self.temporary = None
            self.witnesses.pop(self.env_path)
            self.remember(self.env_path)
            os.fsync(self.parent)
            self.published_state = "published"
            self.published = True
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
        self.failure_stage = "published_render"
        self.geocoder_off = True
        actual, actual_hash = self.render(self.env_path)
        if actual != self.candidate_model or actual_hash != self.candidate_hash:
            raise Rejected("published_render_mismatch")
        published_bytes = self.read(self.env_path)
        if published_bytes[0] != self.candidate_bytes:
            raise Rejected("published_bytes_mismatch")
        self.unchanged()

    def _launch_up(self):
        self.failure_stage = "up"

        def mark_launch():
            self.up_may_have_started = True
            self.up_started_wall = datetime.now(timezone.utc)
            self.up_started_mono = self.commands.clock()

        args = ["bash", str(self.stage / "production-compose.sh"), "up", "-d",
                "--no-deps", "--no-build", "--pull", "never", "--force-recreate",
                "--wait", "--wait-timeout", "180", "backend"]
        self.commands.run(args, cap=210, extra_env={
            "PRODUCTION_ROOT": str(self.root),
            "PRODUCTION_STATE_DIR": str(self.runtime),
        }, before_start=mark_launch)
        self.up_completed = True

    def _creation_window(self, created, upper_wall, upper_mono):
        if self.up_started_wall is None or self.up_started_mono is None:
            raise Rejected("missing_up_window")
        elapsed_mono = upper_mono - self.up_started_mono
        elapsed_wall = (upper_wall - self.up_started_wall).total_seconds()
        if elapsed_mono < 0 or elapsed_wall < 0 or abs(elapsed_wall - elapsed_mono) > 2:
            raise Rejected("untrustworthy_creation_window")
        created_at = _recovery_time(created)
        if not self.up_started_wall <= created_at <= upper_wall:
            raise Rejected("replacement_created_outside_window")

    def _common_stop_identity(self, record, *, upper_wall=None, upper_mono=None):
        record = _recovery_object(record, "invalid_stop_candidate")
        cid = record.get("Id")
        if not isinstance(cid, str) or not re.fullmatch(r"[0-9a-f]{64}", cid):
            raise Rejected("invalid_stop_candidate")
        config = _recovery_object(record.get("Config"), "invalid_stop_candidate")
        labels = _recovery_object(config.get("Labels"), "invalid_stop_candidate")
        if (record.get("Image") != RECOVERY_IMAGE_ID
                or config.get("Image") != IMAGE + "@" + RECOVERY_DIGEST
                or labels.get("com.docker.compose.project") != "meet-production"
                or labels.get("com.docker.compose.service") != "backend"
                or labels.get("com.docker.compose.container-number") != "1"
                or labels.get("com.docker.compose.oneoff") != "False"
                or labels.get("org.opencontainers.image.revision") != RECOVERY_SOURCE
                or labels.get("org.opencontainers.image.version") != RECOVERY_VERSION
                or labels.get("org.opencontainers.image.source") != SOURCE
                or labels.get("com.docker.compose.project.working_dir") != self.old_projection["working_dir"]
                or labels.get("com.docker.compose.project.config_files") != self.old_projection["config_files"]):
            raise Rejected("unowned_stop_candidate")
        created = _recovery_string(record.get("Created"), "invalid_stop_candidate", nonempty=True)
        if upper_wall is not None:
            self._creation_window(created, upper_wall, upper_mono)
        return {
            "id": cid, "created": created,
            "replace_present": "com.docker.compose.replace" in labels,
            "replace": labels.get("com.docker.compose.replace"),
        }

    def _record_replacement_ownership(self, record, ids, upper_wall, upper_mono):
        if len(ids) != 1 or ids[0] != record.get("Id") or ids[0] == self.old_id:
            raise Rejected("replacement_ambiguous")
        proof = self._common_stop_identity(record, upper_wall=upper_wall, upper_mono=upper_mono)
        if proof["replace_present"]:
            if proof["replace"] != self.old_id:
                raise Rejected("replacement_lineage_mismatch")
        elif not (self.up_completed and self.old_id not in ids and self.unchanged() is None):
            raise Rejected("replacement_lineage_missing")
        self.owned_replacement = proof
        return proof

    def _compare_recovery(self, old, new):
        old_env, new_env = dict(old["env"]), dict(new["env"])
        if (old_env.pop("GEOCODER_ENABLED", None) != "true"
                or new_env.pop("GEOCODER_ENABLED", None) != "false"
                or old_env != new_env):
            raise Rejected("runtime_environment_changed")
        if any(not _recovery_exact_equal(old[key], new[key]) for key in (
                "image", "image_ref", "name", "network_id", "host", "mounts",
                "config", "labels", "network", "working_dir", "config_files")):
            raise Rejected("semantic_configuration_changed")
        if new["replace"] not in (None, old["id"]):
            raise Rejected("replacement_lineage_mismatch")

    def _validate_replacement(self):
        self.failure_stage = "replacement"
        upper_wall = datetime.now(timezone.utc)
        upper_mono = self.commands.clock()
        ids = self._backend_ids()
        if len(ids) != 1 or ids[0] == self.old_id:
            raise Rejected("replacement_ambiguous")
        new_record = self._backend_record(ids[0])
        self._record_replacement_ownership(new_record, ids, upper_wall, upper_mono)
        projection = _recovery_projection(
            new_record, stopped=False, model=self.candidate_model, image=self.image,
            config_hash=self.candidate_hash, flag="false", aliases=self.aliases,
            port=self.port, memory=self.memory)
        if projection["created"] != self.owned_replacement["created"]:
            raise Rejected("replacement_identity_changed")
        self._compare_recovery(self.old_projection, projection)
        self.new_id = projection["id"]
        self.healthy = True
        self.geocoder_off = projection["env"].get("GEOCODER_ENABLED") == "false"
        if not self.geocoder_off:
            raise Rejected("runtime_not_off")
        self.failure_stage = "preservation"
        if self._postgres_snapshot() != self.postgres_before:
            raise Rejected("postgres_changed")
        self.postgres_preserved = True
        self.unchanged()

    def _stop_target(self, ids, record, *, discovery_wall, discovery_mono):
        if not self.lock_held or self.published_state != "published":
            raise Rejected("stop_not_admitted")
        common = self._common_stop_identity(record)
        created = common["created"]
        if not self.up_may_have_started:
            if ids != [self.old_id] or common["id"] != self.old_id or created != self.old_created:
                raise Rejected("old_container_not_owned")
            return common["id"], record["State"]["Running"] is True, False
        if common["id"] == self.old_id:
            if ids != [self.old_id] or created != self.old_created:
                raise Rejected("old_container_not_owned")
            return common["id"], record["State"]["Running"] is True, True
        if self.owned_replacement is not None:
            proof = self.owned_replacement
            if (ids != [proof["id"]] or common["id"] != proof["id"]
                    or created != proof["created"]
                    or common["replace_present"] != proof["replace_present"]
                    or common["replace"] != proof["replace"]):
                raise Rejected("recorded_replacement_changed")
            return common["id"], record["State"]["Running"] is True, False
        if (len(ids) != 1 or ids[0] != common["id"] or common["id"] == self.old_id
                or common["replace_present"] is not True or common["replace"] != self.old_id):
            raise Rejected("ambiguous_replacement_unowned")
        self._creation_window(created, discovery_wall, discovery_mono)
        self.owned_replacement = common
        return common["id"], record["State"]["Running"] is True, True

    def _failure_stop(self, deadline):
        try:
            self.commands.reap_by(min(deadline, self.commands.clock() + 2))
        except BaseException:
            self.stop = "unknown" if self.published_state != "not_published" else self.stop
            return
        if (not self.lock_held or self.published_state not in ("published", "unknown")
                or self.consumed_state == "not_consumed"):
            if self.published_state in ("published", "unknown"):
                self.stop = "unknown"
            return
        if not isinstance(self.commands, RecoveryCommands):
            self.stop = "unknown"
            return
        if deadline - self.commands.clock() < 28:
            self.stop = "unknown"
            if self.up_may_have_started and not self.up_completed:
                self.failure_stage = "up_completion_unknown"
            return
        try:
            ids_raw = self.commands.failure_step([
                "docker", "ps", "-a", "--no-trunc", "-q",
                "--filter", "label=com.docker.compose.project=meet-production",
                "--filter", "label=com.docker.compose.service=backend"], 2, cleanup_reserve=1)
            ids = ids_raw.splitlines()
            if len(ids) != 1 or not re.fullmatch(rb"[0-9a-f]{64}", ids[0]):
                self.stop = "unknown"
                if self.up_may_have_started and not self.up_completed:
                    self.failure_stage = "up_completion_unknown"
                return
            cid = ids[0].decode("ascii")
            raw = self.commands.failure_step(["docker", "inspect", cid], 3, cleanup_reserve=2)
            discovery_wall = datetime.now(timezone.utc)
            discovery_mono = self.commands.clock()
            record = one_record(raw)
            target, running, ambiguous = self._stop_target(
                [cid], record, discovery_wall=discovery_wall, discovery_mono=discovery_mono)
            self.new_id = target if target != self.old_id else None
            if running:
                if deadline - self.commands.clock() < 23:
                    self.stop = "unknown"
                    return
                self.commands.failure_step(
                    ["docker", "stop", "--time", "10", target], 20, cleanup_reserve=2)
                self.stop = "command_completed"
            else:
                self.stop = "unknown"
            readback = one_record(self.commands.failure_step(["docker", "inspect", target],
                                                               2, cleanup_reserve=1))
            state = _recovery_object(_recovery_required(readback, "State", "stop_readback_unknown"),
                                     "stop_readback_unknown")
            if (readback.get("Id") != target or state.get("Status") != "exited"
                    or state.get("Running") is not False or state.get("Paused") is not False
                    or state.get("Restarting") is not False or state.get("Dead") is not False):
                self.stop = "unknown"
            elif running:
                self.stop = "verified_stopped"
            else:
                self.stop = "observed_stopped"
            if ambiguous:
                self.failure_stage = "up_completion_unknown"
                self.stop = self.stop if self.stop in ("verified_stopped", "observed_stopped") else "unknown"
        except BaseException:
            if self.up_may_have_started and not self.up_completed:
                self.failure_stage = "up_completion_unknown"
            try:
                self.commands.reap_by(min(deadline, self.commands.clock() + 2))
            except BaseException:
                pass
            self.stop = "unknown"
        finally:
            if self.temporary is not None:
                try:
                    self.temporary.unlink()
                    self.temporary = None
                except OSError:
                    self.cleanup_failed = True

    def fail(self):
        if self.failure_entered:
            return
        self.failure_entered = True
        if isinstance(self.commands, RecoveryCommands):
            self.commands.begin_stop()
            deadline = min(self.commands.end, self.commands.clock() + 30)
        else:
            deadline = time.monotonic() + 30
        try:
            self._failure_stop(deadline)
        except BaseException:
            self.stop = "unknown" if self.published_state != "not_published" else "not_attempted"
        if self.temporary is not None:
            try:
                self.temporary.unlink()
                self.temporary = None
            except OSError:
                self.cleanup_failed = True

    def execute(self):
        state_fd = lock_fd = -1
        self.parent = -1
        outcome = "rejected"
        try:
            self.parent = directory(self.root)
            state_fd = directory(self.state)
            lock_fd, _, _ = private_file(state_fd, ".deploy.lock", deployment_lock=True)
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.lock_held = True
            self.failure_stage = "receipt"
            self._load_admission()
            self.failure_stage = "candidate"
            candidate = self._write_candidate()
            if self.temporary.read_bytes() != candidate:
                raise Rejected("candidate_changed")
            self.failure_stage = "publication"
            self._publish_candidate()
            self._launch_up()
            self._validate_replacement()
            self.cleanup()
            self.commands.remaining(1)
            self.committed = True
            outcome = "committed"
        except BaseException as error:
            if self.failure_stage not in RECOVERY_FAILURE_STAGES:
                self.failure_stage = "input"
            elif isinstance(error, Rejected) and self.failure_stage == "receipt":
                self.failure_stage = "receipt"
            try:
                self.fail()
            except BaseException:
                self.stop = "unknown" if self.published_state != "not_published" else "not_attempted"
            if self.consumed_state != "not_consumed" or self.published_state != "not_published" or self.cleanup_failed:
                outcome = "manual_intervention_required"
            else:
                outcome = "rejected"
        finally:
            self.lock_held = False
            for fd in (lock_fd, state_fd, self.parent):
                if fd >= 0:
                    try:
                        os.close(fd)
                    except OSError:
                        self.cleanup_failed = True
        if self.committed and not self.cleanup_failed:
            return self._recover_result("committed")
        if self.cleanup_failed and outcome == "committed":
            outcome = "manual_intervention_required"
        return self._recover_result(outcome)


def main():
    activation = None
    recovery = None
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if os.geteuid() != 0:
            raise Rejected("root_required")
        if len(sys.argv) == 6:
            approved = Approved(*sys.argv[1:])
            activation = Activation(approved)
            commands = activation.commands
        elif len(sys.argv) == 10 and sys.argv[1] == "recover-stopped-v3-off":
            raw_admission = sys.stdin.buffer.read(2049)
            if len(raw_admission) > 2048:
                raise Rejected("recovery_admission_budget")
            recovery = StoppedV3Recovery(
                source=sys.argv[2], digest=sys.argv[3], image_id=sys.argv[4],
                version=sys.argv[5], run_key=sys.argv[6], tooling_sha=sys.argv[7],
                run_id=sys.argv[8], run_attempt=sys.argv[9], admission=raw_admission)
            commands = recovery.commands
        else:
            raise Rejected("invalid_cli")

        def interrupted(_number, _frame):
            raise Rejected("activation_interrupted")
        for number in SIGNALS:
            signal.signal(number, interrupted)
        signal.setitimer(signal.ITIMER_REAL, commands.remaining(270))
        result = recovery.execute() if recovery is not None else activation.execute()
        signal.setitimer(signal.ITIMER_REAL, 0)
        print(json.dumps(result, separators=(",", ":")))
        return 0 if result["outcome"] == "committed" else 1
    except BaseException:
        if recovery is not None:
            print(json.dumps(recovery._recover_result(
                "manual_intervention_required"
                if recovery.consumed_state != "not_consumed"
                or recovery.published_state != "not_published"
                else "rejected"), separators=(",", ":")))
            return 1
        if len(sys.argv) == 10 and sys.argv[1] == "recover-stopped-v3-off":
            try:
                run_id = sys.argv[8] if re.fullmatch(r"[1-9][0-9]{0,19}", sys.argv[8]) else "1"
            except BaseException:
                run_id = "1"
            result = {
                "incident": RECOVERY_INCIDENT, "run_id": run_id, "run_attempt": 1,
                "old_backend_id": None, "new_backend_id": None, "outcome": "rejected",
                "consumed": "not_consumed", "published": "not_published",
                "stop": "not_attempted", "geocoder_off": None, "healthy": None,
                "postgres_preserved": None, "failure_stage": "input",
            }
            print(json.dumps(result, separators=(",", ":")))
            return 1
        published = activation is not None and activation.published
        print(json.dumps({"outcome": "manual_intervention_required" if published else "rejected",
                          "published": published, "stop": "unknown" if published else "not_attempted"}))
        return 1
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


if __name__ == "__main__":
    sys.exit(main())
