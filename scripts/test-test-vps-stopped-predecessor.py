#!/usr/bin/env python3
"""Offline ordinary-deploy contracts. Fake Docker/HTTP, real coordinator/helpers."""
import sys

sys.dont_write_bytecode = True

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "stopped", SCRIPTS / "test-vps-stopped-predecessor.py")
stopped = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stopped)
INDEX = (SCRIPTS / "fixtures/selected-platform/image-index.json").read_bytes().rstrip(b"\n")
TARGET_ID = "sha256:" + hashlib.sha256(INDEX).hexdigest()
PREFIX = "ghcr.io/nickolaymamonov/meet-backend-v3@"
TARGET = PREFIX + TARGET_ID
OLD_IMAGE = "sha256:" + "a" * 64
OLD_REF = PREFIX + "sha256:" + "b" * 64
OLD = "c" * 64
NEW = "d" * 64
REVISION = "e" * 40
TARGET_REVISION = "f" * 40
HASH = "1" * 64


def fixture_bundle(endpoint="meetings"):
    env = {
        "BACKEND_IMAGE": OLD_REF, "BACKEND_REVISION": REVISION, "BACKEND_VERSION": "1.5.2",
        "GEOCODER_ENABLED": "false", "LOCATIONIQ_KEY": "FICTIONAL_KEY",
        "TIMEPAD_ENABLED": "false", "TIMEPAD_TOKEN": "FICTIONAL_TOKEN",
        "APP_PUSH_PROVIDER_ENABLED": "false", "APP_PUSH_DISCOVERY_ENABLED": "false",
        "APP_PUSH_DISPATCH_ENABLED": "false", "APP_PUSH_DIAGNOSTIC_ENABLED": "false",
        "APP_PUSH_MAINTENANCE_ENABLED": "false", "APP_PUSH_PROJECT_ID": "meeting-1d258",
        "APP_PUSH_CREDENTIALS_FILE": "", "DB_HOST": "postgres", "DB_PORT": "5432",
        "DB_NAME": "meet", "DB_USERNAME": "meet", "DB_PASSWORD": "FICTIONAL_PASSWORD",
        "APP_JWT_SECRET": "FICTIONAL_JWT", "APP_STORAGE_BASE_URL": "https://fixture.invalid",
        "SPRING_PROFILES_ACTIVE": "prod", "SERVER_PORT": "8080",
        "APP_STORAGE_UPLOAD_DIR": "/data/uploads", "TIMEPAD_ASSET_BASE_URL": "",
    }
    labels = {"org.opencontainers.image.source": stopped.SOURCE,
              "org.opencontainers.image.revision": REVISION,
              "org.opencontainers.image.version": "1.5.2"}
    image = {"Id": OLD_IMAGE, "Os": "linux", "Architecture": "amd64",
             "RepoDigests": [OLD_REF], "Config": {
                 "Labels": labels, "Env": ["PATH=/usr/bin:/bin"], "User": "10001:10001",
                 "Entrypoint": ["java", "-jar", "app.jar"], "Cmd": None}}
    test = ["CMD", "curl", "--fail", "--silent", "--show-error",
            "http://127.0.0.1:8080/" + endpoint]
    backend = {
        "Id": OLD, "Name": "/meet-production-backend-1",
        "Created": "2026-12-01T10:00:00Z", "Image": OLD_IMAGE,
        "Config": {
            "Image": OLD_REF, "Labels": labels | {
                "com.docker.compose.project": "meet-production",
                "com.docker.compose.service": "backend", "com.docker.compose.config-hash": HASH},
            "Env": image["Config"]["Env"] + [f"{k}={v}" for k, v in env.items()],
            "User": "10001:10001", "Entrypoint": ["java", "-jar", "app.jar"], "Cmd": None,
            "StopTimeout": 30,
            "Healthcheck": {"Test": test, "Interval": 30000000000, "Timeout": 5000000000,
                            "StartPeriod": 30000000000, "Retries": 3}},
        "State": {"Status": "exited", "Running": False, "Paused": False,
                  "Restarting": False, "Dead": False, "ExitCode": 143,
                  "StartedAt": "2026-12-01T10:01:00Z", "FinishedAt": "2026-12-02T10:00:00Z"},
        "HostConfig": {
            "ReadonlyRootfs": True, "Init": True, "Privileged": False, "CapAdd": None,
            "Devices": [], "PidMode": "", "IpcMode": "private",
            "RestartPolicy": {"Name": "unless-stopped"}, "LogConfig": {
                "Type": "local", "Config": {"max-size": "10m", "max-file": "5"}},
            "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges:true"],
            "Tmpfs": {"/tmp": ""}, "Memory": 805306368, "NetworkMode": "meet-production_default",
            "PortBindings": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8080"}]}},
        "NetworkSettings": {"Networks": {"meet-production_default": {
            "NetworkID": "6" * 64, "IPAMConfig": None, "Links": None, "DriverOpts": None,
            "Aliases": ["meet-production-backend-1", "backend"],
            "EndpointID": "", "IPAddress": "", "IPPrefixLen": 0, "Gateway": "",
            "MacAddress": "", "IPv6Gateway": "", "GlobalIPv6Address": "",
            "GlobalIPv6PrefixLen": 0}}, "Ports": {}},
        "Mounts": [{"Type": "volume", "Name": "meet-production_uploads_data",
                    "Source": "/var/lib/docker/volumes/meet-production_uploads_data/_data",
                    "Destination": "/data/uploads", "RW": True}],
    }
    postgres = {
        "Id": "3" * 64, "Created": "2026-11-01T00:00:00Z", "Image": "sha256:" + "4" * 64,
        "State": {"Running": True, "Health": {"Status": "healthy"},
                  "StartedAt": "2026-11-01T00:01:00Z"},
        "Config": {"Labels": {"com.docker.compose.project": "meet-production",
                             "com.docker.compose.service": "postgres"}},
        "HostConfig": {"PortBindings": {}},
        "Mounts": [{"Type": "volume", "Name": "meet-production_postgres_data",
                    "Destination": "/var/lib/postgresql/data", "RW": True}],
        "NetworkSettings": {"Networks": {"meet-production_default": {}}},
    }
    service = {
        "image": OLD_REF, "environment": env, "user": "10001:10001", "pull_policy": "never",
        "read_only": True, "init": True, "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"], "restart": "unless-stopped",
        "logging": {"driver": "local", "options": {"max-size": "10m", "max-file": "5"}},
        "mem_limit": 805306368, "tmpfs": ["/tmp"],
        "stop_grace_period": "30s",
        "healthcheck": {"test": test, "interval": "30s", "timeout": "5s",
                        "start_period": "30s", "retries": 3},
        "ports": [{"host_ip": "127.0.0.1", "published": "8080", "target": 8080, "protocol": "tcp"}],
        "networks": {"default": None},
        "volumes": [{"type": "volume", "source": "uploads_data", "target": "/data/uploads"}],
    }
    return {
        "backend": [backend], "postgres": [postgres], "image": [image],
        "configHash": HASH, "environment": [f"{k}={v}" for k, v in env.items()],
        "rendered": {"services": {"backend": service, "postgres": {}},
                     "networks": {"default": {"name": "meet-production_default"}},
                     "volumes": {name: {"name": "meet-production_" + name}
                                 for name in ("uploads_data", "postgres_data")}},
        "volumes": [{"Name": "meet-production_" + name, "Driver": "local", "Options": None,
                     "Mountpoint": "/var/lib/docker/volumes/meet-production_" + name + "/_data",
                     "CreatedAt": "2026-11-01T00:00:00Z"}
                    for name in ("uploads_data", "postgres_data")],
    }


class AdmissionTests(unittest.TestCase):
    def test_mount_order_canonicalization_preserves_all_values(self):
        bundle = fixture_bundle()
        mounts = bundle["backend"][0]["Mounts"]
        mounts.append({"Type": "tmpfs", "Destination": "/tmp", "RW": True,
                       "Options": {"fictional": ["preserved", 1]}})
        baseline = stopped.admit(bundle)
        reversed_bundle = copy.deepcopy(bundle)
        reversed_bundle["backend"][0]["Mounts"].reverse()
        self.assertEqual(stopped.admit(reversed_bundle), baseline)
        self.assertEqual(bundle["backend"][0]["Mounts"], mounts)
        for field, value in (("Source", "/other"), ("Type", "bind"), ("RW", False),
                             ("Destination", "/elsewhere"), ("Options", {"changed": True}),
                             ("ExtraField", "changed")):
            changed = copy.deepcopy(bundle)
            changed["backend"][0]["Mounts"][1][field] = value
            with self.subTest(field=field):
                try:
                    self.assertNotEqual(stopped.admit(changed), baseline)
                except ValueError:
                    pass
        for invalid in (None, {}, [None], [{}],
                        [{"Destination": 1}], [{"Destination": ""}],
                        [mounts[0], mounts[0]]):
            with self.subTest(invalid=invalid):
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    stopped.canonical_inspect([{"Mounts": invalid}])
        record = {"Mounts": list(reversed(mounts)), "Other": ["b", "a"]}
        self.assertEqual(stopped.canonical_inspect([record]),
                         [{"Mounts": mounts, "Other": ["b", "a"]}])

    def test_bind_strings(self):
        bundle = fixture_bundle()
        bundle["configHash"] = "9" * 64
        backend = bundle["backend"][0]
        target = "/run/secrets/meet-firebase-service-account.json"
        source = "/fixture/credential.json"
        bundle["rendered"]["services"]["backend"]["volumes"].append(
            {"type": "bind", "source": source, "target": target, "read_only": True})
        backend["Mounts"].append(
            {"Type": "bind", "Source": source, "Destination": target, "RW": False})
        uploads = "meet-production_uploads_data:/data/uploads:rw"
        credential = f"{source}:{target}:ro"
        host = backend["HostConfig"]
        host["Binds"] = [uploads, credential]
        self.assertRegex(stopped.admit(bundle), r"^[0-9a-f]{64}$")
        mixed = copy.deepcopy(bundle)
        mixed_host = mixed["backend"][0]["HostConfig"]
        mixed_host["Binds"] = [uploads]
        typed_credential = {
            "Type": "bind", "Source": source, "Target": target, "ReadOnly": True}
        mixed_host["Mounts"] = [typed_credential]
        self.assertRegex(stopped.admit(mixed), r"^[0-9a-f]{64}$")
        for typed_entries in (
                [typed_credential, typed_credential],
                [dict(typed_credential, Source="/other")],
                [dict(typed_credential, ReadOnly=False)],
                [dict(typed_credential, VolumeOptions={})]):
            bad = copy.deepcopy(mixed)
            bad["backend"][0]["HostConfig"]["Mounts"] = typed_entries
            with self.assertRaises(ValueError):
                stopped.admit(bad)
        for entries in (
                [uploads.replace(":rw", ":ro"), credential],
                [uploads, credential.replace(":ro", ":rw")],
                [uploads, credential.replace(source, "/other")],
                [uploads, credential.replace(target, "/other")],
                [uploads, credential + ",z"], [uploads, credential + ",rprivate"],
                [uploads, credential + ",ro"], [uploads, credential, credential],
                [uploads, "malformed"], [uploads, None], credential, {},
                [uploads, credential.rsplit(":", 1)[0]]):
            with self.subTest(entries=entries):
                bad = copy.deepcopy(bundle)
                bad["backend"][0]["HostConfig"]["Binds"] = entries
                with self.assertRaises((ValueError, TypeError)):
                    stopped.admit(bad)
        for typed in (
                {"Type": "bind", "Source": source, "Target": target, "ReadOnly": True},
                {"Type": "bind", "Source": "/other", "Target": target, "ReadOnly": True}):
            bad = copy.deepcopy(bundle)
            bad["backend"][0]["HostConfig"]["Mounts"] = [typed]
            with self.assertRaises(ValueError):
                stopped.admit(bad)
        bad = copy.deepcopy(bundle)
        bad["backend"][0]["Mounts"][1]["RW"] = True
        with self.assertRaises(ValueError):
            stopped.admit(bad)
        reordered = copy.deepcopy(bundle)
        reordered["backend"][0]["HostConfig"]["Binds"].reverse()
        self.assertNotEqual(stopped.admit(bundle), stopped.admit(reordered))

    @unittest.skipUnless(sys.platform == "win32", "native Windows Compose serialization check")
    def test_actual_compose_config_without_daemon(self):
        docker = shutil.which("docker")
        if docker is None:
            self.skipTest("local Docker Compose CLI is unavailable")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            compose = root / "compose.yml"
            compose.write_bytes((SCRIPTS.parent / "docker-compose.production.yml").read_bytes())
            # Use the actual provider-disabled override emitted by the coordinator.
            override_text = (SCRIPTS / "deploy-test-vps-provider-release.sh").read_text().split(
                'cat >"$state/target-runtime.override.yml" <<\'YAML\'\n')[2].split("\nYAML", 1)[0]
            override = root / "runtime.yml"
            override.write_text(override_text)
            for endpoint in ("actuator/health/readiness", "meetings"):
                bundle = fixture_bundle(endpoint)
                (root / ".env.production").write_text("\n".join(bundle["environment"]) + "\n")
                args = [docker, "compose", "--project-directory", str(root), "--env-file",
                        str(root / ".env.production"), "-f", str(compose)]
                if endpoint == "meetings":
                    args += ["-f", str(override)]
                result = subprocess.run(args + ["config", "--format", "json"],
                                        capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr.decode())
                bundle["rendered"] = json.loads(result.stdout)
                config_hash = subprocess.run(args + ["config", "--hash", "backend"],
                                             capture_output=True, text=True, timeout=30)
                self.assertEqual(config_hash.returncode, 0, config_hash.stderr)
                self.assertRegex(config_hash.stdout.strip(), r"^backend [0-9a-f]{64}$")
                bundle["configHash"] = config_hash.stdout.split()[1]
                bundle["backend"][0]["Config"]["Labels"][
                    "com.docker.compose.config-hash"] = bundle["configHash"]
                self.assertEqual(len(stopped.admit(bundle)), 64)
                bundle["backend"][0]["Config"]["Labels"][
                    "com.docker.compose.config-hash"] = "9" * 64
                self.assertEqual(len(stopped.admit(bundle)), 64)

    def test_both_production_healthchecks_and_image_inherited_environment(self):
        for endpoint in ("meetings", "actuator/health/readiness"):
            self.assertEqual(len(stopped.admit(fixture_bundle(endpoint))), 64)

    def test_rejects_identity_state_environment_hardening_and_storage(self):
        mutations = [
            lambda b: b["backend"].append(copy.deepcopy(b["backend"][0])),
            lambda b: b["backend"][0]["State"].update(Status="created"),
            lambda b: b["backend"][0]["State"].update(Running=True),
            lambda b: b["backend"][0]["State"].update(Paused=True),
            lambda b: b["backend"][0]["Config"].update(Image=TARGET),
            lambda b: b["backend"][0]["Config"]["Labels"].update(
                {"com.docker.compose.config-hash": "invalid"}),
            lambda b: b["image"][0].update(Architecture="arm64"),
            lambda b: b["backend"][0]["Config"]["Env"].append("DB_PASSWORD=duplicate"),
            lambda b: b["environment"].append("UNMATCHED=setting"),
            lambda b: b["backend"][0]["HostConfig"].update(Privileged=True),
            lambda b: b["backend"][0]["HostConfig"].update(CapAdd=["SYS_ADMIN"]),
            lambda b: b["backend"][0]["HostConfig"].update(Memory=1),
            lambda b: b["backend"][0]["Config"]["Healthcheck"].update(
                Test=["CMD-SHELL", "true", "http://127.0.0.1:8080/meetings"]),
            lambda b: b["backend"][0]["Config"]["Healthcheck"].update(Retries=0),
            lambda b: b["backend"][0]["Config"]["Healthcheck"].update(Interval=1),
            lambda b: b["rendered"]["services"]["backend"]["healthcheck"].update(disable=True),
            lambda b: b["backend"][0]["HostConfig"]["PortBindings"]["8080/tcp"][0].update(
                HostIp="0.0.0.0"),
            lambda b: b["backend"][0]["NetworkSettings"].update(Networks={"foreign": {}}),
            lambda b: b["backend"][0]["Mounts"][0].update(Name="foreign"),
            lambda b: b["postgres"][0]["State"]["Health"].update(Status="unhealthy"),
            lambda b: b["postgres"][0]["Mounts"][0].update(Name="foreign"),
            lambda b: b["volumes"][0].update(Options={"device": "/foreign"}),
        ]
        for mismatch in (False, True):
            for index, mutate in enumerate(mutations):
                with self.subTest(case=index, mismatch=mismatch):
                    bundle = fixture_bundle()
                    if mismatch:
                        bundle["configHash"] = "9" * 64
                    mutate(bundle)
                    with self.assertRaises((ValueError, KeyError)):
                        stopped.admit(bundle)

    def test_hash_drift_requires_supported_semantic_equivalence(self):
        for endpoint in ("meetings", "actuator/health/readiness"):
            bundle = fixture_bundle(endpoint)
            original = stopped.admit(bundle)
            bundle["configHash"] = "9" * 64
            self.assertNotEqual(stopped.admit(bundle), original)
            bundle["backend"][0]["Config"]["Labels"][
                "com.docker.compose.config-hash"] = "8" * 64
            self.assertEqual(len(stopped.admit(bundle)), 64)
            bundle["backend"][0]["Config"]["StopTimeout"] = 10
            with self.assertRaises(ValueError):
                stopped.admit(bundle)
            bundle["rendered"]["services"]["backend"].pop("stop_grace_period")
            self.assertEqual(len(stopped.admit(bundle)), 64)

    def test_hash_drift_rejects_behavior_security_and_unknown_settings(self):
        # A matching hash retains the existing admission path, but is no longer
        # a substitute for these checks when the two hashes diverge.
        mutations = [
            ("Config", "StopTimeout", 31),
            ("Config", "WorkingDir", "/foreign"),
            ("Config", "StopSignal", "SIGKILL"),
            ("Config", "Hostname", "foreign"),
            ("Config", "Domainname", "foreign"),
            ("Config", "Tty", True),
            ("Config", "OpenStdin", True),
            ("Config", "ExposedPorts", {"9999/tcp": {}}),
            ("Config", "UnknownFutureConfig", False),
            ("HostConfig", "MemorySwap", -1),
            ("HostConfig", "MemorySwappiness", 0),
            ("HostConfig", "OomKillDisable", True),
            ("HostConfig", "PidsLimit", 50),
            ("HostConfig", "CpuQuota", 10000),
            ("HostConfig", "Runtime", "custom"),
            ("HostConfig", "CgroupnsMode", "host"),
            ("HostConfig", "UsernsMode", "host"),
            ("HostConfig", "MaskedPaths", []),
            ("HostConfig", "ReadonlyPaths", []),
            ("HostConfig", "Sysctls", {"net.ipv4.ip_forward": "1"}),
            ("HostConfig", "Dns", ["1.1.1.1"]),
            ("HostConfig", "ExtraHosts", ["foreign:127.0.0.1"]),
            ("HostConfig", "DeviceRequests", [{"Count": -1}]),
            ("HostConfig", "Binds", ["/foreign:/app"]),
            ("HostConfig", "ConsoleSize", [False, False]),
            ("HostConfig", "UnknownFutureHostSetting", False),
        ]
        for section, field, value in mutations:
            with self.subTest(section=section, field=field):
                bundle = fixture_bundle()
                bundle["configHash"] = "9" * 64
                bundle["backend"][0][section][field] = value
                with self.assertRaises(ValueError):
                    stopped.admit(bundle)
        unsupported = {
            "stop_signal": "SIGTERM", "privileged": False, "cap_add": [],
            "hostname": "foreign", "working_dir": "/app", "stdin_open": False,
            "tty": False, "dns": [], "sysctls": {}, "ulimits": {},
            "deploy": {}, "extends": {}, "secrets": [], "configs": [],
            "devices": [], "network_mode": "default", "pid": "private",
            "ipc": "private", "oom_kill_disable": False, "memswap_limit": 0,
            "cpu_quota": 0, "pids_limit": 0, "unknown_future_setting": None,
            "entrypoint": [], "command": [],
        }
        for field, value in unsupported.items():
            with self.subTest(rendered=field):
                bundle = fixture_bundle()
                bundle["configHash"] = "9" * 64
                bundle["rendered"]["services"]["backend"][field] = value
                with self.assertRaises(ValueError):
                    stopped.admit(bundle)
        nested = [
            lambda b: b["rendered"]["services"]["backend"]["healthcheck"].update(start_interval="5s"),
            lambda b: b["backend"][0]["Config"]["Healthcheck"].update(StartInterval=1),
            lambda b: b["backend"][0]["Config"]["Healthcheck"].update(StartInterval=False),
            lambda b: b["rendered"]["services"]["backend"]["ports"][0].update(app_protocol="http"),
            lambda b: b["rendered"]["services"]["backend"]["networks"].update(default={"aliases": ["foreign"]}),
            lambda b: b["rendered"]["networks"]["default"].update(driver_opts={"x": "y"}),
            lambda b: b["rendered"]["networks"]["default"].update(ipam={"config": [{"subnet": "10.0.0.0/8"}]}),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(Aliases=["backend", "foreign"]),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(Aliases=["backend"]),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(Aliases=[]),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].pop("Aliases"),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(DNSNames=["foreign"]),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(IPAMConfig={"IPv4Address": "10.0.0.2"}),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(DriverOpts={"foreign": "setting"}),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(MacAddress="02:00:00:00:00:01"),
            lambda b: b["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].update(UnknownFutureEndpoint=None),
            lambda b: b["backend"][0].update(Name="/foreign"),
            lambda b: b["image"][0]["Config"].update(Hostname="foreign"),
            lambda b: b["image"][0]["Config"].update(Domainname="foreign"),
            lambda b: b["image"][0]["Config"].update(AttachStdin=True),
            lambda b: b["image"][0]["Config"].update(AttachStdout=True),
            lambda b: b["image"][0]["Config"].update(AttachStderr=True),
            lambda b: b["rendered"]["services"]["backend"]["volumes"][0].update(volume={"nocopy": True}),
            lambda b: b["rendered"]["services"]["backend"]["volumes"][0].update(consistency="cached"),
            lambda b: b["rendered"]["volumes"]["uploads_data"].update(driver_opts={"device": "/foreign"}),
            lambda b: b["backend"][0]["Mounts"][0].update(Propagation="shared"),
            lambda b: b["backend"][0]["HostConfig"]["RestartPolicy"].update(MaximumRetryCount=3),
            lambda b: b["backend"][0]["HostConfig"]["RestartPolicy"].update(MaximumRetryCount=False),
            lambda b: b["backend"][0]["HostConfig"].update(Mounts=[{
                "Type": "volume", "Source": "meet-production_uploads_data",
                "Target": "/data/uploads", "VolumeOptions": {"Subpath": "foreign"}}]),
        ]
        for index, mutate in enumerate(nested):
            with self.subTest(nested=index):
                bundle = fixture_bundle()
                bundle["configHash"] = "9" * 64
                mutate(bundle)
                with self.assertRaises(ValueError):
                    stopped.admit(bundle)

    def test_hash_drift_supports_explicit_engine_defaults(self):
        bundle = fixture_bundle()
        bundle["configHash"] = "9" * 64
        backend = bundle["backend"][0]
        backend["Config"].update(
            WorkingDir="/app", StopSignal="SIGTERM", ExposedPorts={"8080/tcp": {}},
            Hostname=OLD[:12], AttachStdout=True, AttachStderr=True, Tty=False)
        bundle["image"][0]["Config"].update(
            WorkingDir="/app", StopSignal="SIGTERM", ExposedPorts={"8080/tcp": {}},
            Hostname="", Domainname="", AttachStdin=False, AttachStdout=False,
            AttachStderr=False)
        backend["HostConfig"].update(
            MemorySwap=1610612736, MemorySwappiness=None, PidsLimit=None,
            Runtime="runc", CgroupnsMode="private", ShmSize=67108864,
            CpuQuota=0, Dns=[], Sysctls={}, ConsoleSize=[0, 0], Mounts=[{
                "Type": "volume", "Source": "meet-production_uploads_data",
                "Target": "/data/uploads", "ReadOnly": False,
                "VolumeOptions": {"NoCopy": False}}])
        backend["NetworkSettings"]["Networks"]["meet-production_default"].update(
            IPAMConfig=None, Links=None, DriverOpts=None, GwPriority=0,
            NetworkID="6" * 64, EndpointID="", MacAddress="", IPAddress="",
            IPPrefixLen=0, Gateway="", IPv6Gateway="", GlobalIPv6Address="",
            GlobalIPv6PrefixLen=0, Aliases=["meet-production-backend-1", "backend"],
            DNSNames=["meet-production-backend-1", "backend", OLD[:12]])
        self.assertEqual(len(stopped.admit(bundle)), 64)
        backend["HostConfig"]["CpuQuota"] = False
        with self.assertRaises(ValueError):
            stopped.admit(bundle)

    def test_hash_drift_legacy_dynamic_endpoint_profile(self):
        bundle = fixture_bundle()
        bundle["configHash"] = "9" * 64
        endpoint = bundle["backend"][0]["NetworkSettings"]["Networks"]["meet-production_default"]
        endpoint.update(
            EndpointID="7" * 64, IPAddress="172.20.0.2", IPPrefixLen=16,
            Gateway="172.20.0.1", MacAddress="02:42:ac:14:00:02",
            Aliases=["backend", "meet-production-backend-1", OLD, OLD[:12]],
            DNSNames=["meet-production-backend-1", "backend", OLD[:12], OLD])
        self.assertEqual(len(stopped.admit(bundle)), 64)
        mutations = [
            {"MacAddress": "02:42:ac:14:00:03"},  # Valid MAC, wrong assigned IPv4.
            {"MacAddress": "06:42:ac:14:00:02"},  # Arbitrary/random MAC unsupported.
            {"IPAddress": "not-an-address"},
            {"IPAddress": "172.20.0.999"},
            {"IPPrefixLen": 0}, {"IPPrefixLen": 33}, {"IPPrefixLen": False},
            {"IPPrefixLen": "16"},
            {"IPAddress": "", "IPPrefixLen": 16},
            {"Gateway": "not-an-address"}, {"Gateway": "10.0.0.1"},
            {"Gateway": ""}, {"Gateway": "172.20.0.0"},
            {"Gateway": "172.20.255.255"}, {"Gateway": "172.20.0.2"},
            {"IPAddress": "172.20.0.0", "MacAddress": "02:42:ac:14:00:00"},
            {"IPAddress": "172.20.255.255", "MacAddress": "02:42:ac:14:ff:ff"},
            {"IPAddress": "", "IPPrefixLen": 0, "MacAddress": ""},
            {"IPAMConfig": {"IPv4Address": "172.20.0.2"}},
            {"EndpointID": "invalid"}, {"EndpointID": ""}, {"NetworkID": "invalid"},
            {"DNSNames": ["backend"]}, {"DNSNames": []},
            {"Aliases": ["backend", "meet-production-backend-1", "foreign"]},
            {"Aliases": ["backend", "meet-production-backend-1", "backend"]},
        ]
        for update in mutations:
            with self.subTest(update=update):
                changed = copy.deepcopy(bundle)
                changed["backend"][0]["NetworkSettings"]["Networks"][
                    "meet-production_default"].update(update)
                with self.assertRaises(ValueError):
                    stopped.admit(changed)
        for field in ("IPAMConfig", "Links", "DriverOpts"):
            changed = copy.deepcopy(bundle)
            changed["backend"][0]["NetworkSettings"]["Networks"][
                "meet-production_default"].pop(field)
            with self.assertRaises(ValueError):
                stopped.admit(changed)
        endpoint["MacAddress"] = ""
        endpoint["DNSNames"] = None
        self.assertEqual(len(stopped.admit(bundle)), 64)
        endpoint.pop("DNSNames")
        self.assertEqual(len(stopped.admit(bundle)), 64)
        bundle["backend"][0]["Name"] = "/meet-production_backend_1"
        endpoint["Aliases"] = ["backend", "meet-production_backend_1", OLD]
        self.assertEqual(len(stopped.admit(bundle)), 64)

    def test_witness_binds_both_hashes_whole_config_environment_and_inspect(self):
        for mismatch in (False, True):
            original = fixture_bundle()
            if mismatch:
                original["configHash"] = "9" * 64
            witness = stopped.admit(original)
            mutations = [
                lambda b: b.update(configHash="8" * 64),
                lambda b: b["backend"][0]["Config"]["Labels"].update(
                    {"com.docker.compose.config-hash": "7" * 64}),
                lambda b: b["environment"].reverse(),
                lambda b: b["rendered"]["services"]["postgres"].update(metadata="changed"),
                lambda b: b["backend"][0].update(RestartCount=1),
                lambda b: b["volumes"][0].update(CreatedAt="changed"),
            ]
            for mutate in mutations:
                bundle = copy.deepcopy(original)
                mutate(bundle)
                self.assertNotEqual(stopped.admit(bundle), witness)

    def test_matching_hash_keeps_prior_admission_profile(self):
        bundle = fixture_bundle()
        # This correction grants semantic fallback only for unequal hashes.
        # It does not impose the new bounded profile on existing matching ones.
        bundle["backend"][0]["Config"]["StopTimeout"] = 10
        bundle["rendered"]["services"]["backend"]["stop_signal"] = "SIGTERM"
        self.assertEqual(len(stopped.admit(bundle)), 64)
        bundle["configHash"] = "9" * 64
        with self.assertRaises(ValueError):
            stopped.admit(bundle)

    def test_witness_binds_created_storage_restart_but_not_pg_health_log(self):
        original = fixture_bundle()
        witness = stopped.admit(original)
        for target in ("backend", "postgres"):
            bundle = copy.deepcopy(original)
            bundle[target][0]["Created"] += "changed"
            self.assertNotEqual(stopped.admit(bundle), witness)
        original["postgres"][0]["State"]["Health"]["Log"] = [{"Output": "volatile"}]
        self.assertEqual(stopped.admit(original), witness)
        original["postgres"][0]["State"]["StartedAt"] += "changed"
        self.assertNotEqual(stopped.admit(original), witness)

    def test_cli_malformed_input_is_redacted(self):
        unsupported = fixture_bundle()
        unsupported["configHash"] = "9" * 64
        unsupported["rendered"]["services"]["backend"]["SECRET_UNKNOWN_FIELD"] = "FICTIONAL_SECRET"
        for data in (b'{"secret":"FICTIONAL_SECRET"}',
                     json.dumps(unsupported).encode()):
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "test-vps-stopped-predecessor.py")],
                input=data, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr.replace(b"\r\n", b"\n"),
                             b"stopped predecessor admission failed\n")
            self.assertEqual(result.stdout, b"")

    def test_workflow_dispatch_restrictions_and_default(self):
        if sys.platform != "linux":
            self.skipTest("workflow shell requires Linux")
        text = (SCRIPTS.parent / ".github/workflows/deploy-test-vps.yml").read_text()
        self.assertIn("stopped_predecessor:\n", text)
        section = text.split("      stopped_predecessor:\n", 1)[1].split(
            "      reconcile_failed_", 1)[0]
        self.assertIn("default: false", section)
        start = text.index("          STOPPED_PREDECESSOR=${STOPPED_PREDECESSOR-false}")
        end = text.index('          if [ "$RECONCILE_FAILED_40368479855_FORWARD" = true ]', start)
        shell = "\n".join(line[10:] for line in text[start:end].splitlines())
        base = dict(os.environ, FAILURE_POLICY="manual-stop", RUN_ROLLBACK_DRILL="false",
                    APPLY_PENDING_LOCATIONIQ_OFF="false",
                    RECONCILE_FAILED_40368479855_FORWARD="false", STOPPED_PREDECESSOR="true")
        for overrides, expected in (
            ({}, 0), ({"FAILURE_POLICY": "automatic-rollback"}, 1),
            ({"RUN_ROLLBACK_DRILL": "true"}, 1),
            ({"APPLY_PENDING_LOCATIONIQ_OFF": "true"}, 1),
            ({"RECONCILE_FAILED_40368479855_FORWARD": "true"}, 1),
            ({"STOPPED_PREDECESSOR": "yes"}, 1),
        ):
            result = subprocess.run(["bash", "-eu", "-c", shell], env=base | overrides,
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, expected, result.stderr.decode())

    def test_workflow_staging_and_ci_include_new_helpers(self):
        workflows = SCRIPTS.parent / ".github/workflows"
        stage = (workflows / "deploy-test-vps.yml").read_text().split(
            "      - name: Stage checksum-bound deployment tooling\n", 1)[1].split(
                "      - name:", 1)[0]
        self.assertIn("            scripts/test-vps-stopped-predecessor.py\n", stage)
        self.assertIn('sha256sum "${files[@]}" >SHA256SUMS', stage)
        self.assertIn('sudo python3 -B "$TOOLING_SCRIPTS/test-test-vps-stopped-predecessor.py"',
                      (workflows / "ci.yml").read_text())


FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, pathlib, re, sys
root = pathlib.Path(FIXTURE_ROOT)
args = sys.argv[1:]
data = json.loads((root / "data.json").read_text())
failure = data["failure"]
started = (root / "started").exists()
with (root / "trace").open("a") as out:
    out.write(json.dumps(args) + "\n")
backend = data["candidate"] if started else data["backend"][0]
postgres = data["postgres"][0]
if started and failure == "unhealthy":
    backend["State"]["Health"]["Status"] = "unhealthy"
if started and failure == "target-env":
    backend["Config"]["Env"].append("DB_PASSWORD=wrong")
if started and failure == "pg-restart":
    postgres["State"]["StartedAt"] = "changed"
if started and failure == "volume-drift":
    data["volumes"][0]["Mountpoint"] += "-changed"
def output(value):
    if "--format" not in args:
        if failure == "mount-order" and value is backend and not started:
            counter = root / "mount-inspections"
            count = int(counter.read_text()) + 1 if counter.exists() else 1
            counter.write_text(str(count))
            if count % 2:
                value["Mounts"].reverse()
        print(json.dumps([value]))
        return
    fmt = args[args.index("--format") + 1]
    if "range .Config.Env" in fmt:
        print("\n".join(value["Config"]["Env"]))
    elif "range .Mounts" in fmt:
        dest = "/data/uploads" if "/data/uploads" in fmt else "/var/lib/postgresql/data"
        for m in value["Mounts"]:
            if m["Destination"] == dest:
                print(m["Type"] + "|" + m.get("Name", ""))
    elif "range $port" in fmt:
        print("127.0.0.1:8080")
    elif "index .Config.Labels" in fmt:
        print(value["Config"]["Labels"][re.search(r'"([^"]+)"', fmt).group(1)])
    else:
        path = fmt.replace("{{json ", "").replace("{{", "").replace("}}", "").strip().lstrip(".")
        item = value
        for key in path.split("."):
            item = item[key]
        print(json.dumps(item) if fmt.startswith("{{json ") else
              str(item).lower() if isinstance(item, bool) else item)
if args[:1] == ["ps"]:
    assert args == ["ps", "-a", "-q", "--no-trunc", "--filter",
                    "label=com.docker.compose.project=meet-production", "--filter",
                    "label=com.docker.compose.service=backend"]
    count_file = root / "enumerations"
    count = int(count_file.read_text()) + 1 if count_file.exists() else 1
    count_file.write_text(str(count))
    if (failure == "drift" and count >= 2) or (failure == "late-drift" and count >= 6):
        data["backend"][0]["Created"] += "-changed"
        (root / "data.json").write_text(json.dumps(data))
    if count >= 6 and failure in ("late-current-hash", "late-stored-hash", "late-semantic"):
        if failure == "late-current-hash":
            data["configHash"] = "8" * 64
        elif failure == "late-stored-hash":
            data["backend"][0]["Config"]["Labels"]["com.docker.compose.config-hash"] = "7" * 64
        else:
            data["backend"][0]["Config"]["StopTimeout"] = 31
        (root / "data.json").write_text(json.dumps(data))
    if (failure == "file-drift" and count == 2) or (failure == "late-file-drift" and count == 6):
        path = root / "active/active-runtime.override.yml"
        new = path.with_suffix(".new")
        new.write_bytes(path.read_bytes())
        new.chmod(0o600)
        os.replace(new, path)
    if failure != "absent":
        print(backend["Id"])
    if failure == "ambiguous" or (failure == "late-ambiguous" and count >= 6):
        print("9" * 64)
elif args[:2] == ["image", "inspect"]:
    output(data["image"][0] if args[2] in (
        data["image"][0]["Id"], data["backend"][0]["Config"]["Image"]) else data["targetImage"])
elif args[:1] == ["inspect"]:
    output(postgres if args[1] == postgres["Id"] else backend)
elif args[:2] == ["volume", "inspect"]:
    print(json.dumps(data["volumes"]))
elif args[:1] == ["exec"]:
    if not started and not backend["State"]["Running"]:
        (root / "illegal-stopped-probe").touch()
        sys.exit(92)
    assert args[1] == backend["Id"]
    if failure == "upload" and args[-1] == "test -w /data/uploads":
        sys.exit(1)
    if args[-2:] in (["id", "-u"], ["id", "-g"]):
        print("10001")
elif args[:1] == ["port"]:
    assert args[1] == postgres["Id"]
elif args[:1] == ["compose"]:
    operation = next(a for a in args if a in ("ps", "config", "up", "port", "stop"))
    if operation == "ps":
        if args[-1] == "postgres":
            print(postgres["Id"])
        elif started or "-a" in args or backend["State"]["Running"]:
            print(backend["Id"])
    elif operation == "config":
        if "--hash" in args:
            print("backend " + data["configHash"])
        else:
            rendered = data["rendered"]
            if os.environ.get("BACKEND_IMAGE") == data["targetImage"]["RepoDigests"][0] or started:
                rendered["services"]["backend"]["image"] = data["targetImage"]["RepoDigests"][0]
                rendered["services"]["backend"]["environment"] = dict(
                    item.split("=", 1) for item in data["candidate"]["Config"]["Env"])
            print(json.dumps(rendered))
    elif operation == "port":
        print("127.0.0.1:8080")
    elif operation == "up":
        assert args[args.index("up"):] == [
            "up", "-d", "--no-deps", "--no-build", "--pull", "never",
            "--force-recreate", "--wait", "--wait-timeout", "180", "backend"]
        if failure == "up-before-create":
            sys.exit(1)
        (root / "started").touch()
        if failure == "recreate":
            sys.exit(1)
    elif operation == "stop":
        assert args[-2:] == ["stop", "backend"]
        if failure == "stop":
            sys.exit(1)
else:
    sys.exit(96)
'''

FAKE_CURL = r'''#!/usr/bin/env python3
import json, pathlib, sys
root = pathlib.Path(FIXTURE_ROOT)
data = json.loads((root / "data.json").read_text())
if not (root / "started").exists() and not data["backend"][0]["State"]["Running"]:
    (root / "illegal-stopped-probe").touch()
    sys.exit(92)
args = sys.argv[1:]
with (root / "http-trace").open("a") as out:
    out.write(json.dumps(args) + "\n")
failure = data["failure"]
if failure in ("public", "stop"):
    sys.exit(1)
url = next(a for a in args if a.startswith("http"))
if "--dump-header" in args:
    print("HTTP/1.1 308 Permanent Redirect\r\nLocation: https://fixture.invalid/meetings\r\n\r\n308", end="")
elif "--write-out" in args:
    print("403" if "/admin/" in url else "404" if "/actuator" in url else "[]\n200", end="")
else:
    print("[]")
'''


@unittest.skipUnless(sys.platform == "linux" and os.geteuid() == 0,
                     "runtime fixtures require root Linux; admission tests are portable")
class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/root")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("app", "active", "states", "credentials", "tooling/scripts", "bin"):
            (self.root / name).mkdir(parents=True, mode=0o700, exist_ok=True)

    def write(self, name, data, mode=0o600):
        path = self.root / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        path.chmod(mode)
        return path

    def run_deploy(self, failure="", endpoint="meetings", options=None, workflow=False,
                   enabled=False, healthy=False, hash_drift=False):
        data = fixture_bundle(endpoint)
        if hash_drift:
            data["configHash"] = "9" * 64
        if healthy:
            data["backend"][0]["State"].update(
                Running=True, Status="running", Health={"Status": "healthy"}, FinishedAt="")
        env = data["rendered"]["services"]["backend"]["environment"]
        if enabled:
            env["APP_PUSH_PROVIDER_ENABLED"] = "true"
            env["APP_PUSH_CREDENTIALS_FILE"] = "/run/secrets/meet-firebase-service-account.json"
            credential = self.write("credentials/firebase-service-account.json", json.dumps({
                "type": "service_account", "project_id": "meeting-1d258",
                "client_email": "fictional@example.invalid", "client_id": "fictional",
                "private_key_id": "fictional", "private_key":
                "-----BEGIN PRIVATE KEY-----\nfictional\n-----END PRIVATE KEY-----",
                "token_uri": "https://example.invalid/token"}), 0o440)
            os.chown(credential, 0, 10001)
            data["backend"][0]["Mounts"].append({
                "Type": "bind", "Source": str(credential), "RW": False,
                "Destination": env["APP_PUSH_CREDENTIALS_FILE"]})
            data["rendered"]["services"]["backend"]["volumes"].append({
                "type": "bind", "source": str(credential), "read_only": True,
                "target": env["APP_PUSH_CREDENTIALS_FILE"], "bind": {"create_host_path": False}})
            data["backend"][0]["HostConfig"]["Binds"] = [
                "meet-production_uploads_data:/data/uploads:rw",
                f"{credential}:{env['APP_PUSH_CREDENTIALS_FILE']}:ro"]
        data["environment"] = [f"{k}={v}" for k, v in env.items()]
        data["backend"][0]["Config"]["Env"] = ["PATH=/usr/bin:/bin"] + data["environment"]
        initial_env = "\n".join(data["environment"]) + "\n"
        self.write("app/.env.production", initial_env)
        compose_bytes = (SCRIPTS.parent / "docker-compose.production.yml").read_bytes()
        self.write("app/docker-compose.production.yml", compose_bytes)
        self.write("active/active-compose.yml", compose_bytes)
        self.write("active/active-runtime.override.yml", "services: {backend: {}}\n")
        self.write("tooling/docker-compose.production.yml", compose_bytes)
        self.write("tooling/image-index.json", INDEX)
        for name in (
            "deploy-test-vps-provider-release.sh", "test-vps-provider-credential.py",
            "test-vps-runtime-invariants.sh", "test-vps-stopped-predecessor.py",
            "test_vps_file_trust.py", "test_vps_state_admission.py",
            "test-vps-locationiq-pending-off.py", "configure-test-vps-locationiq.py",
            "production-compose.sh", "update-production-release.sh", "production-config-digest.sh",
        ):
            text = (SCRIPTS / name).read_text()
            text = text.replace("/var/lib/meet-production/credentials", str(self.root / "credentials"))
            text = text.replace("/var/lib/meet-production", str(self.root / "active"))
            text = text.replace("/opt/meet-backend", str(self.root / "app"))
            self.write("tooling/scripts/" + name, text, 0o755)
        candidate = copy.deepcopy(data["backend"][0])
        candidate.update(Id=NEW, Image=TARGET_ID)
        candidate["Config"].update(Image=TARGET)
        candidate["Config"]["Env"] = [
            line.replace(OLD_REF, TARGET).replace(REVISION, TARGET_REVISION).replace(
                "BACKEND_VERSION=1.5.2", "BACKEND_VERSION=1.6.0")
            for line in candidate["Config"]["Env"]]
        candidate["Config"]["Labels"].update({
            "org.opencontainers.image.revision": TARGET_REVISION,
            "org.opencontainers.image.version": "1.6.0", "com.docker.compose.config-hash": "2" * 64})
        candidate["Config"]["Healthcheck"]["Test"][-1] = "http://127.0.0.1:8080/meetings"
        candidate["State"].update(Running=True, Status="running", Health={"Status": "healthy"},
                                  StartedAt="2026-12-12T00:00:00Z", FinishedAt="")
        target_image = copy.deepcopy(data["image"][0])
        target_image.update(Id=TARGET_ID, RepoDigests=[TARGET])
        target_image["Config"]["Labels"].update({
            "org.opencontainers.image.revision": TARGET_REVISION,
            "org.opencontainers.image.version": "1.6.0"})
        data.update(candidate=candidate, targetImage=target_image, failure=failure)
        if failure == "env":
            data["backend"][0]["Config"]["Env"].remove("GEOCODER_ENABLED=false")
        elif failure == "running":
            data["backend"][0]["State"].update(Running=True, Status="running")
        elif failure in ("config", "hash-drift", "late-current-hash",
                         "late-stored-hash", "late-semantic"):
            data["configHash"] = "9" * 64
            if failure == "config":
                data["backend"][0]["Config"]["StopTimeout"] = 10
        elif failure == "postgres":
            data["postgres"][0]["State"]["Health"]["Status"] = "unhealthy"
        elif failure == "healthcheck":
            data["backend"][0]["Config"]["Healthcheck"]["Test"] = ["CMD", "true"]
        self.write("data.json", json.dumps(data))
        for name, script in (("docker", FAKE_DOCKER), ("curl", FAKE_CURL)):
            self.write("bin/" + name, script.replace("FIXTURE_ROOT", repr(str(self.root))), 0o755)
        args = [
            "bash", str(self.root / "tooling/scripts/deploy-test-vps-provider-release.sh"),
            "--root", str(self.root / "app"), "--base-compose",
            str(self.root / "tooling/docker-compose.production.yml"),
            "--image", TARGET, "--revision", TARGET_REVISION, "--version", "1.6.0",
            "--run-key", "123456789-1", "--public-url", "https://fixture.invalid",
        ] + (options if options is not None else [
            "--mode", "deploy", "--failure-policy", "manual-stop", "--stopped-predecessor"])
        process_env = dict(os.environ, PATH=str(self.root / "bin") + ":" + os.environ["PATH"],
                           TEST_VPS_STATE_ROOT=str(self.root / "states"), PYTHONDONTWRITEBYTECODE="1")
        for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "MEE_SMTP_FAKE_REMOTE",
                     "PRODUCTION_STATE_DIR", "RUNTIME_BASE_COMPOSE", "RUNTIME_USE_REVIEWED_COMPOSE"):
            process_env.pop(name, None)
        if workflow:
            text = (SCRIPTS.parent / ".github/workflows/deploy-test-vps.yml").read_text()
            step = text.split("      - name: Deploy selected release successfully\n", 1)[1]
            body = step.split("      - name:", 1)[0].split("        run: |\n", 1)[1]
            body = "\n".join(line[10:] for line in body.splitlines())
            self.write("bin/ssh", """#!/usr/bin/env python3
import subprocess,sys
assert sys.argv[1:4] == ["-F", "OFFLINE_ONLY", "test-vps"]
sys.exit(subprocess.call(["bash"] + sys.argv[4:]))
""", 0o755)
            process_env.update(
                SSH_CONFIG="OFFLINE_ONLY", REMOTE_TOOLING=str(self.root / "tooling"),
                PATH_ON_HOST=str(self.root / "app"), IMAGE=PREFIX.removesuffix("@"),
                DIGEST=TARGET_ID, SOURCE_SHA=TARGET_REVISION, VERSION="1.6.0",
                GITHUB_RUN_ID="123456789", GITHUB_RUN_ATTEMPT="1",
                FAILURE_POLICY="manual-stop", PUBLIC_URL="https://fixture.invalid",
                STOPPED_PREDECESSOR="true", APPLY_PENDING_LOCATIONIQ_OFF="false",
                RECONCILE_FAILED_40368479855_FORWARD="false", RUNNER_TEMP=str(self.root),
                TARGET_IMAGE_ID=TARGET_ID, GITHUB_ENV=str(self.root / "github-env"))
            args = ["bash", "-c", body]
        result = subprocess.run(args, env=process_env, capture_output=True, timeout=180)
        self.trace = [json.loads(line) for line in (self.root / "trace").read_text().splitlines()
                      ] if (self.root / "trace").exists() else []
        self.assertFalse((self.root / "illegal-stopped-probe").exists())
        self.assertFalse(any(arg in ("start", "restart", "down", "rm", "-v")
                             for command in self.trace for arg in command))
        for secret in (b"FICTIONAL_KEY", b"FICTIONAL_PASSWORD", b"FICTIONAL_TOKEN"):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return result, initial_env

    def test_workflow_success_uses_real_healthy_target_checks(self):
        result, _ = self.run_deploy(workflow=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"deployment=completed", result.stdout)
        self.assertEqual(len([c for c in self.trace if "up" in c]), 1)
        self.assertGreaterEqual(len([c for c in self.trace if c[:1] == ["exec"]]), 6)
        self.assertTrue((self.root / "http-trace").exists())
        self.assertFalse((self.root / "states/.provider-transaction.current").exists())
        terminal = json.loads((self.root / "states/123456789-1-final-deploy/terminal.json").read_text())
        self.assertEqual(terminal["outcome"], "committed")

    def test_readiness_predecessor_and_enabled_credential_semantics(self):
        result, _ = self.run_deploy(
            endpoint="actuator/health/readiness", enabled=True, hash_drift=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b'"providerEnabled":true', result.stdout)
        self.assertTrue((self.root / "credentials/firebase-service-account.json").exists())

    def test_mount_order_changes_pass_every_stopped_recheck(self):
        result, _ = self.run_deploy("mount-order", enabled=True, hash_drift=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"deployment=completed", result.stdout)
        self.assertGreater(int((self.root / "mount-inspections").read_text()), 6)

    def test_semantically_equal_hash_drift_reaches_unchanged_target_checks(self):
        result, _ = self.run_deploy("hash-drift", workflow=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"deployment=completed", result.stdout)
        self.assertEqual(len([c for c in self.trace if "up" in c]), 1)
        self.assertTrue(any(c[:2] == ["exec", NEW] for c in self.trace))
        self.assertTrue((self.root / "http-trace").exists())

    def test_existing_healthy_ordinary_route_without_optin(self):
        result, _ = self.run_deploy(healthy=True, options=[
            "--mode", "deploy", "--failure-policy", "manual-stop"])
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b"deployment=completed", result.stdout)
        self.assertFalse(any(c[:1] == ["ps"] for c in self.trace))
        self.assertTrue(any(c[:2] == ["exec", OLD] for c in self.trace))
        self.assertTrue(any(c[:2] == ["exec", NEW] for c in self.trace))

    def test_reject_before_mutation(self):
        for failure in ("absent", "ambiguous", "env", "running", "config", "postgres",
                        "healthcheck", "drift", "file-drift"):
            with self.subTest(failure=failure):
                self.setUp()
                result, initial_env = self.run_deploy(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any("up" in c or "stop" in c or "exec" in c for c in self.trace))
                self.assertEqual((self.root / "app/.env.production").read_text(), initial_env)
                self.assertFalse((self.root / "states/123456789-1-final-deploy").exists())

    def test_target_failures_never_rollback_or_restart_old(self):
        for failure in ("up-before-create", "recreate", "unhealthy", "target-env", "upload", "public",
                        "stop", "pg-restart", "volume-drift"):
            with self.subTest(failure=failure):
                self.setUp()
                result, _ = self.run_deploy(failure, hash_drift=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(len([c for c in self.trace if "up" in c]), 1)
                self.assertEqual(len([c for c in self.trace if "stop" in c]), 1)
                self.assertIn(b"backend_stop=failed" if failure == "stop" else
                              b"backend_stop=completed", result.stderr)
                self.assertNotIn(b"rollback=completed", result.stdout + result.stderr)
                self.assertIn(TARGET, (self.root / "app/.env.production").read_text())
                self.assertFalse((self.root / "states/123456789-1-final-deploy/terminal.json").exists())

    def test_last_prewrite_witness_rejects_drift_without_service_mutation(self):
        for failure in ("late-drift", "late-file-drift", "late-ambiguous",
                        "late-current-hash", "late-stored-hash", "late-semantic"):
            with self.subTest(failure=failure):
                self.setUp()
                result, initial_env = self.run_deploy(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertGreaterEqual(int((self.root / "enumerations").read_text()), 6)
                self.assertFalse(any("up" in c or "stop" in c or "exec" in c for c in self.trace))
                self.assertEqual((self.root / "app/.env.production").read_text(), initial_env)
                self.assertTrue((self.root / "states/.provider-transaction.current").exists())
                self.assertFalse((self.root / "states/123456789-1-final-deploy/terminal.json").exists())

    def test_flag_is_default_off_and_restrictive(self):
        cases = [
            ["--mode", "deploy", "--failure-policy", "manual-stop"],
            ["--mode", "deploy", "--stopped-predecessor"],
            ["--mode", "rollback-drill", "--failure-policy", "manual-stop", "--stopped-predecessor"],
            ["--mode", "deploy", "--failure-policy", "manual-stop", "--stopped-predecessor",
             "--pending-locationiq-off"],
            ["--mode", "deploy", "--failure-policy", "manual-stop", "--stopped-predecessor",
             "--reconcile-failed-40368479855-forward"],
            ["--mode", "deploy", "--failure-policy", "manual-stop", "--stopped-predecessor",
             "--closed-beta-safety", "--state-mode", "empty-closed"],
            ["--mode", "deploy", "--failure-policy", "manual-stop", "--stopped-predecessor",
             "--stopped-predecessor"],
        ]
        for options in cases:
            with self.subTest(options=options):
                self.setUp()
                result, _ = self.run_deploy(options=options)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any("up" in c or "stop" in c for c in self.trace))
                if "--stopped-predecessor" in options:
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(self.trace, [])


if __name__ == "__main__":
    unittest.main()
