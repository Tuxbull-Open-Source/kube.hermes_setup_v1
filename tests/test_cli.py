import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = {
    "context": "lab",
    "namespace": "hermes-lab",
    "public_url": "https://agent.example.test",
    "trusted_proxies": "192.0.2.10/32",
    "ingress_class": "traefik",
    "storage_size": "10Gi",
    "storage_class": "local-path",
    "mode": "username-password",
    "username": "owner",
}


class Cli(unittest.TestCase):
    def run_cli(self, name, *args, data=None):
        self.assertTrue((ROOT / name).is_file(), name + " entry point missing")
        return subprocess.run(
            [ROOT / name, *args],
            check=False,
            input=data,
            capture_output=True,
            text=True,
        )

    def test_replay_and_render(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d).chmod(0o700)
            src, dst = Path(d) / "answers.json", Path(d) / "instance.json"
            src.write_text(json.dumps(BASE))
            for _ in range(2):
                result = self.run_cli("configure.sh", "--non-interactive", "--from", src, "--config", dst)
                self.assertEqual(result.returncode, 0, result.stderr)
                result = self.run_cli("install.sh", "--config", dst, "--render")
                self.assertEqual(result.returncode, 0, result.stderr)
                items = json.loads(result.stdout)["items"]
                self.assertEqual(
                    sum(it["kind"] == "PersistentVolumeClaim" for it in items), 2
                )
                self.assertEqual(sum(it["kind"] == "Deployment" for it in items), 1)
                self.assertNotIn("Secret", [it["kind"] for it in items])

    def test_bad_answers_never_replace_file_or_disclose_values(self):
        for change in [
            {"public_url": "http://example.test"},
            {"public_url": "https://owner:***@example.test"},
            {"namespace": "default"},
            {"trusted_proxies": "0.0.0.0/0"},
            {"trusted_proxies": "*"},
            {"mode": "none"},
            {"password": "DO-NOT-PRINT"},
        ]:
            with self.subTest(change=list(change)), tempfile.TemporaryDirectory() as d:
                src, dst = Path(d) / "input", Path(d) / "output"
                src.write_text(json.dumps({**BASE, **change}))
                dst.write_text("untouched")
                p = self.run_cli("configure.sh", "--non-interactive", "--from", src, "--config", dst)
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(dst.read_text(), "untouched")
                self.assertNotIn("DO-NOT-PRINT", p.stdout + p.stderr)

    def test_interactive_and_oidc(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d).chmod(0o700)
            cfg = Path(d) / "cfg"
            answers = {
                **BASE,
                "mode": "oidc",
                "issuer": "https://id.example.test/issuer",
                "client_id": "hermes",
            }
            del answers["username"]
            src = Path(d) / "answers.json"
            src.write_text(json.dumps(answers))
            self.assertEqual(
                self.run_cli("configure.sh", "--non-interactive", "--config", cfg, "--from", src).returncode,
                0,
            )
            p = self.run_cli("install.sh", "--config", cfg, "--dry-run")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertNotIn("secretKeyRef", p.stdout)
            self.assertNotIn("client_secret", p.stdout)
            items = json.loads(p.stdout)["items"]
            container = next(o for o in items if o["kind"] == "Deployment")["spec"][
                "template"
            ]["spec"]["containers"][0]
            self.assertEqual(container["args"], ["gateway", "run", "--no-supervise"])
            self.assertEqual(container["workingDir"], "/opt/data")
            self.assertNotEqual(
                self.run_cli(
                    "install.sh", "--config", cfg, "--confirm", "lab/default"
                ).returncode,
                0,
            )

    def test_volume_initialization_preserves_owner_files(self):
        import os
        import sys

        sys.path.insert(0, str(ROOT / "lib"))
        from volumes import prepare

        with tempfile.TemporaryDirectory() as d:
            Path(d).chmod(0o700)
            home, workspace = Path(d) / "home", Path(d) / "workspace"
            home.mkdir()
            workspace.mkdir()
            uid, gid = os.getuid(), os.getgid()
            (workspace / "foreign").touch()
            with self.assertRaises(ValueError):
                prepare(home, workspace, "owner", uid, gid)
            (workspace / "foreign").unlink()
            prepare(home, workspace, "owner", uid, gid)
            self.assertEqual(list(workspace.iterdir()), [])
            self.assertEqual(workspace.stat().st_mode & 0o777, 0o700)
            for path in [home / "config.yaml", workspace / "user.txt"]:
                path.write_text("owner data")
            prepare(home, workspace, "owner", uid, gid)
            with self.assertRaises(ValueError):
                prepare(home, workspace, "other", uid, gid)
            for path in [home / "config.yaml", workspace / "user.txt"]:
                self.assertEqual(path.read_text(), "owner data")
