"""MS1 contract tests; never contact an operator cluster."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import installer as app

CONFIG = {
    "context": "default",
    "namespace": "test",
    "public_url": "https://agent.example.test",
    "storage_class": "local-path",
    "ingress_class": "traefik",
    "storage_size": "10Gi",
    "mode": "username-password",
    "username": "owner",
    "installation_id": "a" * 32,
}


class MS1(unittest.TestCase):
    def test_authentication_choices_are_native_not_ingress_auth(self):
        import json

        native = app.render(app.validate(CONFIG.copy()))
        c = dict(
            CONFIG, mode="oidc", issuer="https://id.example.test", client_id="hermes"
        )
        del c["username"]
        oidc = app.render(app.validate(c))
        settings = json.loads(
            next(o for o in oidc if o["kind"] == "ConfigMap")["data"]["config.yaml"]
        )
        self.assertEqual(settings["dashboard"]["oauth"]["provider"], "self-hosted")
        self.assertNotIn("secretKeyRef", json.dumps(oidc))
        for objects in [native, oidc]:
            route = next(o for o in objects if o["kind"] == "Ingress")
            self.assertNotIn("annotations", route["metadata"])
        self.assertEqual(
            app.provider(CONFIG), "basic"
        )  # Upstream native form-provider identifier.
        with self.assertRaises(app.InputError):
            app.validate(dict(CONFIG, mode="basic"))

    def test_explicit_proxy_trust_enables_secure_forwarded_scheme(self):
        import json

        c = dict(CONFIG, trusted_proxies="10.42.0.0/24")
        objects = app.render(app.validate(c))
        settings = json.loads(
            next(o for o in objects if o["kind"] == "ConfigMap")["data"]["config.yaml"]
        )
        self.assertEqual(settings["dashboard"]["trusted_proxies"], ["10.42.0.0/24"])
        with self.assertRaises((app.InputError, ValueError)):
            app.validate(dict(CONFIG, trusted_proxies="0.0.0.0/0"))

    def test_namespace_route_and_vendor_storage(self):
        c = app.validate(CONFIG.copy())
        objects = app.render(c)
        claims = [o for o in objects if o["kind"] == "PersistentVolumeClaim"]
        self.assertEqual([o["metadata"]["name"] for o in claims], ["home"])
        route = next(o for o in objects if o["kind"] == "Ingress")
        self.assertEqual(route["spec"]["ingressClassName"], "traefik")
        self.assertEqual(route["spec"]["rules"][0]["host"], "agent.example.test")
        self.assertNotIn("tls", route["spec"])
        for o in objects:
            if o["kind"] != "Namespace":
                self.assertEqual(o["metadata"]["namespace"], "test")
        pod = next(o for o in objects if o["kind"] == "Deployment")["spec"]["template"][
            "spec"
        ]
        self.assertFalse(pod["automountServiceAccountToken"])
        mounts = pod["containers"][0]["volumeMounts"]
        self.assertNotIn("/workspace", [m["mountPath"] for m in mounts])
        self.assertIn('exec /opt/hermes/docker/entrypoint-dispatch.sh', pod['containers'][0]['command'][2])


class Safety(unittest.TestCase):
    def test_oidc_password_flag_rejected_before_cluster_access(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        c = dict(
            CONFIG, mode="oidc", issuer="https://id.example.test", client_id="hermes"
        )
        del c["username"]
        with (
            patch.object(
                app, "namespace_state", side_effect=AssertionError("cluster contacted")
            ),
            self.assertRaises(app.InputError),
        ):
            app.install(
                c,
                SimpleNamespace(confirm="default/test", password_stdin=True),
                app.render(c),
            )

    def test_missing_dependency_is_guidance_only(self):
        from unittest.mock import patch

        with (
            patch.object(app.shutil, "which", return_value=None),
            patch.object(app.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(app.InputError, "curl -fL"):
                app.prerequisites(CONFIG)
            run.assert_not_called()

    def test_preflight_cannot_consume_password_stdin(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        with (
            patch.object(app, "prerequisites"),
            patch.object(
                app.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout="ok"),
            ) as run,
        ):
            app.kube(CONFIG, "get", "namespace", "test")
            self.assertEqual(run.call_args.kwargs["input"], "")

    def test_bad_ssh_target_is_rejected_before_connection(self):
        with self.assertRaises(app.InputError):
            app.kube_command(
                dict(CONFIG, ssh_target="-Fattack@host", ssh_identity="/key"),
                ["get", "namespace", "test"],
            )

    def test_remote_transport_is_explicit_and_quoted(self):
        c = dict(
            CONFIG,
            ssh_target="bob@host.example",
            ssh_identity="/home/user/key with spaces",
        )
        argv = app.kube_command(c, ["get", "namespace", "test"])
        self.assertEqual(argv[0], "ssh")
        self.assertIn("BatchMode=yes", argv)
        self.assertIn("StrictHostKeyChecking=yes", argv)
        self.assertIn("/home/user/key with spaces", argv)
        self.assertIn("--namespace test", argv[-1])
        self.assertNotIn("sudo", argv[-1])

    def test_unmanaged_namespace_blocks_all_writes(self):
        from unittest.mock import patch

        c = CONFIG.copy()
        with (
            patch.object(app, "lookup", return_value="test|||Active"),
            self.assertRaises(app.InputError),
        ):
            app.namespace_state(c, app.render(c))

    def test_repeat_install_never_reads_password_or_writes(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        with (
            patch("reconcile.handle", return_value=False),
            patch.object(app, "namespace_state", return_value=True),
            patch.object(app, "object_exists", return_value=True),
            patch.object(app, "verify_release") as verify,
            patch.object(app, "deployment_spec", return_value=next(o for o in app.render(CONFIG)
                         if o["kind"] == "Deployment")["spec"]["template"]["spec"]),
            patch.object(app, "lookup", side_effect=lambda c, k, n, *a, **kw: n),
            patch.object(app, "kube", return_value='{"items": [{"metadata": {"name": "home"}}]}') as kube,
            patch.object(
                app, "basic_secret", side_effect=AssertionError("password accessed")
            ),
        ):
            app.install(
                CONFIG,
                SimpleNamespace(confirm="default/test", password_stdin=False),
                app.render(CONFIG),
            )
            verify.assert_called_once()
            self.assertFalse(
                any(
                    call.args[1] in ("create", "apply", "delete", "patch")
                    for call in kube.call_args_list
                )
            )

    def test_missing_home_never_reinitialized_for_existing_deployment(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        with (
            patch("reconcile.handle", return_value=False),
            patch.object(app, "namespace_state", return_value=True),
            patch.object(
                app,
                "object_exists",
                side_effect=lambda c, o: o["kind"] != "PersistentVolumeClaim",
            ),
            patch.object(app, "lookup", side_effect=lambda c, k, n, *a, **kw: n),
            patch.object(app, "kube", return_value='{"items": []}') as kube,
            self.assertRaises(app.InputError),
        ):
            app.install(
                CONFIG,
                SimpleNamespace(confirm="default/test", password_stdin=False),
                app.render(CONFIG),
            )
        kube.assert_called_once_with(CONFIG, "get", "persistentvolumeclaims", "-n", CONFIG["namespace"], "-o", "json")

    def test_partial_install_resumes_only_missing_owned_resources(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        with (
            patch.object(app, "require_single_layout"),
            patch("reconcile.handle", return_value=False),
            patch.object(app, "namespace_state", return_value=True),
            patch.object(
                app, "object_exists", side_effect=lambda c, o: o["kind"] != "Ingress"
            ),
            patch.object(app, "verify_release"),
            patch.object(app, "lookup", side_effect=lambda c, k, n, *a, **kw: n),
            patch.object(app, "kube") as kube,
        ):
            app.install(
                CONFIG,
                SimpleNamespace(confirm="default/test", password_stdin=False),
                app.render(CONFIG),
            )
            creates = [call for call in kube.call_args_list if call.args[1] == "create"]
            self.assertEqual(len(creates), 1)
            self.assertIn("Ingress", creates[0].kwargs["data"])

    def test_foreign_object_blocks_resume(self):
        from unittest.mock import patch

        with (
            patch.object(app, "lookup", return_value="gateway|foreign"),
            self.assertRaises(app.InputError),
        ):
            app.object_exists(CONFIG, app.render(CONFIG)[1])


class Configuration(unittest.TestCase):
    def test_protected_replay_and_correct_entrypoint(self):
        import json
        import subprocess
        import tempfile

        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "answers.json"
            target = Path(d) / "private" / "instance.json"
            source.write_text(
                json.dumps({k: v for k, v in CONFIG.items() if k != "installation_id"})
            )
            for _ in range(2):
                result = subprocess.run(
                    [
                        str(root / "configure.sh"),
                        "--non-interactive",
                        "--from",
                        str(source),
                        "--config",
                        str(target),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)
                self.assertTrue((root / "install.sh").is_file())
                result = subprocess.run(
                    [str(root / "install.sh"), "--config", str(target), "--render"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Ingress", result.stdout)


if __name__ == "__main__":
    unittest.main()
