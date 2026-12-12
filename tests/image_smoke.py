"""Optional Linux image smoke: proot and an exported amd64 rootfs, no cluster or engine.
Runs the image's foreground gateway, not s6/PID 1. Only a loopback listener is opened.
"""

import argparse
import contextlib
import http.client
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from oidc_fixture import issuer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import installer as app


def run(root, proot, mode, persistent=None, signing=None):
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
        d = Path(tmp)
        home = (persistent or d) / "home"
        work = (persistent or d) / "work"
        policy = d / "policy"
        for folder in [home, work, policy, d / "tmp"]:
            folder.mkdir(exist_ok=True)
        (home / 'workspace').mkdir(exist_ok=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cfg = {
            "installation_id": "1" * 32,
            "namespace": "hermes-test",
            "context": "lab",
            "storage_class": "test",
            "ingress_class": "traefik",
            "storage_size": "10Gi",
            "workspace_size": "10Gi",
            "public_url": "https://agent.example.test",
            "trusted_proxies": "192.0.2.1/32",
            "mode": mode,
        }
        cfg.update(
            {"username": "owner"}
            if mode == "username-password"
            else {"issuer": "https://id.example.test", "client_id": "hermes"}
        )
        docs = app.revision_objects(app.validate(cfg))
        # Both providers can otherwise register independently from stale home settings.
        # Never inspect real credentials: these values belong only to this fixture.
        stale = {'dashboard': {'basic_auth': {'username': 'stale', 'password': 'fixture-only-stale-password'},
                               'oauth': {'self_hosted': {'issuer': 'https://stale.example.test', 'client_id': 'stale'}}},
                 'plugins': {'disabled': []}}
        (home / 'config.yaml').write_text(json.dumps(stale))
        (home / '.env').write_text(
            'HERMES_DASHBOARD_BASIC_AUTH_USERNAME=stale\n'
            'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=fixture-only-stale-password\n'
            'HERMES_DASHBOARD_OIDC_ISSUER=https://stale.example.test\n'
            'HERMES_DASHBOARD_OIDC_CLIENT_ID=stale\n'
            'HERMES_DASHBOARD_OIDC_CLIENT_SECRET=fixture-only-stale-secret\n')
        cm = next(o for o in docs if o["kind"] == "ConfigMap")
        settings = json.loads(cm["data"]["config.yaml"])
        settings["webapp"].update(
            host="127.0.0.1", port=port
        )  # Public URL independently engages the gate.
        if mode == "oidc":
            idp, url = issuer(d)
            stack.callback(idp.server_close)
            stack.callback(idp.shutdown)
            settings["dashboard"]["oauth"]["self_hosted"]["issuer"] = (
                url  # local issuer on a free TLS port
            )
        (policy / "config.yaml").write_text(json.dumps(settings))
        (policy / ".env").write_text(cm["data"][".env"].replace(cfg.get("issuer", "UNUSED"), url) if mode == "oidc" else cm["data"][".env"])
        pod = next(o for o in docs if o["kind"] == "Deployment")["spec"]["template"][
            "spec"
        ]["containers"][0]
        env = {
            "PATH": "/opt/hermes/bin:/opt/hermes/.venv/bin:/usr/local/bin:/usr/bin:/bin",
            "HOME": "/opt/data",
            "LANG": "C.UTF-8",
            "TMPDIR": "/tmp",
            "PYTHONDONTWRITEBYTECODE": "1",
            **{e["name"]: e["value"] for e in pod["env"] if "value" in e},
        }
        env.update(
            HERMES_RUNTIME_DIR="/opt/hermes/tools",
            HERMES_PYTHON="/opt/hermes/.venv/bin/python",
            HERMES_WEB_DIST="/opt/hermes/hermes_cli/web_dist",
            HERMES_TUI_DIR="/opt/hermes/ui-tui",
            XDG_RUNTIME_DIR="/tmp/hermes-runtime",
            HERMES_WRITE_SAFE_ROOT="/opt/data",
            PYTHONUNBUFFERED="1",
        )
        (d / "tmp" / "hermes-runtime").mkdir(mode=0o700)
        if mode == "oidc":
            env["SSL_CERT_FILE"] = "/tmp/issuer.crt"
            env["HERMES_DASHBOARD_OIDC_ISSUER"] = url
        password = secrets.token_urlsafe(24)
        if mode == "username-password":
            with (
                patch("sys.stdin.isatty", return_value=True),
                patch("sys.stderr.isatty", return_value=True),
                patch("getpass.getpass", return_value=password),
            ):
                values = app.basic_secret(cfg, False)["stringData"]
                if signing:
                    values["SECRET"] = signing
            env.update(
                {e["name"]: values[e["valueFrom"]["secretKeyRef"]["key"]]
                 for e in pod["env"] if "valueFrom" in e}
            )
        args = [
            str(proot),
            "-r",
            str(root),
            "-b",
            "/dev",
            "-b",
            "/proc",
            "-b",
            str(home) + ":/opt/data",
            "-b",
            str(work) + ":/opt/data/workspace",
            "-b",
            str(policy) + ":/opt/webapp-policy",
            "-b",
            str(d / "tmp") + ":/tmp",
            "-w",
            "/opt/data",
            "/opt/hermes/.venv/bin/hermes",
            *pod["args"],
        ]
        if "LD_LIBRARY_PATH" in os.environ:
            env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]

        def request(path, data=None, cookie=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {
                "Host": "agent.example.test",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-Forwarded-Proto": "https",
            }
            if cookie:
                headers["Cookie"] = cookie
            try:
                conn.request(
                    "POST" if data else "GET",
                    path,
                    json.dumps(data) if data else None,
                    headers,
                )
                r = conn.getresponse()
                request.location = r.getheader("Location")
                return r.status, r.read(), r.headers.get_all("Set-Cookie") or []
            finally:
                conn.close()

        cookie = None
        for attempt in range(2):
            if attempt:
                # Simulate operator edits made with the gateway stopped, not installer-owned files.
                user_model = home / "config.yaml"
                user_model.write_text(
                    '{"model":{"default":"fixture/user-selected-model"}}'
                )
                user_profile = home / "profiles" / "fixture-asleep" / "config.yaml"
                user_profile.parent.mkdir(parents=True, exist_ok=True)
                user_profile.write_text('{"model":{"default":"fixture/profile-model"}}')
            with (d / "run.log").open("w") as log:
                proc = subprocess.Popen(
                    args, env=env, stdout=log, stderr=log, start_new_session=True
                )
                try:
                    for _ in range(150):
                        try:
                            status, body, _ = request("/api/status")
                        except OSError:
                            status = 0
                        if status == 200:
                            break
                        if proc.poll() is not None:
                            break
                        time.sleep(1)
                    if status != 200:
                        # Output only error class names, not raw logs, paths, or credentials.
                        import re

                        classes = re.findall(
                            r"\b[A-Z][A-Za-z]+(?:Error|Exception)\b",
                            (d / "run.log").read_text(errors="replace"),
                        )
                        raise RuntimeError(
                            f"{mode}: no status response (HTTP {status}, process {proc.poll()}, error classes {sorted(set(classes))})"
                        )
                    status_doc = json.loads(body)
                    assert status_doc["auth_required"] is True and status_doc[
                        "auth_providers"
                    ] == [app.provider(cfg)], (
                        status_doc.get("auth_required"),
                        status_doc.get("auth_providers"),
                    )
                    assert request("/api/auth/me")[0] == 401
                    # Execute the shipped readiness check, changing only the isolated fixture port.
                    probe = list(pod["readinessProbe"]["exec"]["command"])
                    probe[3] = probe[3].replace("9120", str(port))
                    subprocess.run(
                        args[: args.index("/opt/hermes/.venv/bin/hermes")] + probe,
                        env=env,
                        check=True,
                        capture_output=True,
                        timeout=12,
                    )
                    if mode == "username-password":
                        scrub_check = ('import sys; sys.path.insert(0,"/opt/hermes"); '
                            'from terminal_backends.local_env_policy import _is_provider_env_blocklisted as blocked; '
                            'assert all(blocked(n, frozenset()) for n in '
                            '["HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH_2", "HERMES_DASHBOARD_BASIC_AUTH_SECRET_2"])')
                        subprocess.run(args[:args.index('/opt/hermes/.venv/bin/hermes')] +
                            ['/opt/hermes/.venv/bin/python', '-I', '-c', scrub_check], env=env,
                            check=True, capture_output=True, timeout=30)
                        if not attempt:
                            payload = {
                                "provider": "basic",
                                "username": "owner",
                                "password": secrets.token_hex(14),
                            }
                            assert request("/auth/password-login", payload)[0] == 401
                            payload["password"] = password
                            ok, _, cookies = request("/auth/password-login", payload)
                            assert ok == 200, ok
                            cookie = "; ".join(c.split(";", 1)[0] for c in cookies)
                        assert request("/api/auth/me", cookie=cookie)[0] == 200
                    else:
                        status, _, pkce = request("/auth/login?provider=self-hosted")
                        assert status == 302, status
                        app.check_oidc_redirect(cfg, status, request.location)
                        params = parse_qs(urlsplit(request.location).query)
                        assert params["code_challenge_method"] == ["S256"] and params[
                            "redirect_uri"
                        ] == [cfg["public_url"] + "/auth/callback"]
                        idp.challenge = params["code_challenge"][0]
                        pkce = "; ".join(c.split(";", 1)[0] for c in pkce)
                        status, _, authenticated = request(
                            "/auth/callback?"
                            + urlencode(
                                {"code": "fixture-code", "state": params["state"][0]}
                            ),
                            cookie=pkce,
                        )
                        assert status in (302, 303), status
                        cookie = "; ".join(c.split(";", 1)[0] for c in authenticated)
                        assert request("/api/auth/me", cookie=cookie)[0] == 200
                    html_status, html, _ = request("/", cookie=cookie)
                    assert html_status == 200 and b"<html" in html.lower(), html_status
                    if attempt:
                        assert (
                            "fixture/user-selected-model" in user_model.read_text()
                            and "fixture/profile-model" in user_profile.read_text()
                        )
                    assert not list(work.iterdir()), "Workspace no longer empty"
                finally:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
        print(
            mode
            + ": two real foreground gateway starts, expected provider only, anonymous 401, empty workspace"
            + (
                "; native password accepted, wrong password denied, original session survives restart"
                if mode == "username-password"
                else "; local HTTPS issuer, public S256 exchange, signed callback and authenticated identity"
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rootfs", type=Path)
    parser.add_argument("proot", type=Path)
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as shared:
        shared = Path(shared)
        signing = secrets.token_urlsafe(48)
        marker = shared / "home" / "user-preservation-marker"
        marker.parent.mkdir()
        marker.write_bytes(secrets.token_bytes(32))
        initial = marker.read_bytes()
        for m in ["username-password", "oidc", "username-password", "oidc"]:
            run(a.rootfs.resolve(), a.proot.resolve(), m, shared, signing)
            assert marker.read_bytes() == initial
        print("Shared home: native -> OIDC -> native -> OIDC; inactive config/.env providers denied; user marker preserved.")
