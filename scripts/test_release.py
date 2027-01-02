"""Offline checks: no Docker daemon or Gitea credentials."""
from io import BytesIO
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import release as r

HOST = "git.example.org"
REV = "1" * 64
IID = "sha256:" + "a" * 64
DIGEST = "sha256:" + "b" * 64


class ReleaseTests(unittest.TestCase):
    def test_plans_and_archives(self):
        for app in r.IMAGES:
            tag = r.current_tag(app)
            version = tag.split("/v")[1]
            images = r.plan(tag, HOST, "lab")
            assets = r.bundle(app, version, images[0][2])
            self.assertEqual(assets, r.bundle(app, version, images[0][2]))
            name = f"{app}-{version}.zip"
            digest = sha256(assets[name]).hexdigest()
            self.assertEqual(assets[name + ".sha256"], f"{digest}  {name}\n".encode())
            with ZipFile(BytesIO(assets[name])) as z:
                self.assertIsNone(z.testzip())
                root = Path(__file__).resolve().parents[1]
                notices = ("LICENSE", "LICENSE-CC-BY-SA-4.0", "LICENSING.md")
                for notice in notices:
                    self.assertEqual(z.read(f"{app}/{notice}"), (root / notice).read_bytes())
                    self.assertIn("!" + notice, z.read(f"{app}/.dockerignore").decode().splitlines())
                for _, dockerfile, _ in images:
                    self.assertIn("COPY " + " ".join(notices) + " /usr/share/doc/resonance/",
                                  z.read(f"{app}/{dockerfile}").decode().splitlines())
                self.assertNotIn(f"{app}/.env", z.namelist())
                self.assertIn(images[0][2], z.read(f"{app}/compose.registry.yaml").decode())
                for _, dockerfile, _ in images:
                    self.assertIn(f"{app}/{dockerfile}", z.namelist())

    def test_observatory_consumer_files(self):
        # Inspect the same Git index as the release, independently of bundle.files.
        # Check known route/fixture inputs even if accidentally deleted from Git.
        required = {
            "observatory/notebook.html", "observatory/incremental.py", "observatory/dreaming.py",
            "observatory/fields.py", "observatory/memory_inference.py",
        }
        tracked = subprocess.check_output([
            "git", "ls-files", "-z", "--", ":(glob)observatory/*.html",
            ":(glob)observatory/static/*", ":(glob)tests/*.json",
        ], cwd=r.ROOT / "apps/observatory", text=True)
        required.update(tracked.rstrip("\0").split("\0"))
        with self.observatory_zip() as archive:
            exclusions = archive.read('observatory/.dockerignore').decode().splitlines()
            for rule in ('!observatory/', '!observatory/*.html', '!observatory/*.py',
                         '!observatory/static/', '!observatory/static/*.css', '!observatory/static/*.js'):
                self.assertIn(rule, exclusions)
            missing = {"observatory/" + name for name in required} - set(archive.namelist())
            self.assertFalse(missing, sorted(missing))
            for name in required:
                if name.endswith(".json"):
                    with self.subTest(fixture=name):
                        json.loads(archive.read("observatory/" + name))

    def observatory_zip(self):
        tag = r.current_tag("observatory")
        version = tag.split("/v")[1]
        image = r.plan(tag, HOST, "lab")[0][2]
        assets = r.bundle("observatory", version, image)
        return ZipFile(BytesIO(assets[f"observatory-{version}.zip"]))

    def test_extracted_observatory_notebook(self):
        python = os.environ.get("OBSERVATORY_PYTHON")
        if not python:
            python = r.ROOT / "apps/observatory/.venv/bin/python"
            if not python.is_file():
                self.skipTest("Observatory venv not available for extracted app smoke test")
        with tempfile.TemporaryDirectory() as tmp, self.observatory_zip() as archive:
            archive.extractall(tmp)
            # Use only the app's dependencies and the unpacked sources, never
            # the checkout, operational settings, external endpoints or ports.
            subprocess.run([python, "-I", "-B", "-"], text=True, input="""
import os
from pathlib import Path
import re
import sys
from fastapi.testclient import TestClient

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "tests")]
from observatory.main import app
from observatory import _pilot, memory_worker, linked, memory_models, fields
assert _pilot.enabled({}) == ['web']
assert _pilot.enabled(dict(PILOT_READER='on', PILOT_CAPTURE_SCOPE='synthetic',
    PILOT_INSTANCE='test', PILOT_PROCESS='roles', PILOT_SPACE='a'*32,
    PILOT_MODEL_NETWORK='internal')) == ['web', 'reader', 'writer', 'worker']

paths = ["/", "/notebook", "/model-setup"]
auth = ("owner", os.environ["OBSERVATORY_PASSWORD"])
with TestClient(app, follow_redirects=False) as client:
    headers = {"X-Observatory": "1"}
    sid = client.post("/api/v1/spaces", json={"agent":"test"}, auth=auth, headers=headers).json()["id"]
    book = f"/api/v1/spaces/{sid}/notebook"
    summary = client.get(book, auth=auth, headers=headers).json()
    assert summary["observer"] == "test" and summary["health"]["pilot"] is None
    for action, expected in [('dream', 'incremental'), ('cancel', None), ('rebuild', 'rebuild')]:
        state = client.get(book, auth=auth, headers=headers).json()['controls']
        reply = client.post(book+'/controls', auth=auth, headers=headers,
                            json=dict(action=action, generation=state['generation']))
        assert reply.status_code == 200 and reply.json()['dream_mode'] == expected, reply.text
    for path in paths:
        assert client.get(path).status_code == 401, path
        page = client.get(path, auth=auth)
        assert page.status_code == 200, (path, page.status_code)
        assert page.headers["content-type"].startswith("text/html") and page.content, path
        for asset in re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text):
            assert client.get(asset, auth=auth).status_code == 200, (path, asset)
""", cwd=Path(tmp) / "observatory", check=True, timeout=30, env={
                "OBSERVATORY_PASSWORD": "synthetic-release-test",
                "OBSERVATORY_CONFIG": str(Path(tmp) / "config"),
                "OBSERVATORY_DATA": str(Path(tmp) / "data"),
            })

    def test_bad_tags(self):
        for tag in ("forge/v1.2.3-rc1", "../foo", "observatory/v999.0.0", "latest"):
            with self.assertRaises(ValueError):
                r.plan(tag, HOST, "lab")

    def test_reject_untracked_and_symlink(self):
        from bundle import files
        with patch("bundle.subprocess.check_output", return_value=b"120000 abc 0\tforge/x.py\0"):
            with self.assertRaisesRegex(ValueError, "regular tracked"):
                files("forge")
        with patch("bundle.subprocess.check_output", return_value=b"100644 abc 0\t.env\0"):
            with self.assertRaisesRegex(ValueError, "Missing required"):
                files("forge")

    def test_rehearsal_uses_archive_and_never_authorizes_push(self):
        for app in r.IMAGES:
            tag = r.current_tag(app)
            images = r.plan(tag, HOST, "lab")
            assets = r.bundle(app, tag.split("/v")[1], images[0][2], REV)
            calls = []

            def simulate(cmd, **kw):
                calls.append(cmd[:2])
                if cmd[:2] == ["docker", "build"]:
                    self.assertNotEqual(kw["cwd"], images[0][0])
                    self.assertTrue((kw["cwd"] / app / "__init__.py").is_file())
                    if app == 'observatory':
                        self.assertIn('PILOT_REVISION=' + REV, cmd)
                    Path(cmd[cmd.index("--iidfile") + 1]).write_text(IID)
                else:
                    self.assertEqual(cmd[0], "sh")
                    self.assertEqual(cmd[-1], IID)

            with tempfile.TemporaryDirectory() as tmp, patch("release.subprocess.run", simulate), \
                    patch('release.supervisor_probe') as probe, patch('release.rehearse_supervisor') as full:
                dest = Path(tmp) / "out"
                r.prepare(app, images, assets, dest, REV, True)
                if app == 'observatory':
                    probe.assert_called_once_with(REV, '--preflight')
                    self.assertEqual(full.call_args.args[:2], (REV, IID))
                else:
                    probe.assert_not_called()
                    full.assert_not_called()
                self.assertEqual(len(calls), 2 * len(images))
                self.assertFalse((dest / "checked.json").exists())

    def test_full_kit_and_pinned_role_defaults(self):
        from bundle import supervised
        with self.observatory_zip() as z:
            def read(path):
                return z.read('observatory/' + path).decode()
            self.assertNotIn('observatory/.env.example', z.namelist())
            self.assertNotIn('observatory/build-image.sh', z.namelist())
            self.assertNotIn('observatory-CHANNEL', read('README.md'))
            revision = read('REVISION').strip()
            compose = read('compose.yaml')
            self.assertIn('entrypoint: [python, -B, -m, observatory._pilot]', compose)
            self.assertIn('network_mode: none', compose)
            self.assertNotIn('ports:', compose)
            self.assertNotIn('build:', compose)
            settings = read('pilot.env.example').splitlines()
            for line in ('PILOT_READER=off', 'PILOT_CAPTURE_SCOPE=off', 'PILOT_PROCESS=off',
                         'PILOT_DREAM_SECONDS=', 'PILOT_ALLOW_OPENAI=no', 'PILOT_REVISION=' + revision):
                self.assertIn(line, settings)
            for script in ('setup.sh', 'set-model.sh'):
                subprocess.run(['bash', '-n'], input=read(script), text=True, check=True)
        for tag in ('beta', 'latest', 'stable-' + REV, 'beta-' + 'b'*64):
            with self.assertRaises(ValueError):
                supervised({}, HOST + '/lab/observatory:' + tag, REV, 'beta')

    def test_supervisor_failure_prevents_receipt(self):
        images = r.plan(r.current_tag('observatory'), HOST, 'lab')
        assets = r.bundle('observatory', 'test', images[0][2], REV)
        def simulate(cmd, **kw):
            if cmd[:2] == ['docker', 'build']:
                Path(cmd[cmd.index('--iidfile') + 1]).write_text(IID)
        with tempfile.TemporaryDirectory() as tmp, patch('release.subprocess.run', simulate), \
                patch('release.run', side_effect=['', IID]), \
                patch('release.supervisor_probe', side_effect=[None, RuntimeError('restore failed')]) as probe:
            dest = Path(tmp) / 'out'
            with self.assertRaisesRegex(RuntimeError, 'restore failed'):
                r.prepare('observatory', images, assets, dest, REV, False)
            self.assertEqual(probe.call_args.args[:2], (REV, IID))
            self.assertEqual(Path(probe.call_args.args[-1]).name, 'compose.yaml')
            self.assertFalse((dest / 'checked.json').exists())
            with self.assertRaisesRegex(RuntimeError, 'does not match'):
                r.prepare('observatory', images, assets, dest / 'wrong', 'c'*64, False)
            self.assertEqual(probe.call_count, 2)

    def test_supervisor_refuses_existing_scratch_tag(self):
        with patch('release.run', return_value=IID), patch('release.subprocess.run') as call:
            with self.assertRaisesRegex(RuntimeError, 'Existing Observatory'):
                r.rehearse_supervisor(REV, IID, Path('.'))
            call.assert_not_called()

    def test_forge_checks_both_before_receipt(self):
        tag = r.current_tag("forge")
        images = r.plan(tag, HOST, "lab")
        assets = r.bundle("forge", tag.split("/v")[1], images[0][2])
        checked = []

        def simulate(cmd, **kw):
            if cmd[0] == "docker":
                self.assertEqual(cmd[1], "build")
                self.assertTrue((kw["cwd"] / cmd[cmd.index("-f")+1]).exists())
                Path(cmd[cmd.index("--iidfile")+1]).write_text(IID)
            else:
                self.assertEqual(cmd[-1], IID)
                checked.append(cmd[-2])
                if cmd[-2] == "forge-training":
                    raise subprocess.CalledProcessError(1, cmd)

        with tempfile.TemporaryDirectory() as tmp, patch("release.subprocess.run", simulate):
            dest = Path(tmp) / "out"
            with self.assertRaises(subprocess.CalledProcessError):
                r.prepare("forge", images, assets, dest, REV, False)
            self.assertEqual(checked, ["forge-controller", "forge-training"])
            self.assertFalse((dest / "checked.json").exists())

    def test_disabled_even_with_tokens(self):
        with patch.dict(os.environ, {"PUBLISH_IMAGES": "false", "REGISTRY_USER": "bot",
                                    "REGISTRY_TOKEN": "fake", "RELEASE_JOB_TOKEN": "fake",
                                    "TAG_REF": "refs/tags/forge/v1.2.3"}, clear=True), \
             patch("sys.argv", ["release.py", "publish", "forge/v1.2.3", HOST, "lab/repo"]), \
             patch("release.git", side_effect=[REV, "", REV, ""]), \
             patch("release.plan", return_value=[(None, None, "test")]), \
             patch("release.bundle", return_value={}), patch("release.release") as publish:
            with self.assertRaisesRegex(RuntimeError, "disabled"):
                r.main()
            publish.assert_not_called()

    def test_verify_pulled_digest_and_id(self):
        ref = HOST + "/lab/forge-controller:1.2.3"
        for digest, image in [(DIGEST, IID), (IID, IID), (DIGEST, DIGEST)]:
            results = ["", IID, "digest: " + DIGEST, "Digest: " + digest, image]
            with patch("release.run", side_effect=results) as docker, \
                 patch("registry.authorize", return_value="temporary"), \
                 patch("registry.manifest", side_effect=[None, None, DIGEST, DIGEST]):
                def push():
                    return r.push_images(HOST, "bot", "dummy-token", {ref: IID}, "10.0.0.1:3000")
                if digest == DIGEST and image == IID:
                    self.assertEqual(push(), [HOST + "/lab/forge-controller@" + DIGEST])
                else:
                    with self.assertRaisesRegex(RuntimeError, "verification failed"):
                        push()
                self.assertNotIn("dummy-token", repr(docker.call_args_list))
                self.assertEqual(docker.call_args_list[2].args[-2:],
                                 ("push", ref.replace(HOST, "10.0.0.1:3000")))
                self.assertEqual(docker.call_args_list[3].args[-2:], ("pull", ref))

    def test_reused_observatory_needs_supervisor_and_embedded_revision(self):
        ref = HOST + '/lab/observatory:beta-' + REV
        for embedded in ('development', REV):
            with patch('release.run', side_effect=['Digest: ' + DIGEST, IID, REV, embedded]) as docker, \
                    patch('registry.authorize', return_value='short'), \
                    patch('registry.manifest', return_value=DIGEST), patch('release.subprocess.run') as smoke:
                def push():
                    return r.push_images(HOST, 'bot', 'fixture', {ref: IID}, existing={ref: DIGEST}, revision=REV)
                if embedded != REV:
                    with self.assertRaisesRegex(RuntimeError, 'supervisor revision'):
                        push()
                    smoke.assert_not_called()
                else:
                    self.assertEqual(push(), [HOST + '/lab/observatory@' + DIGEST])
                    smoke.assert_called_once()
                args = docker.call_args.args
                self.assertIn('--network=none', args)
                self.assertIn(IID, args)
                self.assertIn('import _pilot', args[-1])

    def test_private_route_and_credentials(self):
        self.assertEqual(r.registry.route(HOST, ""), HOST)
        for invalid in ["http://bridge:3000", "8.8.8.8:3000", "127.0.0.1:5000", "x:65536"]:
            with self.assertRaises(ValueError):
                r.registry.route(HOST, invalid)
        with patch("registry.get", return_value=(200, b'{"token":"short"}')) as get:
            bearer = r.registry.authorize(HOST, "lab/image", "bot", "long-secret")
            self.assertEqual(get.call_args.args[0], HOST)
            self.assertIn("repository%3Alab%2Fimage%3Apull%2Cpush", get.call_args.args[1])
            with tempfile.TemporaryDirectory() as tmp:
                r.registry.configure(tmp, HOST, "bridge:3000", bearer)
                config = (Path(tmp) / "config.json").read_text()
                self.assertNotIn("long-secret", config)
                self.assertEqual(r.json.loads(config)["auths"]["bridge:3000"], {"registrytoken": "short"})

    def test_registry_errors_are_not_missing_tags(self):
        for status in (401, 403, 404, 500):
            with patch("registry.get", return_value=(status, b'{"errors":[{"code":"DENIED"}]}')):
                with self.assertRaises(RuntimeError):
                    r.registry.manifest(HOST, "lab/image", "1.2.3", "short")

    def test_conflicting_registry_state_never_pushes(self):
        ref = HOST + "/lab/forge-controller:1.2.3"
        for expected, actual in [({}, DIGEST), ({ref: DIGEST}, None), ({ref: DIGEST}, IID)]:
            with patch("release.run") as docker, patch("registry.authorize"), \
                 patch("registry.manifest", return_value=actual):
                with self.assertRaisesRegex(RuntimeError, "Unexpected registry"):
                    r.push_images(HOST, "bot", "secret", {ref: IID}, existing=expected)
                docker.assert_not_called()

    def test_resume_reuses_controller_and_pushes_only_training(self):
        refs = [t[2] for t in r.plan(r.current_tag("forge"), HOST, "lab")]
        results = ["Digest: " + DIGEST, IID, REV, "", IID, "digest: " + DIGEST,
                   "Digest: " + DIGEST, IID]
        with patch("release.run", side_effect=results) as docker, patch("release.subprocess.run") as smoke, \
             patch("registry.authorize", return_value="short"), \
             patch("registry.manifest", side_effect=[DIGEST, None, DIGEST, DIGEST, None, DIGEST, DIGEST, DIGEST]):
            pins = r.push_images(HOST, "bot", "secret", {refs[0]: None, refs[1]: IID},
                                 existing={refs[0]: DIGEST}, revision=REV)
            self.assertEqual([c.args[-1] for c in docker.call_args_list if c.args[3] == "push"], [refs[1]])
            self.assertEqual(smoke.call_args.args[0][-2:], ["forge-controller", IID])
            self.assertEqual(len(pins), 2)

    def test_recovery_builds_only_missing_training_image(self):
        tag = r.current_tag("forge")
        images = r.plan(tag, HOST, "lab")
        controller, training = [item[2] for item in images]
        assets = r.bundle("forge", tag.split("/v")[1], controller)
        with patch.dict(os.environ, {"TAG_REF": "refs/heads/main"}), \
             patch("release.git", side_effect=[REV, REV, "", ""]):
            revision, pins = r.recovery(images, tag, REV, "17", r.json.dumps({"forge-controller": DIGEST}))
        self.assertEqual(pins, {controller: DIGEST})

        def simulate(cmd, **kw):
            if cmd[0] == "docker":
                self.assertIn("Dockerfile.training", cmd)
                Path(cmd[cmd.index("--iidfile")+1]).write_text(IID)
            else:
                self.assertEqual(cmd[-2], "forge-training")

        with tempfile.TemporaryDirectory() as tmp, patch("release.subprocess.run", simulate):
            ids = r.prepare("forge", images, assets, Path(tmp) / "out", revision, False, pins)
            self.assertEqual(ids, {training: IID})

    def test_recovery_requires_main_and_unchanged_app(self):
        images = r.plan(r.current_tag("forge"), HOST, "lab")
        with patch.dict(os.environ, {"TAG_REF": "refs/heads/main"}), \
             patch("release.git", side_effect=[REV, REV, "", subprocess.CalledProcessError(1, "git")]):
            with self.assertRaises(subprocess.CalledProcessError):
                r.recovery(images, r.current_tag("forge"), REV, "17", "{}")
        with patch.dict(os.environ, {"TAG_REF": "refs/heads/other"}):
            with self.assertRaisesRegex(RuntimeError, "main only"):
                r.recovery(images, r.current_tag("forge"), REV, "17", "{}")

    def test_existing_draft_content_and_identity(self):
        tag = "forge/v1.2.3"
        assets = {"test.zip": b"zip"}
        draft = dict(id=17, draft=True, tag_name=tag, body="notes", target_commitish=REV,
                     assets=[{"name":"test.zip", "size":3}])
        for edits, data in [({"draft":False}, b"zip"), ({"target_commitish":"other"}, b"zip"),
                            ({}, b"bad"), ({}, b"zip")]:
            api, push = Mock(), Mock(return_value=["one@" + DIGEST])
            api.request.side_effect = [{**draft, **edits}, draft, {"draft":False, "tag_name":tag}]
            api.download.return_value = data
            if edits or data != b"zip":
                with self.assertRaises(RuntimeError):
                    r.release(api, tag, REV, "notes", assets, push, "17")
                push.assert_not_called()
            else:
                r.release(api, tag, REV, "notes", assets, push, "17")
                self.assertEqual(api.request.call_args.args[:2], ("PATCH", "/17"))
            self.assertNotIn("POST", [x.args[0] for x in api.request.call_args_list])

    def test_release_order_and_failures(self):
        tag = "forge/v1.2.3"
        assets = {"test.zip": b"zip", "test.zip.sha256": b"checksum"}
        items = [{"name": n, "size": len(b)} for n, b in assets.items()]
        for failure in ("upload", "push", None):
            api = Mock()
            draft = {"draft": True, "id": 1}
            api.request.side_effect = [draft, *items, {**draft, "assets":
                items[:1] if failure == "upload" else items}, {"draft": False, "tag_name": tag}]

            def push():
                self.assertEqual(api.request.call_count, 4)
                if failure == "push":
                    raise RuntimeError("partial push")
                return ["one@" + DIGEST, "two@" + DIGEST]

            if failure:
                with self.assertRaises(RuntimeError):
                    r.release(api, tag, REV, "notes", assets, push)
                self.assertNotIn("PATCH", [x.args[0] for x in api.request.call_args_list])
            else:
                r.release(api, tag, REV, "notes", assets, push)
                method, path, data = api.request.call_args.args
                self.assertEqual((method, path, data["draft"]), ("PATCH", "/1", False))
                self.assertIn("two@" + DIGEST, data["body"])

    def test_alias_put_preserves_bytes_and_cannot_replace_exact_tag(self):
        data = b'{"schemaVersion":2, "mediaType":"application/vnd.oci.image.index.v1+json"}'
        with patch("registry.http.client.HTTPSConnection") as connect:
            conn = connect.return_value
            with self.assertRaises(ValueError):
                r.registry.put_alias(HOST, "lab/image", "1.2.3", "short", data)
            connect.assert_not_called()
            conn.getresponse.return_value.status = 201
            r.registry.put_alias(HOST, "lab/image", "latest", "short", data)
            connect.assert_called_once_with(HOST, timeout=60)
            conn.request.assert_called_once_with("PUT", "/v2/lab/image/manifests/latest", data,
                {"Authorization": "Bearer short", "Content-Type": r.json.loads(data)["mediaType"]})
            conn.getresponse.return_value.status = 307
            with self.assertRaisesRegex(RuntimeError, "HTTP 307"):
                r.registry.put_alias(HOST, "lab/image", "1.2", "short", data)


class FloatingTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock(host=HOST, repo="Lab/repo")
        self.data = b'{"schemaVersion":2, "mediaType":"application/vnd.oci.image.index.v1+json"}'
        self.digest = "sha256:" + sha256(self.data).hexdigest()
        self.pins = [f"{HOST}/lab/forge-{image}@{self.digest}" for image in ("controller", "training")]
        self.tags = {}
        self.puts = []

        def put(host, name, alias, bearer, data):
            self.assertEqual(data, self.data)
            self.assertEqual(host, HOST)
            self.puts.append((name, alias))
            self.tags[name, alias] = self.digest

        self.enterContext(patch("registry.authorize", return_value="short"))
        self.source = self.enterContext(patch("registry.manifest_bytes", return_value=self.data))
        self.read = self.enterContext(patch("registry.manifest",
            side_effect=lambda host, name, tag, bearer: self.tags.get((name, tag))))
        self.enterContext(patch("registry.put_alias", put))

    def release(self, version="1.9.10", **overrides):
        body = "notes\n\n## Verified images\n\n" + "\n".join(f"- `{p}`" for p in self.pins)
        return dict(dict(tag_name="forge/v" + version, draft=False, prerelease=False, body=body),
                    **overrides)

    def promote(self, *pages):
        self.api.request.side_effect = [*pages, []]
        r.floating.promote(self.api, "forge/v1.9.10", "bot", "secret", self.pins)

    def test_pair_retry_and_stable_only(self):
        page = [self.release(), self.release("2.0.0", draft=True),
                self.release("3.0.0", prerelease=True), self.release("4.0.0-rc1"),
                self.release(tag_name="distillery/v8.0.0")]
        self.promote(page)
        self.promote(page)
        self.assertCountEqual(self.puts, [(f"lab/forge-{name}", "1.9")
                                         for name in ("controller", "training")])
        self.assertNotIn('latest', [call.args[2] for call in self.read.call_args_list])

    def test_numeric_paging_and_backports(self):
        self.promote([self.release()], [self.release("1.9.11")])
        self.assertFalse(self.puts)
        self.promote([self.release()], [self.release("1.10.0")])
        self.assertEqual([alias for _, alias in self.puts], ["1.9", "1.9"])

    def test_advance_known_older_alias(self):
        self.tags["lab/forge-controller", "1.9"] = IID
        previous = self.release("1.9.9")
        previous["body"] = previous["body"].replace(self.digest, IID)
        self.promote([self.release(), previous])
        self.assertEqual(len(self.puts), 2)

    def test_unpublished_or_unverified_pair_never_writes(self):
        for release in [self.release(draft=True), self.release(prerelease=True),
                        self.release(body="no pins")]:
            with self.assertRaises(RuntimeError):
                self.promote([release])
        self.source.side_effect = [self.data, self.data + b" "]
        with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
            self.promote([self.release()])
        self.assertFalse(self.puts)

    def test_unknown_and_racing_aliases(self):
        self.tags["lab/forge-training", "1.9"] = IID
        with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
            self.promote([self.release()])
        self.read.side_effect = [None] * 2 + [DIGEST]
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            self.promote([self.release()])
        self.assertFalse(self.puts)

    def test_read_back_required(self):
        self.read.side_effect = [None] * 6
        with self.assertRaisesRegex(RuntimeError, "verification failed"):
            self.promote([self.release()])
        self.assertEqual(len(self.puts), 1)


if __name__ == "__main__":
    unittest.main(buffer=True)
