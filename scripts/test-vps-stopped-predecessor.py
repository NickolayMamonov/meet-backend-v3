#!/usr/bin/env python3
"""Inspect-only admission for an ordinary stopped predecessor, never a target."""
import hashlib
import ipaddress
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


def canonical_inspect(records):
    """Preserve the complete backend record; Engine Mounts is unordered."""
    record = one(records)
    require(isinstance(record, dict))
    mounts = record["Mounts"]
    require(isinstance(mounts, list))
    destinations = set()
    for mount in mounts:
        require(isinstance(mount, dict))
        destination = mount["Destination"]
        require(isinstance(destination, str) and destination.startswith("/")
                and destination not in destinations)
        destinations.add(destination)
    return [record | {"Mounts": sorted(mounts, key=lambda mount: mount["Destination"])}]


def keys(record, supported):
    require(isinstance(record, dict) and set(record) <= set(supported.split()))


def defaults(record, supported, values):
    """Unknown Engine fields are not evidence of equivalence, even if falsy."""
    keys(record, supported + " " + " ".join(values))
    for field, allowed in values.items():
        if field in record:
            # Canonical JSON distinguishes booleans from integers inside lists
            # too (e.g. ConsoleSize), unlike Python's structural equality.
            require(any(json.dumps(record[field], sort_keys=True) == json.dumps(value, sort_keys=True)
                        for value in allowed))


def effective_config(bundle, backend, image, service):
    """Bounded hash-drift proof, in addition to ALL ordinary admission checks.

    Only the production profile below is supported. Creation-only build,
    dependency and pull metadata cannot affect this already-created container;
    the caller uses --no-build/--no-deps/--pull never for the target.
    No unknown rendered runtime knob or nondefault Engine knob is ignored.
    """
    rendered = bundle["rendered"]
    keys(rendered, "name services networks volumes x-bounded-logging")
    require(rendered.get("name", "meet-production") == "meet-production")
    keys(service, """image environment user pull_policy build depends_on
         read_only init cap_drop security_opt restart logging mem_limit tmpfs
         healthcheck ports networks volumes stop_grace_period entrypoint command""")
    require(service.get("pull_policy", "never") == "never")
    require(service.get("entrypoint") is None and service.get("command") is None)
    keys(service["logging"], "driver options")
    keys(service["healthcheck"], "test interval timeout start_period retries disable")
    for port in service["ports"]:
        keys(port, "host_ip published target protocol mode")
        require(port.get("mode", "ingress") == "ingress")
    require(isinstance(service["networks"], dict)
            and service["networks"] == {"default": None})
    for name in ("default",):
        network = rendered["networks"][name]
        keys(network, "name driver external internal attachable enable_ipv6 ipam")
        require(network.get("driver", "bridge") == "bridge"
                and network.get("ipam") in (None, {})
                and all(network.get(k, False) is False for k in
                        ("external", "internal", "attachable", "enable_ipv6")))
    require(backend["Name"] in ("/meet-production-backend-1", "/meet-production_backend_1"))
    aliases = {backend["Name"][1:], "backend"}
    generated_ids = {backend["Id"], backend["Id"][:12]}
    endpoints = backend["NetworkSettings"]["Networks"]
    require(set(endpoints) == {"meet-production_default"})
    for endpoint in endpoints.values():
        require(all(field in endpoint for field in ("IPAMConfig", "Links", "DriverOpts")))
        defaults(endpoint, """Aliases DNSNames NetworkID EndpointID IPAddress
                 IPPrefixLen Gateway MacAddress""", {
            "IPAMConfig": (None, {}), "Links": (None, []),
            "DriverOpts": (None, {}), "GwPriority": (0,),
            "IPv6Gateway": ("",),
            "GlobalIPv6Address": ("",), "GlobalIPv6PrefixLen": (0,),
        })
        require(re.fullmatch(r"[0-9a-f]{64}", endpoint["NetworkID"]))
        for field in ("Aliases", "DNSNames"):
            names = endpoint.get(field)
            if field == "DNSNames" and names is None:
                continue  # Older/stopped Engine records may omit DNSNames.
            require(isinstance(names, list) and all(isinstance(n, str) for n in names)
                    and len(names) == len(set(names))
                    and set(names) - generated_ids == aliases)
        endpoint_id = endpoint["EndpointID"]
        require(endpoint_id == "" or re.fullmatch(r"[0-9a-f]{64}", endpoint_id))
        address, prefix, gateway = (
            endpoint["IPAddress"], endpoint["IPPrefixLen"], endpoint["Gateway"])
        mac = endpoint["MacAddress"]
        require(isinstance(address, str) and isinstance(gateway, str)
                and isinstance(mac, str) and type(prefix) is int)
        if address:
            ipv4 = ipaddress.IPv4Address(address)
            require(endpoint_id and gateway and 1 <= prefix <= 32)
            gateway_ip = ipaddress.IPv4Address(gateway)
            subnet = ipaddress.IPv4Network(f"{address}/{prefix}", strict=False)
            require(gateway_ip in subnet and gateway_ip != ipv4
                    and ipv4 not in (subnet.network_address, subnet.broadcast_address)
                    and gateway_ip not in (subnet.network_address, subnet.broadcast_address))
        else:
            require(prefix == 0 and gateway == "" and endpoint_id == "" and mac == "")
        # Supported legacy bridge default shape, not proof of MAC provenance.
        # Random/custom MAC variants cannot be proved from this bundle alone.
        require(mac == "" or
                (address and mac == "02:42:" + ":".join(f"{b:02x}" for b in ipv4.packed)))
    for mount in service["volumes"]:
        keys(mount, "type source target read_only bind volume")
        require(type(mount.get("read_only", False)) is bool)
        if mount["type"] == "volume":
            require("bind" not in mount)
            options = mount.get("volume", {})
            keys(options, "nocopy")
            require(options.get("nocopy", False) is False)
            definition = rendered["volumes"][mount["source"]]
            keys(definition, "name driver driver_opts external labels")
            require(definition.get("driver", "local") == "local"
                    and not definition.get("driver_opts")
                    and not definition.get("labels")
                    and definition.get("external", False) is False)
        else:
            require(mount["type"] == "bind" and "volume" not in mount)
            options = mount.get("bind", {})
            keys(options, "create_host_path propagation")
            require(options.get("create_host_path", False) is False
                    and options.get("propagation", "rprivate") == "rprivate")

    config, host = backend["Config"], backend["HostConfig"]
    image_config = image["Config"]
    # Compose's default stop timeout is 10s; production explicitly sets 30s.
    duration = service.get("stop_grace_period", "10s")
    require(isinstance(duration, str) and re.fullmatch(r"[1-9][0-9]*s", duration))
    require(type(config["StopTimeout"]) is int
            and config["StopTimeout"] == int(duration[:-1]))
    require(config.get("WorkingDir", "") == image_config.get("WorkingDir", "")
            and config.get("StopSignal", "") == image_config.get("StopSignal", ""))
    require(config.get("Hostname", backend["Id"][:12]) == backend["Id"][:12])
    require(config.get("ExposedPorts", {}) == image_config.get("ExposedPorts", {})
            and set(config.get("ExposedPorts") or {}) <= {"8080/tcp"})
    defaults(config, """Image Labels Env User Entrypoint Cmd Healthcheck StopTimeout
             WorkingDir StopSignal Hostname ExposedPorts""", {
        "Domainname": ("",), "AttachStdin": (False,), "AttachStdout": (True,),
        "AttachStderr": (True,), "Tty": (False,), "OpenStdin": (False,),
        "StdinOnce": (False,), "NetworkDisabled": (False,),
        "Volumes": (None, {}), "OnBuild": (None, []), "Shell": (None, []),
        "ArgsEscaped": (False,), "MacAddress": ("",),
    })
    # Image-inherited settings which are not covered by the fixed entrypoint,
    # environment, user and healthcheck checks must also be supported defaults.
    defaults(image_config, """Image Labels Env User Entrypoint Cmd Healthcheck
             WorkingDir StopSignal ExposedPorts""", {
        "Hostname": ("",), "Domainname": ("",), "AttachStdin": (False,),
        "AttachStdout": (False,), "AttachStderr": (False,),
        "Volumes": (None, {}), "OnBuild": (None, []), "Shell": (None, []),
        "ArgsEscaped": (False,), "Tty": (False,), "OpenStdin": (False,),
        "StdinOnce": (False,), "NetworkDisabled": (False,),
    })
    defaults(config["Healthcheck"], "Test Interval Timeout StartPeriod Retries",
             {"StartInterval": (0,)})
    defaults(host["RestartPolicy"], "Name", {"MaximumRetryCount": (0,)})
    keys(host["LogConfig"], "Type Config")
    # These are explicit Linux Engine defaults, not a generic 'falsy is safe'
    # rule. A new Engine field or nondefault resource/security option rejects.
    empty_lists = """CapAdd Devices DeviceRequests DeviceCgroupRules Dns DnsOptions
        DnsSearch ExtraHosts GroupAdd Links Ulimits VolumesFrom
        BlkioWeightDevice BlkioDeviceReadBps BlkioDeviceWriteBps
        BlkioDeviceReadIOps BlkioDeviceWriteIOps"""
    zeroes = """CpuShares CpuPeriod CpuQuota CpuRealtimePeriod CpuRealtimeRuntime
        NanoCpus BlkioWeight MemoryReservation KernelMemory KernelMemoryTCP
        PidsLimit CpuCount CpuPercent IOMaximumIOps IOMaximumBandwidth"""
    host_defaults = {k: (None, []) for k in empty_lists.split()}
    host_defaults.update({k: (0,) for k in zeroes.split()})
    host_defaults.update({
        "PidsLimit": (None, 0), "MemorySwap": (host["Memory"] * 2,),
        "MemorySwappiness": (None,), "OomKillDisable": (None, False),
        "OomScoreAdj": (0,), "AutoRemove": (False,), "PublishAllPorts": (False,),
        "UTSMode": ("",), "UsernsMode": ("",), "CgroupnsMode": ("private",),
        "Cgroup": ("",), "CgroupParent": ("",), "ContainerIDFile": ("",),
        "CpusetCpus": ("",), "CpusetMems": ("",), "Isolation": ("",),
        "Runtime": ("runc",), "ShmSize": (67108864,), "StorageOpt": (None, {}),
        "Sysctls": (None, {}), "VolumeDriver": ("",),
        "ConsoleSize": ([0, 0],), "Annotations": (None, {}),
        "MaskedPaths": ([
            "/proc/acpi", "/proc/asound", "/proc/interrupts", "/proc/kcore",
            "/proc/keys", "/proc/latency_stats", "/proc/sched_debug",
            "/proc/scsi", "/proc/timer_list", "/proc/timer_stats",
            "/sys/devices/virtual/powercap", "/sys/firmware"],),
        "ReadonlyPaths": ([
            "/proc/bus", "/proc/fs", "/proc/irq", "/proc/sys",
            "/proc/sysrq-trigger"],),
    })
    defaults(host, """ReadonlyRootfs Init Privileged PidMode IpcMode RestartPolicy
             LogConfig CapDrop SecurityOpt Tmpfs Memory NetworkMode PortBindings
             Mounts Binds""", host_defaults)
    # Both Engine creation representations must resolve to declared mounts.
    # Effective mounts are independently reconciled by admit().
    represented = set()
    binds = host.get("Binds")
    require(binds is None or isinstance(binds, list))
    for binding in binds or []:
        require(isinstance(binding, str))
        parts = binding.split(":")
        require(len(parts) == 3)
        source, target, mode = parts
        require(mode in ("rw", "ro"))
        expected = one([m for m in service["volumes"] if m["target"] == target])
        declared_source = (rendered["volumes"][expected["source"]]["name"]
                           if expected["type"] == "volume" else expected["source"])
        require(source == declared_source and bool(source)
                and mode == ("ro" if expected.get("read_only", False) else "rw")
                and target not in represented)
        represented.add(target)
    typed_mounts = host.get("Mounts", [])
    require(isinstance(typed_mounts, list))
    for mount in typed_mounts:
        keys(mount, "Type Source Target ReadOnly BindOptions VolumeOptions")
        require(mount["Target"] not in represented)
        represented.add(mount["Target"])
        expected = one([m for m in service["volumes"] if m["target"] == mount["Target"]])
        source = (rendered["volumes"][expected["source"]]["name"]
                  if expected["type"] == "volume" else expected["source"])
        require(mount["Type"] == expected["type"] and mount["Source"] == source
                and mount.get("ReadOnly", False) is expected.get("read_only", False))
        require(("VolumeOptions" not in mount if expected["type"] == "bind"
                 else "BindOptions" not in mount))
        defaults(mount.get("BindOptions", {}), "", {
            "Propagation": ("rprivate",), "NonRecursive": (False,),
            "CreateMountpoint": (False,),
        })
        defaults(mount.get("VolumeOptions", {}), "", {
            "NoCopy": (False,), "Labels": (None, {}),
        })
    for mount in backend["Mounts"]:
        keys(mount, "Type Name Source Destination Driver Mode RW Propagation")
        require(mount.get("Mode", "") in ("", "rw" if mount["RW"] else "ro")
                and mount.get("Propagation", "") in ("", "rprivate")
                and mount.get("Driver", "local") == "local")


def admit(bundle):
    backend = one(canonical_inspect(bundle["backend"]))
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
            and re.fullmatch(r"[0-9a-f]{64}", labels["com.docker.compose.config-hash"]))
    if labels["com.docker.compose.config-hash"] != bundle["configHash"]:
        effective_config(bundle, backend, image, service)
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
        [backend, image, rendered, bundle["configHash"], bundle["environment"],
         volumes, pg_witness],
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main():
    try:
        data = sys.stdin.buffer.read(LIMIT + 1)
        require(len(data) <= LIMIT)
        parsed = json.loads(data)
        if sys.argv[1:] == ["--canonical-inspect"]:
            print(json.dumps(canonical_inspect(parsed), sort_keys=True, separators=(",", ":")))
        else:
            require(not sys.argv[1:])
            print(admit(parsed))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print("stopped predecessor admission failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
