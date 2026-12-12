#!/usr/bin/env python3
"""Inspect-only admission for an ordinary stopped predecessor, never a target."""
import hashlib
import json
import re
import sys

sys.dont_write_bytecode = True
LIMIT = 8 * 1024 * 1024
SOURCE = "https://github.com/NickolayMamonov/meet-backend-v3"
HEALTH_TESTS = [
    ["CMD", "curl", "--fail", "--silent", "--show-error",
     "http://127.0.0.1:8080/" + path]
    for path in ("meetings", "actuator/health/readiness")
]


def require(value):
    if not value:
        raise ValueError("invalid stopped predecessor")


def environment(items):
    if isinstance(items, dict):
        require(all(isinstance(k, str) and isinstance(v, str)
                    for k, v in items.items()))
        return items
    require(isinstance(items, list))
    result = {}
    for item in items:
        require(isinstance(item, str) and "=" in item)
        name, value = item.split("=", 1)
        require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                and name not in result)
        result[name] = value
    return result


def one(records):
    require(isinstance(records, list) and len(records) == 1)
    return records[0]


def admit(bundle):
    backend = one(bundle["backend"])
    image = one(bundle["image"])
    postgres = one(bundle["postgres"])
    rendered = bundle["rendered"]
    service = rendered["services"]["backend"]
    config, host, state = backend["Config"], backend["HostConfig"], backend["State"]
    labels = config["Labels"]
    require(re.fullmatch(r"[0-9a-f]{64}", backend["Id"])
            and isinstance(backend["Created"], str) and backend["Created"])
    require(state["Status"] == "exited" and state["Running"] is False
            and state["Paused"] is False and state["Restarting"] is False
            and state["Dead"] is False and type(state["ExitCode"]) is int
            and isinstance(state["StartedAt"], str) and state["StartedAt"]
            and isinstance(state["FinishedAt"], str) and state["FinishedAt"])
    require(labels["com.docker.compose.project"] == "meet-production"
            and labels["com.docker.compose.service"] == "backend"
            and re.fullmatch(r"[0-9a-f]{64}", bundle["configHash"])
            and labels["com.docker.compose.config-hash"] == bundle["configHash"])
    require(re.fullmatch(
        r"ghcr\.io/nickolaymamonov/meet-backend-v3@sha256:[0-9a-f]{64}",
        config["Image"]) and config["Image"] == service["image"]
        and backend["Image"] == image["Id"]
        and re.fullmatch(r"sha256:[0-9a-f]{64}", image["Id"])
        and config["Image"] in image["RepoDigests"]
        and image["Os"] == "linux" and image["Architecture"] == "amd64")
    for key in ("org.opencontainers.image.revision", "org.opencontainers.image.version",
                "org.opencontainers.image.source"):
        require(labels[key] == image["Config"]["Labels"][key])
    require(labels["org.opencontainers.image.source"] == SOURCE
            and re.fullmatch(r"[0-9a-f]{40}", labels["org.opencontainers.image.revision"])
            and re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)",
                             labels["org.opencontainers.image.version"]))
    observed = environment(config["Env"])
    expected = environment(image["Config"].get("Env") or [])
    expected = expected | environment(service["environment"])
    require(observed == expected
            and all(observed.get(k) == v for k, v in environment(bundle["environment"]).items())
            and observed["BACKEND_IMAGE"] == config["Image"]
            and observed["BACKEND_REVISION"] == labels["org.opencontainers.image.revision"]
            and observed["BACKEND_VERSION"] == labels["org.opencontainers.image.version"])
    require(config["User"] == image["Config"]["User"] == service["user"] == "10001:10001"
            and config["Entrypoint"] == image["Config"]["Entrypoint"] == ["java", "-jar", "app.jar"]
            and config.get("Cmd") in (None, []) and image["Config"].get("Cmd") in (None, [])
            and not service.get("entrypoint") and not service.get("command"))
    require(host["ReadonlyRootfs"] is True and host["Init"] is True
            and host["Privileged"] is False and not host.get("CapAdd")
            and not host.get("Devices")
            and host.get("PidMode", "") == "" and host.get("IpcMode", "private") == "private"
            and host["RestartPolicy"]["Name"] == "unless-stopped"
            and host["LogConfig"]["Type"] == "local"
            and host["CapDrop"] == ["ALL"]
            and host["SecurityOpt"] == ["no-new-privileges:true"]
            and type(host["Memory"]) is int and host["Memory"] > 0
            and str(host["Memory"]) == str(service["mem_limit"])
            and service["read_only"] is True and service["init"] is True
            and service["cap_drop"] == ["ALL"]
            and service["security_opt"] == ["no-new-privileges:true"]
            and service["restart"] == "unless-stopped"
            and service["logging"]["driver"] == "local"
            and host["LogConfig"]["Config"] == service["logging"].get("options", {})
            and service["tmpfs"] == ["/tmp"] and host["Tmpfs"] == {"/tmp": ""}
            and not service.get("privileged") and not service.get("cap_add")
            and not service.get("devices")
            and config["Healthcheck"]["Test"] == service["healthcheck"]["test"]
            and config["Healthcheck"]["Test"] in HEALTH_TESTS
            and not service["healthcheck"].get("disable"))
    # Compose JSON expresses durations as strings; Engine inspect uses nanoseconds.
    for field, compose_field in (("Interval", "interval"), ("Timeout", "timeout"),
                                 ("StartPeriod", "start_period")):
        duration = service["healthcheck"][compose_field]
        require(isinstance(duration, str) and re.fullmatch(r"[1-9][0-9]*s", duration))
        require(type(config["Healthcheck"][field]) is int
                and config["Healthcheck"][field] == int(duration[:-1]) * 1_000_000_000)
    require(type(config["Healthcheck"]["Retries"]) is int
            and type(service["healthcheck"]["retries"]) is int
            and config["Healthcheck"]["Retries"] == service["healthcheck"]["retries"]
            and config["Healthcheck"]["Retries"] > 0)
    ports = host["PortBindings"]
    require(set(ports) == {"8080/tcp"} and len(ports["8080/tcp"]) == 1)
    binding = ports["8080/tcp"][0]
    require(binding["HostIp"] == "127.0.0.1"
            and re.fullmatch(r"[0-9]+", binding["HostPort"])
            and 1 <= int(binding["HostPort"]) <= 65535)
    require(len(service["ports"]) == 1
            and service["ports"][0]["host_ip"] == binding["HostIp"]
            and str(service["ports"][0]["published"]) == binding["HostPort"]
            and service["ports"][0]["target"] == 8080
            and service["ports"][0]["protocol"] == "tcp")
    names = {rendered["networks"][name]["name"] for name in service["networks"]}
    require(names == {"meet-production_default"}
            and set(backend["NetworkSettings"]["Networks"]) == names
            and host["NetworkMode"] == "meet-production_default")
    actual_mounts = {}
    for mount in backend["Mounts"]:
        destination = mount["Destination"]
        require(destination not in actual_mounts and type(mount["RW"]) is bool)
        actual_mounts[destination] = (
            mount["Type"], mount.get("Name") or mount.get("Source"),
            mount["RW"] is False)
    # Docker versions differ in whether tmpfs appears in Mounts.
    tmpfs = actual_mounts.pop("/tmp", None)
    require(tmpfs is None or tmpfs[0] == "tmpfs")
    expected_mounts = {}
    for mount in service["volumes"]:
        source = (rendered["volumes"][mount["source"]]["name"]
                  if mount["type"] == "volume" else mount["source"])
        require(mount["target"] not in expected_mounts)
        expected_mounts[mount["target"]] = (
            mount["type"], source, mount.get("read_only", False))
    require(actual_mounts == expected_mounts
            and actual_mounts.get("/data/uploads") ==
            ("volume", "meet-production_uploads_data", False))
    require(set(actual_mounts) <= {"/data/uploads", "/run/secrets/meet-firebase-service-account.json"})
    pg_labels = postgres["Config"]["Labels"]
    require(re.fullmatch(r"[0-9a-f]{64}", postgres["Id"])
            and postgres["State"]["Running"] is True
            and postgres["State"]["Health"]["Status"] == "healthy"
            and pg_labels["com.docker.compose.project"] == "meet-production"
            and pg_labels["com.docker.compose.service"] == "postgres"
            and not postgres["HostConfig"].get("PortBindings")
            and [(m["Type"], m.get("Name")) for m in postgres["Mounts"]
                 if m["Destination"] == "/var/lib/postgresql/data"] ==
            [("volume", "meet-production_postgres_data")])
    volumes = bundle["volumes"]
    require(len(volumes) == 2 and {v["Name"] for v in volumes} ==
            {"meet-production_postgres_data", "meet-production_uploads_data"})
    require(all(v["Driver"] == "local" and v["Mountpoint"]
                and not v.get("Options") for v in volumes))
    # Keep secrets in memory only. Ignore volatile PostgreSQL health log entries.
    pg_witness = {key: postgres[key] for key in
                  ("Id", "Created", "Image", "Config", "HostConfig", "Mounts", "NetworkSettings")}
    pg_witness["StartedAt"] = postgres["State"]["StartedAt"]
    return hashlib.sha256(json.dumps(
        [backend, image, rendered, volumes, pg_witness],
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main():
    try:
        data = sys.stdin.buffer.read(LIMIT + 1)
        require(len(data) <= LIMIT)
        print(admit(json.loads(data)))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print("stopped predecessor admission failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
