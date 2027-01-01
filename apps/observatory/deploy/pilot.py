"""Private Compose entry point. One Linux supervisor, separate credentials and Unix sockets."""
import fcntl
import json
import multiprocessing
import os
from pathlib import Path
import re
import signal
import socket
import stat
import sys
import time
from contextlib import ExitStack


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


def worker_config(settings, profile, reserved=()):
    from observatory import llama, model_routes
    from observatory.policy import _unique
    revision = settings['PILOT_EMBED_REVISION']
    require(re.fullmatch(r'[\w.:/+-]{1,180}', revision), 'Set an embedding revision')
    limit = int(settings['PILOT_REFLECTION_LIMIT'])
    require(1 <= limit <= 100000, 'Set a per-dream call limit')
    argv = ['observatory.memory_worker', settings['PILOT_SPACE'], 'run', '--hybrid',
            '--reflection-limit', str(limit)]
    env = dict(OBSERVATORY_EMBED_REVISION=revision)
    if settings.get('PILOT_PROCESS') == 'roles':
        remote = settings.get('PILOT_ALLOW_OPENAI') == 'yes'
        origin = settings.get('PILOT_LLAMA_ORIGIN') or ORIGIN
        routes = model_routes.Routes(profile.parent, allow_openai=remote, reserved=reserved, llama_origin=origin)
        env['OBSERVATORY_LLAMA_ORIGIN'] = origin
        require(routes.external == remote, 'OpenAI authorization must match configured roles')
        argv += ['--model-keys', str(profile.parent)]
        if remote:
            argv.append('--allow-openai')
    else:
        require(settings.get('PILOT_PROCESS') == 'local', 'Processing not authorized')
        private(profile)
        spec = json.loads(profile.read_text(), object_pairs_hook=_unique)
        require(set(spec) <= {'url', 'model', 'tokens', 'context', 'timeout'} and spec['url'] == ORIGIN,
                'Use only the dedicated pilot model origin')
        local = llama.Profile(**spec)
        embed = settings['PILOT_EMBED_MODEL']
        llama.Profile(url=ORIGIN, model=embed)
        argv += ['--interpreter', 'llama/' + local.model, '--profile', str(profile)]
        env.update(LLAMA_ORIGIN=ORIGIN, LLAMA_KEY_ORIGIN=ORIGIN,
                   OBSERVATORY_EMBED_URL=ORIGIN, OBSERVATORY_EMBED_MODEL=embed)
    if settings.get('PILOT_SEMANTIC_THEMES') == 'on':
        argv.append('--semantic-themes')
    if seconds := settings.get('PILOT_DREAM_SECONDS'):
        require(1 <= int(seconds) <= 31536000, 'Invalid dream interval')
        argv += ['--dream-seconds', str(int(seconds))]
    if settings.get('PILOT_INCREMENTAL') == 'on':
        from observatory.incremental import Policy
        require(seconds, 'Incremental dreaming requires a schedule')
        policy = Policy(settings.get('PILOT_DREAM_REVISION'), int(settings.get('PILOT_FULL_EVERY') or 0), limit)
        argv += ['--incremental', '--dream-revision='+policy.revision, '--full-every', str(policy.refresh_every)]
    if similarity := settings.get('PILOT_SIMILARITY'):
        require(0 < float(similarity) <= 1, 'Set similarity in (0, 1]')
        argv += ['--similarity', str(float(similarity))]
    return argv, env


def enabled(settings):
    reader = settings.get('PILOT_READER', 'off')
    capture = settings.get('PILOT_CAPTURE_SCOPE', 'off')
    process = settings.get('PILOT_PROCESS', 'off')
    require(reader in ('off', 'on'), 'Invalid reader switch')
    require(capture in ('off', 'synthetic', 'personal'), 'Invalid capture scope')
    require(process in ('off', 'local', 'roles'), 'Invalid processing switch')
    allow = settings.get('PILOT_ALLOW_OPENAI', 'no')
    network = settings.get('PILOT_MODEL_NETWORK')
    require(allow in ('yes', 'no'), 'Invalid OpenAI switch')
    semantic = settings.get('PILOT_SEMANTIC_RECALL', 'off')
    cues = settings.get('PILOT_CUE_OPENAI', 'no')
    require(semantic in ('on','off') and cues in ('yes','no'), 'Invalid semantic reader controls')
    if semantic == 'on':
        require(reader == 'on' and network in ('internal','external'), 'Semantic recall needs reader and model network')
    if cues == 'yes':
        require(semantic == 'on' and allow == 'yes', 'External cues require explicit authorization')
    reuse = settings.get('PILOT_INCREMENTAL','off')
    require(reuse == 'off' or (reuse == 'on' and process != 'off'), 'Invalid incremental processing switch')
    require(reuse == 'on' or not (settings.get('PILOT_DREAM_REVISION') or settings.get('PILOT_FULL_EVERY')),
            'Dream cache settings require incremental processing')
    if process == 'local':
        require((settings.get('PILOT_LLAMA_ORIGIN') or ORIGIN) == ORIGIN, 'Legacy local profile requires fixed origin')
    if allow == 'yes' or network == 'external':
        require(allow == 'yes' and network == 'external' and (process == 'roles' or (process == 'off' and cues == 'yes')),
                'External network requires explicit OpenAI role authorization')
    themes = settings.get('PILOT_SEMANTIC_THEMES','off')
    require(themes=='off' or (themes=='on' and process!='off'), 'Semantic themes require processing')
    roles = ['web']
    if reader == 'on':
        require(re.fullmatch('[a-zA-Z0-9._:-]{1,80}', settings.get('PILOT_INSTANCE', '')),
                'Set the isolated instance name')
        roles.append('reader')
    if capture != 'off':
        require(reader == 'on', 'Capture requires a reader binding')
        require(settings.get('PILOT_CAPTURE_MODE', 'human') in ('human', 'episodes'), 'Invalid capture mode')
        roles.append('writer')
    if process != 'off':
        require(network in ('internal','external'), 'Missing private model override')
        roles.append('worker')
    if capture != 'off' or process != 'off' or semantic == 'on':
        require(re.fullmatch('[0-9a-f]{32}', settings.get('PILOT_SPACE', '')), 'Set one notebook ID')
    return roles


def plan(settings, roles, keys, config, data):
    # Validate the complete configuration before opening any endpoint. Only put
    # per-process settings into that child's environment, never into argv/logs.
    jobs = {}
    seen = set()
    for role in roles:
        if role == 'worker' and settings.get('PILOT_PROCESS') == 'roles':
            # Also protect connector tokens when their services are disabled.
            reserved = seen | {credential(keys/name) for name in ('reader', 'writer')
                               if name not in roles and (keys/name).exists()}
            argv, env = worker_config(settings, keys/'profile.json', reserved)
            env.update(OBSERVATORY_CONFIG=str(config), OBSERVATORY_DATA=str(data))
            jobs[role] = env, argv
            continue
        key = credential(keys/role)
        require(key not in seen, 'Use separate credentials')
        seen.add(key)
        env = dict(OBSERVATORY_CONFIG=str(config), OBSERVATORY_DATA=str(data))
        argv = None
        if role == 'web':
            env.update(OBSERVATORY_PASSWORD=key)
        elif role == 'worker':
            argv, extra = worker_config(settings, keys/'profile.json')
            env.update(extra, LLAMA_KEY=key)
        else:
            require(re.fullmatch('[0-9a-f]{64}', key), 'Expected a 32-byte lowercase hex token')
            env.update(OBSERVATORY_INSTANCE=settings['PILOT_INSTANCE'])
            if role == 'reader':
                env.update(OBSERVATORY_RECALL='unified', OBSERVATORY_LINK_TOKEN=key)
            else:
                env.update(OBSERVATORY_CAPTURE_TOKEN=key, OBSERVATORY_CAPTURE_SCOPE=settings['PILOT_CAPTURE_SCOPE'],
                           OBSERVATORY_CAPTURE_MODE=settings.get('PILOT_CAPTURE_MODE', 'human'),
                           OBSERVATORY_CAPTURE_SPACES=settings['PILOT_SPACE'])
        jobs[role] = env, argv
    if settings.get('PILOT_SEMANTIC_RECALL') == 'on':
        # Independently authorize the cue destination, even for a cloud worker.
        # Validate before starting web; the reader itself only loads the embedding binding.
        from observatory import model_routes
        remote = settings.get('PILOT_CUE_OPENAI') == 'yes'
        origin = settings.get('PILOT_LLAMA_ORIGIN') or ORIGIN
        reserved = seen | {credential(keys/name) for name in ('writer','worker') if (keys/name).exists()}
        routes = model_routes.Routes(keys, embedding_only=True, allow_openai=remote,
                                     llama_origin=origin, reserved=reserved)
        require(routes.external == remote, 'Cue authorization must match embedding provider')
        revision = settings.get('PILOT_EMBED_REVISION','')
        budget = int(settings.get('PILOT_EMBED_MS') or 100)
        require(1 <= budget <= 150 and re.fullmatch(r'[\w.:/+-]{1,180}', revision),
                'Set a 1–150 ms query budget and embedding revision')
        legacy = settings.get('PILOT_PROCESS') == 'local'
        if legacy:
            require(routes.roles['embedding'].model == settings['PILOT_EMBED_MODEL'], 'Match legacy embedding model')
        jobs['reader'][0].update(OBSERVATORY_CUE_KEYS=str(keys), OBSERVATORY_CUE_SPACE=settings['PILOT_SPACE'],
                                 OBSERVATORY_CUE_OPENAI='yes' if remote else 'no', OBSERVATORY_LLAMA_ORIGIN=origin,
                                 OBSERVATORY_EMBED_REVISION=revision, OBSERVATORY_EMBED_MS=str(budget),
                                 OBSERVATORY_CUE_LEGACY='yes' if legacy else 'no')
    return jobs


def child(role, path, env, argv):
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    os.environ.update(env)
    try:
        if role == 'worker':
            from observatory import memory_worker
            sys.argv = argv
            memory_worker.main()
        else:
            serve(role, path)
    except Exception as exc:
        print(f'{role} failed ({type(exc).__name__})', file=sys.stderr, flush=True)
        raise SystemExit(1) from None


def supervise(jobs, paths, data, settings):
    # The single-threaded Linux parent never runs an ASGI server or opens a
    # database. Fork before starting any child threads; inherit the mount locks.
    ctx = multiprocessing.get_context('fork')
    children = []
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    def running():
        for proc in children:
            if proc.exitcode is not None:
                print(f'{proc.name} exited unexpectedly; stopping Observatory', file=sys.stderr, flush=True)
                raise RuntimeError('Required process exited')
        return not stopping

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        for role, (env, argv) in jobs.items():
            if not running():
                break
            proc = ctx.Process(name=role, target=child, args=(role, paths.get(role), env, argv))
            proc.start()
            children.append(proc)
            # Initialize the store before opening dependent routes. Start the
            # worker last; no processing if any earlier role fails to start.
            deadline = time.monotonic() + 45
            while running():
                try:
                    check(role, paths.get(role), data, settings)
                    break
                except Exception:
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f'{role} readiness timed out') from None
                    time.sleep(.1)
        while running():
            time.sleep(.1)
    finally:
        for proc in reversed(children):
            if proc.is_alive():
                proc.terminate()
        deadline = time.monotonic() + 220
        for proc in children:
            proc.join(max(0, deadline - time.monotonic()))
        for proc in children:
            if proc.is_alive():
                proc.kill()
            proc.join()
        if stopping and any(p.exitcode != 0 for p in children):
            raise RuntimeError('Unclean shutdown')


def main(args, *, app=Path('/app'), run=Path('/run'), config=Path('/config'), data=Path('/data')):
    os.umask(0o077)
    settings = {k: v for k, v in os.environ.items() if k.startswith('PILOT_')}
    os.environ.clear()
    require(os.getuid() and os.getgid(), 'Use a dedicated non-root UID and GID')
    revision = settings['PILOT_REVISION']
    require(re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', revision) and (app/'REVISION').read_text().strip() == revision,
            'Image revision mismatch')
    roles = enabled(settings)
    sockets, keys = run/'sockets', run/'keys'
    paths = {role: sockets/role/'pilot.sock' for role in ROUTES}
    if args == ['check']:
        for role in roles:
            check(role, paths.get(role), data, settings)
        return
    require(args == ['run'], 'Expected run or check')
    with ExitStack() as stack:
        for folder in (config, data, keys, sockets):
            private(folder, directory=True)
            if folder in (data, sockets):
                fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
                stack.callback(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        jobs = plan(settings, roles, keys, config, data)
        for role, path in paths.items():
            if role in roles:
                path.parent.mkdir(mode=0o700, exist_ok=True)
            if path.parent.exists():
                private(path.parent, directory=True)
                if role not in roles and path.is_socket() and not path.is_symlink():
                    # Only remove a disabled role's stale socket under its own
                    # lock. Never unlink a live endpoint of the old launcher.
                    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY)
                    stack.callback(os.close, fd)
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    path.unlink()
        supervise(jobs, paths, data, settings)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Exception as exc:
        sys.exit(f'Pilot startup/check failed ({type(exc).__name__}); verify revision, mounts and role settings')
