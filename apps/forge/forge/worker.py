"""Outbound-only Linux agent. Only the local operator chooses executables and paths."""

import argparse
import fcntl
import getpass
import hashlib
import os
import re
import shutil
import signal
import ssl
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .protocol import (
    CHUNK,
    FILES,
    MODELS,
    RECOVERY_MODELS,
    VERSION,
    Job,
    Recovery,
    ensure,
    recovering,
    sha,
)
from .trainer import read, write
from .training_image import TRAINING_IMAGE

HOME = Path(os.environ.get("FORGE_HOME", Path.home() / ".local/share/forge")).resolve()
MODES = ("manual", "available", "idle", "scheduled", "disabled")
STOP = False


def origin(url):
    u = urlsplit(url)
    ensure(
        u.hostname
        and not (u.username or u.password or u.query or u.fragment)
        and u.path in ("", "/")
        and (
            u.scheme == "https"
            or u.scheme == "http"
            and u.hostname in ("127.0.0.1", "::1", "localhost")
        ),
        "Use HTTPS or loopback tunnel",
    )
    return url.rstrip("/")


def number(f, scale=1):
    try:
        return round(float(f.read_text()) / scale, 2)
    except (ValueError, OSError):
        return None


def hardware(home, sysdir=Path("/sys/class/drm")):
    h = {"disk_gb": round(shutil.disk_usage(home).free / 2**30, 1)}
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            h["ram_gb"] = round(int(line.split()[1]) / 2**20, 1)
    cards = []
    for device in sysdir.glob("renderD*/device"):
        vram = number(device / "mem_info_vram_total", 2**30)
        if vram and (device / "vendor").read_text().strip() == "0x1002":
            cards.append((vram, device))
    if cards:
        gb, d = max(cards)
        h.update(vram_gb=gb, render=d.parent.name)
        for k, f, s in [
            ("used_gb", "mem_info_vram_used", 2**30),
            ("busy_pct", "gpu_busy_percent", 1),
            ("temp_c", "hwmon/hwmon*/temp1_input", 1000),
            ("watts", "hwmon/hwmon*/power1_average", 1e6),
        ]:
            for path in d.glob(f):
                v = number(path, s)
                if v is not None:
                    h[k] = v
    return h


def idle():
    try:
        out = subprocess.check_output(
            [
                "gdbus",
                "call",
                "--session",
                "--dest",
                "org.freedesktop.ScreenSaver",
                "--object-path",
                "/ScreenSaver",
                "--method",
                "org.freedesktop.ScreenSaver.GetSessionIdleTime",
            ],
            timeout=3,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return int(re.findall(r"\d+", out)[-1])
    except (OSError, subprocess.SubprocessError, IndexError):
        return -1


def allowed(cfg, hour=None):
    mode = cfg.get("mode", "disabled")
    if mode == "scheduled":
        hour = time.localtime().tm_hour if hour is None else hour
        return (hour - cfg["start"]) % 24 < (cfg["end"] - cfg["start"]) % 24
    if mode == "idle":
        return idle() >= cfg["minutes"] * 60
    return mode in ("manual", "available")


def command(p, home, cfg, hw, q):
    if isinstance(q, Recovery):
        return [sys.executable, "-m", "forge.recovery", str(p), str(home)]
    if q.model == "tiny" or not cfg["docker"]:
        return [sys.executable, "-m", "forge.trainer", str(p), str(home / "models")]
    render = "/dev/dri/" + hw["render"]
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        "forge-" + p.name,
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,size=2g",
        "--shm-size=1g",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
    ]
    for dev in ("/dev/kfd", render):
        cmd += ["--device", dev, "--group-add", str(os.stat(dev).st_gid)]
    return cmd + [
        "-v",
        str(p) + ":/job:rw",
        "-v",
        str(home / "models") + ":/models:ro",
        TRAINING_IMAGE,
        "/job",
        "/models",
    ]


def capable(cfg, hw):
    gpu = (
        cfg["gpu"]
        and "render" in hw
        and os.access("/dev/dri/" + hw["render"], os.R_OK | os.W_OK)
        and hw.get("temp_c", 999) < cfg["limit"]
        and Path("/dev/kfd").exists()
        and os.access("/dev/kfd", os.R_OK | os.W_OK)
    )
    return list(MODELS if gpu else MODELS[:1])


def model_ready(home, q):
    f = home / "models" / q.revision / "forge-revision"
    return q.model == "tiny" or (
        f.is_file() and f.read_text() == q.model + "@" + q.revision
    )


def check(r):
    r.raise_for_status()
    return r.json()


def transfer(c, url, headers, f):
    with f.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        size = f.stat().st_size
        pos = check(
            c.post(
                url + "begin", headers=headers, json={"size": size, "digest": digest}
            )
        )["offset"]
        ensure(0 <= pos <= size, "Invalid upload offset")
        stream.seek(pos)
        while pos < size:
            block = stream.read(CHUNK)
            ensure(block, "Short read")
            pos += len(block)
            ensure(
                check(
                    c.post(
                        url + "chunk",
                        params={"offset": pos - len(block)},
                        headers=headers,
                        content=block,
                    )
                )["offset"]
                == pos,
                "Offset mismatch",
            )
        ensure(
            check(c.post(url + "finish", headers=headers, timeout=120))["digest"]
            == digest,
            "Result mismatch",
        )


def stop_child(proc, container):
    if proc is None or proc.poll() is not None:
        return
    if container:
        try:
            subprocess.run(
                ["docker", "stop", "-t", "5", container],
                check=False,
                timeout=15,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def execute(c, home, j, delay=2):
    i = j["id"]
    ensure(re.fullmatch("[a-f0-9]{24}", i), "Invalid job id")
    url = "/worker/" + i + "/"
    headers = {"X-Lease": j["lease"]}
    proc = container = None
    p = home / "jobs" / i
    p.mkdir(parents=True, exist_ok=True)
    cfg = read(home / "config.json")
    hw = hardware(home)

    def tick(status, note=""):
        stats = read(p / "metrics.json", {})
        stats.update({k: v for k, v in hw.items() if type(v) in (float, int)})
        write(
            home / "status.json",
            {"id": i, "status": status, "metrics": stats, "note": note},
        )
        return check(
            c.post(
                url + "tick",
                headers=headers,
                json={"status": status, "note": note, "metrics": stats},
            )
        )["command"]

    try:
        recovery = recovering(j["spec"])
        if recovery:
            q = Recovery.model_validate(j["spec"])
            ensure(q.target() in registered(home), "Recovery pair not staged")
            ensure(
                hw["disk_gb"] > 4 and hw["ram_gb"] > 2,
                "Need 2 GiB free RAM and 4 GiB free disk",
            )
        else:
            q = Job.model_validate(j["spec"])
            ensure(q.model in capable(cfg, hw), "Unavailable hardware")
            ensure(q.method != "qlora" or cfg["qlora"], "QLoRA disabled")
            ensure(
                not q.gguf or (not cfg["docker"] and cfg.get("converter")),
                "GGUF unavailable",
            )
            ensure(model_ready(home, q), "Stage pinned model on desktop first")
            ensure(
                hw["disk_gb"] > (0.05 if q.model == "tiny" else 10)
                and hw["ram_gb"] > (0.1 if q.model == "tiny" else 4),
                "Insufficient RAM/disk",
            )
            if q.model != "tiny":
                ensure(
                    hw["vram_gb"] - hw.get("used_gb", 0) > q.estimate() * 0.75,
                    "Insufficient free VRAM estimate",
                )
        if (p / "job.json").exists():
            ensure(read(p / "job.json") == j["spec"], "Local job mismatch")
        write(p / "job.json", j["spec"])
        for f in () if recovery else FILES:
            response = c.get(url + "file/" + f, headers=headers)
            response.raise_for_status()
            ensure(sha(response.content) == j["checks"][f], "Dataset digest mismatch")
            (p / f).write_bytes(response.content)
        if not (p / "result.zip").exists():
            write(p / "control.json", "run")
            for f in ["paused", "saved"]:
                (p / f).unlink(missing_ok=True)
            cmd = command(p, home, cfg, hw, q)
            if cmd[0] == "docker":
                container = "forge-" + i
            env = {
                k: os.environ[k]
                for k in (
                    "PATH",
                    "HOME",
                    "LANG",
                    "XDG_RUNTIME_DIR",
                    "LD_LIBRARY_PATH",
                    "ROCR_VISIBLE_DEVICES",
                )
                if k in os.environ
            }
            env.update(
                HF_HUB_OFFLINE="1",
                HF_HUB_DISABLE_TELEMETRY="1",
                TOKENIZERS_PARALLELISM="false",
            )
            if cfg.get("converter"):
                env["FORGE_CONVERTER"] = cfg["converter"]
            with (p / "trainer.log").open("ab") as log:
                proc = subprocess.Popen(
                    cmd,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env=env,
                    cwd=Path(__file__).resolve().parent.parent,
                )
            last = time.monotonic()
            sleeping = False
            while proc.poll() is None:
                cfg = read(home / "config.json")
                hw = hardware(home)
                try:
                    action = tick(
                        "paused" if (p / "paused").exists() else "running",
                        "saved" if (p / "saved").exists() else "",
                    )
                    last = time.monotonic()
                except httpx.TransportError:
                    if time.monotonic() - last < 25:
                        time.sleep(delay)
                        continue
                    action = "hibernate"
                hot = (
                    not recovery
                    and q.model != "tiny"
                    and hw.get("temp_c", 999) >= cfg["limit"]
                )
                if hot or STOP or not allowed(cfg) or action == "hibernate":
                    sleeping = True
                if sleeping:
                    action = "hibernate"
                write(p / "control.json", action)
                time.sleep(delay)
            if proc.returncode == 75:
                tick("sleeping", "Local checkpoint")
                return
            ensure(
                proc.returncode == 0 and (p / "result.zip").exists(),
                "Trainer exited; inspect local trainer.log",
            )
        tick("uploading")
        deadline = time.monotonic() + 75
        while True:
            try:
                transfer(c, url, headers, p / "result.zip")
                break
            except httpx.TransportError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(delay)
        write(home / "status.json", {"id": i, "status": "done"})
    except httpx.HTTPStatusError as e:
        if e.response.status_code not in (401, 403, 409):
            tick("failed", "Transfer rejected")
        raise
    except Exception as e:
        note = (
            str(e) if type(e) == ValueError and len(str(e)) < 100 else type(e).__name__
        )
        try:
            tick("failed", note)
        except httpx.HTTPError:
            pass
        raise
    finally:
        stop_child(proc, container)
        for f in FILES:
            (p / f).unlink(missing_ok=True)


def registered(home):
    return [read(path)["target"] for path in sorted((home / "targets").glob("*.json"))]


def cycle(c, home, delay=2):
    cfg = read(home / "config.json")
    hw = hardware(home)
    staged = [
        m.read_text()
        for m in (home / "models").glob("*/forge-revision")
        if m.stat().st_size < 128
    ]
    data = {
        "staged": staged,
        "targets": registered(home),
        "version": VERSION,
        "ready": allowed(cfg),
        "models": capable(cfg, hw),
        "hardware": {**hw, "mode": cfg["mode"]},
        "qlora": cfg["qlora"],
        "gguf": bool(cfg.get("converter") and not cfg["docker"]),
    }
    job = check(c.post("/worker/poll", json=data))
    if job:
        try:
            execute(c, home, job, delay)
        finally:
            latest = read(home / "config.json")
            if latest["mode"] == "manual":
                write(home / "config.json", dict(latest, mode="disabled"))
    else:
        write(
            home / "status.json",
            {"status": "available" if data["ready"] else "waiting", "hardware": hw},
        )
    return bool(job)


def client(cfg):
    return httpx.Client(
        base_url=origin(cfg["url"]),
        trust_env=False,
        verify=ssl.create_default_context(cafile=cfg.get("ca")),
        headers={"Authorization": "Bearer " + cfg.get("key", "")},
        timeout=15,
    )


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="action", required=True)
    pair = sub.add_parser("pair")
    pair.add_argument("url")
    pair.add_argument("--name", default="Desktop")
    pair.add_argument("--ca")
    sub.add_parser("probe")
    sub.add_parser("run")
    sub.add_parser("once")
    mode = sub.add_parser("mode")
    mode.add_argument("mode", choices=MODES)
    cache = sub.add_parser("cache")
    cache.add_argument("model", choices=RECOVERY_MODELS)
    cache.add_argument("revision")
    cache.add_argument(
        "--experts",
        action="store_true",
        help="Qwen4: include routed experts (large download)",
    )
    cache.add_argument(
        "--recover",
        type=Path,
        nargs="+",
        metavar="FIRST_GGUF",
        help="Register one or more local GGUFs for CPU recovery",
    )
    args = ap.parse_args()
    home = HOME
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = home / "config.json"
    if args.action == "probe":
        h = hardware(home)
        print(
            dict(
                h,
                kfd_access=os.access("/dev/kfd", os.R_OK | os.W_OK),
                kernel=os.uname().release,
                idle_seconds=idle(),
                docker=bool(shutil.which("docker")),
            )
        )
        return
    if args.action == "cache":
        from huggingface_hub import snapshot_download

        ensure(re.fullmatch("[a-f0-9]{40}", args.revision), "Use a full commit hash")
        path = home / "models" / args.revision
        marker = path / "forge-revision"
        ensure(args.model in MODELS or args.recover, "Qwen4 is recovery only")
        ensure(
            not args.experts or (args.model == RECOVERY_MODELS[-1] and args.recover),
            "--experts requires Qwen4 --recover",
        )
        for first in args.recover or []:
            from .recovery import shards

            ensure(
                all(f.is_file() for f in shards(first)),
                "Local GGUF file or shard missing",
            )
        if marker.exists():
            ensure(
                args.recover and marker.read_text() == args.model + "@" + args.revision,
                "Already staged or wrong model",
            )
        if not marker.exists() or args.experts:

            def download(patterns):
                snapshot_download(
                    args.model,
                    revision=args.revision,
                    local_dir=path,
                    allow_patterns=patterns,
                    token=False,
                )

            if args.model not in MODELS:
                from .recovery import reference

                download(["config.json", "model.safetensors.index.json"])
                ensure(
                    (path / "model.safetensors.index.json").is_file(),
                    "Missing shard index",
                )
                _, files, _ = reference(path, args.model, args.experts)
                download(sorted(set(files.values())))
            else:
                download(["*.safetensors", "*.json", "*.jinja", "*.txt", "*.model"])
            marker.write_text(args.model + "@" + args.revision)
        for first in args.recover or []:
            from .recovery import register

            register(home, args.model, args.revision, first, args.experts)
        return
    if args.action == "pair":
        ensure(
            not config.exists(),
            "Existing pairing: revoke and archive config before changing it",
        )
        cfg = {
            "url": origin(args.url),
            "ca": args.ca,
            "mode": "disabled",
            "limit": 80,
            "start": 1,
            "end": 6,
            "minutes": 15,
            "gpu": False,
            "qlora": False,
            "docker": True,
            "converter": "",
        }
        with client(cfg) as c:
            cfg.update(
                check(
                    c.post(
                        "/worker/pair",
                        json={
                            "name": args.name,
                            "code": getpass.getpass("One-time code: "),
                        },
                    )
                )
            )
        write(config, cfg)
        return
    cfg = read(config)
    ensure(cfg, "Pair first")
    if args.action == "mode":
        write(config, dict(cfg, mode=args.mode))
        return
    lock = (home / "agent.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def stop(*_):
        global STOP
        STOP = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with client(cfg) as c:
        while not STOP:
            try:
                cycle(c, home)
            except Exception as e:
                print("Worker:", type(e).__name__, flush=True)
                if args.action == "once":
                    raise
                if (
                    isinstance(e, httpx.HTTPStatusError)
                    and e.response.status_code == 401
                ):
                    break
            if args.action == "once":
                break
            time.sleep(4)


if __name__ == "__main__":
    main()
