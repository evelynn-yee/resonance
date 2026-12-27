"""Gitea registry: always obtain credentials and verify manifests over HTTPS."""
import base64
from hashlib import sha256
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
from urllib.parse import urlencode

ACCEPT = ", ".join((
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json",
))


def route(host, internal):
    if not internal:
        return host
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*:[0-9]{1,5}", internal):
        raise ValueError("Expected REGISTRY_INTERNAL_HOST=name:port")
    name, port = internal.split(":")
    if not 1 <= int(port) <= 65535 or internal == host:
        raise ValueError("Invalid internal endpoint")
    networks = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    addresses = socket.getaddrinfo(name, int(port), type=socket.SOCK_STREAM)
    for *_, addr in addresses:
        if not any(ipaddress.ip_address(addr[0]) in net for net in networks):
            raise ValueError("Expected a private IPv4 bridge")
    if not addresses:
        raise ValueError("No bridge address")
    return internal


def get(host, path, authorization):
    conn = http.client.HTTPSConnection(host, timeout=60)
    try:
        conn.request("GET", path, headers={"Authorization": authorization, "Accept": ACCEPT})
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def authorize(host, name, user, secret):
    basic = base64.b64encode(f"{user}:{secret}".encode()).decode()
    query = urlencode({"service": "container_registry", "scope": f"repository:{name}:pull,push"})
    status, data = get(host, "/v2/token?" + query, "Basic " + basic)
    if status != 200:
        raise RuntimeError(f"Registry authorization failed: HTTP {status}")
    token = json.loads(data)["token"]
    if not isinstance(token, str) or not token:
        raise RuntimeError("Empty registry bearer")
    return token


def configure(config, host, target, bearer):
    # Docker passes registrytoken to the engine instead of logging in over HTTP.
    auths = {key: {"registrytoken": bearer} for key in (host, target)}
    (Path(config) / "config.json").write_text(json.dumps({"auths": auths}))


def manifest(host, name, version, bearer):
    status, data = get(host, f"/v2/{name}/manifests/{version}", "Bearer " + bearer)
    if status == 404:
        errors = json.loads(data)["errors"]
        if len(errors) == 1 and errors[0]["code"] in {"MANIFEST_UNKNOWN", "NAME_UNKNOWN"}:
            return None
    if status != 200 or json.loads(data).get("schemaVersion") != 2:
        raise RuntimeError(f"Cannot verify {name}:{version}: HTTP {status}")
    return "sha256:" + sha256(data).hexdigest()
