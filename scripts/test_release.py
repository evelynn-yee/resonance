"""Offline checks: no Docker daemon or Gitea credentials."""
from io import BytesIO
from hashlib import sha256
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
            assets = r.bundle(app, tag.split("/v")[1], images[0][2])
            calls = []

            def simulate(cmd, **kw):
                calls.append(cmd[:2])
                if cmd[:2] == ["docker", "build"]:
                    self.assertNotEqual(kw["cwd"], images[0][0])
                    self.assertTrue((kw["cwd"] / app / "__init__.py").is_file())
                    Path(cmd[cmd.index("--iidfile") + 1]).write_text(IID)
                else:
                    self.assertEqual(cmd[0], "sh")
                    self.assertEqual(cmd[-1], IID)

            with tempfile.TemporaryDirectory() as tmp, patch("release.subprocess.run", simulate):
                dest = Path(tmp) / "out"
                r.prepare(app, images, assets, dest, REV, True)
                self.assertEqual(len(calls), 2 * len(images))
                self.assertFalse((dest / "checked.json").exists())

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
            results = ["", "", IID, "digest: " + DIGEST, "Digest: " + digest, image]
            with patch("release.run", side_effect=results) as docker:
                def push():
                    return r.push_images(HOST, "bot", "dummy-token", {ref: IID})
                if digest == DIGEST and image == IID:
                    self.assertEqual(push(), [HOST + "/lab/forge-controller@" + DIGEST])
                else:
                    with self.assertRaisesRegex(RuntimeError, "verification failed"):
                        push()
                login = docker.call_args_list[0]
                self.assertNotIn("dummy-token", login.args)
                self.assertEqual(login.kwargs["input"], "dummy-token")
                self.assertIn("--password-stdin", login.args)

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


if __name__ == "__main__":
    unittest.main(buffer=True)
