"""Private Compose entry point. One role, credential and (for HTTP) Unix socket."""
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import sys


ORIGIN = 'http://pilot-model:8080'
ROUTES = {'web': '/health/ready', 'reader': '/local/v1/linked', 'writer': '/local/v1/observe'}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def private(path, *, directory=False):
    meta = path.lstat()
    valid = (stat.S_ISDIR(meta.st_mode) and stat.S_IMODE(meta.st_mode) == 0o700 if directory else
             stat.S_ISREG(meta.st_mode) and stat.S_IMODE(meta.st_mode) in (0o400, 0o600))
    require(valid and meta.st_uid == os.getuid(), 'Check private mount ownership and modes')


def credential(path):
    private(path)
    value = path.read_bytes().removesuffix(b'\n')
    require(re.fullmatch(rb'[!-~]{16,512}', value), 'Invalid private credential file')
    return value.decode('ascii')


def check(role, path, data, settings):
    if role == 'worker':
        # Liveness only: no provider probes, queue writes or synthetic events.
        with (data/'spaces'/settings['PILOT_SPACE']/'learning.lock').open('rb') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            raise RuntimeError('Worker lock not held')
    import httpx
    with httpx.Client(transport=httpx.HTTPTransport(uds=str(path)), base_url='http://localhost',
                      trust_env=False, timeout=3) as client:
        if role == 'web':
            response = client.get(ROUTES[role])
            require(response.status_code == 200 and response.json() == {'status': 'ready'}, 'Not ready')
        else:
            require(client.post(ROUTES[role], json={}).status_code == 403, 'Expected private route denial')


def serve(role, path):
    import uvicorn
    private(path.parent, directory=True)
    # Uvicorn --uds chmods new sockets to 0666. Bind our own and serialize
    # stale socket recovery across container restarts, including after SIGKILL.
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.is_socket() and not path.is_symlink():
            path.unlink()
        app = {'web': 'observatory.main:app', 'reader': 'observatory.linked:factory',
               'writer': 'observatory.learning:factory'}[role]
        config = uvicorn.Config(app, factory=role != 'web', access_log=False,
                                proxy_headers=False, log_level='warning')
        server = uvicorn.Server(config)
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            try:
                path.chmod(0o600)
                # Uvicorn re-raises SIGTERM after graceful shutdown. Let finally run.
                signal.signal(signal.SIGTERM, signal.default_int_handler)
                server.run(sockets=[listener])
                require(server.started, 'Service did not start')
            except KeyboardInterrupt:
                pass
            finally:
                path.unlink(missing_ok=True)
    finally:
        os.close(fd)


def worker(settings, profile, key):
    from observatory import llama, memory_worker
    from observatory.policy import _unique
    require(settings.get('PILOT_PROCESS') == 'local', 'Processing not authorized')
    private(profile)
    spec = json.loads(profile.read_text(), object_pairs_hook=_unique)
    require(set(spec) <= {'url', 'model', 'tokens', 'context', 'timeout'} and spec['url'] == ORIGIN,
            'Use only the dedicated pilot model origin')
    local = llama.Profile(**spec)
    embed = settings['PILOT_EMBED_MODEL']
    llama.Profile(url=ORIGIN, model=embed)
    revision = settings['PILOT_EMBED_REVISION']
    require(re.fullmatch(r'[\w.:/+-]{1,180}', revision), 'Set an embedding revision')
    limit = int(settings['PILOT_REFLECTION_LIMIT'])
    require(1 <= limit <= 100000, 'Set a per-dream call limit')
    os.environ.update(LLAMA_ORIGIN=ORIGIN, LLAMA_KEY_ORIGIN=ORIGIN, LLAMA_KEY=key,
                      OBSERVATORY_EMBED_URL=ORIGIN, OBSERVATORY_EMBED_MODEL=embed,
                      OBSERVATORY_EMBED_REVISION=revision)
    sys.argv = ['observatory.memory_worker', settings['PILOT_SPACE'], 'run', '--hybrid',
                '--interpreter', 'llama/' + local.model, '--profile', str(profile),
                '--reflection-limit', str(limit)]
    if seconds := settings.get('PILOT_DREAM_SECONDS'):
        require(1 <= int(seconds) <= 31536000, 'Invalid dream interval')
        sys.argv += ['--dream-seconds', str(int(seconds))]
    memory_worker.main()


def main(args, *, app=Path('/app'), run=Path('/run'), config=Path('/config'), data=Path('/data')):
    os.umask(0o077)
    settings = {k: v for k, v in os.environ.items() if k.startswith('PILOT_')}
    os.environ.clear()  # no ambient provider keys, proxies, sandbox intake or Gateway
    require(os.getuid() and os.getgid(), 'Use a dedicated non-root UID and GID')
    revision = settings['PILOT_REVISION']
    require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', revision) and (app/'REVISION').read_text().strip() == revision,
            'Image revision mismatch')
    role = args[-1]
    require(role in (*ROUTES, 'worker'), 'Unknown role')
    if role in ('worker', 'writer'):
        require(re.fullmatch('[0-9a-f]{32}', settings['PILOT_SPACE']), 'Set one notebook ID')
    path = run/'private'/'pilot.sock'
    if args == ['check', role]:
        return check(role, path, data, settings)
    require(args == [role], 'Expected a single role')
    private(config, directory=True)
    private(data, directory=True)
    key = credential(run/'credential')
    os.environ.update(OBSERVATORY_CONFIG=str(config), OBSERVATORY_DATA=str(data))
    if role == 'worker':
        return worker(settings, run/'profile.json', key)
    if role == 'web':
        os.environ['OBSERVATORY_PASSWORD'] = key
    else:
        instance = settings['PILOT_INSTANCE']
        require(re.fullmatch('[a-zA-Z0-9._:-]{1,80}', instance), 'Set the isolated instance name')
        require(re.fullmatch('[0-9a-f]{64}', key), 'Expected a 32-byte lowercase hex token')
        os.environ['OBSERVATORY_INSTANCE'] = instance
        if role == 'reader':
            os.environ.update(OBSERVATORY_RECALL='unified', OBSERVATORY_LINK_TOKEN=key)
        else:
            scope = settings.get('PILOT_CAPTURE_SCOPE')
            require(scope in ('synthetic', 'personal'), 'Capture not authorized')
            os.environ.update(OBSERVATORY_CAPTURE_TOKEN=key, OBSERVATORY_CAPTURE_SCOPE=scope,
                              OBSERVATORY_CAPTURE_MODE=settings.get('PILOT_CAPTURE_MODE', 'human'),
                              OBSERVATORY_CAPTURE_SPACES=settings['PILOT_SPACE'])
    serve(role, path)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Exception as exc:
        # Do not log validation inputs, endpoint responses or filesystem paths.
        sys.exit(f'Pilot startup/check failed ({type(exc).__name__}); verify revision, mounts and role settings')
