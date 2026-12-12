"""Disposable localhost API integration. Supply envtest's directory (etcd, kube-apiserver, kubectl).
No kubelet/controllers: the harness supplies status fields explicitly, and serves a TLS auth fixture.
Never uses the operator's kubeconfig. All writes are confined to the ephemeral loopback server.
"""

import argparse
import contextlib
import json
import os
import secrets
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from test_cli import BASE, ROOT


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/.well-known/openid-configuration":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"issuer": self.server.origin,
                "authorization_endpoint": self.server.origin + "/authorize",
                "token_endpoint": self.server.origin + "/token", "jwks_uri": self.server.origin + "/jwks",
                "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"],
                "scopes_supported": ["openid", "profile", "email"]}).encode())
        elif self.path == "/api/status":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "auth_required": self.server.gated,
                        "auth_providers": [self.server.provider],
                    }
                ).encode()
            )
        elif self.path == '/auth/login?provider=self-hosted':
            from urllib.parse import urlencode
            self.send_response(302)
            self.send_header('Location', 'https://id.example.test/authorize?' + urlencode({
                'client_id': 'hermes', 'redirect_uri': self.server.origin + '/auth/callback',
                'response_type': 'code', 'scope': 'openid profile email', 'state': 'fixture-state',
                'code_challenge': 'a' * 43, 'code_challenge_method': 'S256'}))
            self.end_headers()
        else:
            self.send_response(self.server.anon)
            self.end_headers()


def main(bins, modes=None):
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
        d = Path(tmp)
        d.chmod(0o700)
        ep, peer, api = [port() for _ in range(3)]

        def sslcmd(*args):
            sp.run(
                ["openssl", *args],
                cwd=d,
                stdout=sp.DEVNULL,
                stderr=sp.DEVNULL,
                check=True,
            )

        sslcmd(
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost,IP:127.0.0.1",
            "-keyout",
            "key",
            "-out",
            "cert",
        )
        token = secrets.token_urlsafe(32)
        (d / "tokens").write_text(token + ",fixture,fixture,system:masters\n")
        env = {
            "PATH": str(bins)
            + ":"
            + str(Path(sys.executable).parent)
            + ":"
            + os.defpath,
            "HOME": str(d),
            "KUBECONFIG": str(d / "kube.json"),
            "SSL_CERT_FILE": str(d / "cert"),
            "TMPDIR": str(d),
        }
        k = {
            "apiVersion": "v1",
            "kind": "Config",
            "clusters": [
                {
                    "name": "fixture",
                    "cluster": {
                        "server": f"https://127.0.0.1:{api}",
                        "certificate-authority": str(d / "cert"),
                    },
                }
            ],
            "contexts": [
                {"name": "lab", "context": {"cluster": "fixture", "user": "fixture"}}
            ],
            "current-context": "lab",
            "users": [{"name": "fixture", "user": {"token": token}}],
        }
        (d / "kube.json").write_text(json.dumps(k))

        def start(cmd):
            proc = sp.Popen(cmd, cwd=d, env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL)

            def stop():
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()

            stack.callback(stop)
            return proc

        start(
            [
                bins / "etcd",
                "--data-dir=etcd",
                "--listen-client-urls",
                f"http://127.0.0.1:{ep}",
                "--advertise-client-urls",
                f"http://127.0.0.1:{ep}",
                "--listen-peer-urls",
                f"http://127.0.0.1:{peer}",
                "--initial-advertise-peer-urls",
                f"http://127.0.0.1:{peer}",
                "--initial-cluster",
                f"default=http://127.0.0.1:{peer}",
            ]
        )
        proc = start(
            [
                bins / "kube-apiserver",
                f"--etcd-servers=http://127.0.0.1:{ep}",
                "--bind-address=127.0.0.1",
                "--advertise-address=127.0.0.1",
                f"--secure-port={api}",
                "--cert-dir=certs",
                "--tls-cert-file=cert",
                "--tls-private-key-file=key",
                "--service-account-issuer=https://fixture.example.test",
                "--service-account-key-file=key",
                "--service-account-signing-key-file=key",
                "--token-auth-file=tokens",
                "--authentication-token-webhook-cache-ttl=0s",
                "--anonymous-auth=false",
                "--authorization-mode=RBAC",
                "--disable-admission-plugins=ServiceAccount",
                "--service-cluster-ip-range=10.100.0.0/24",
            ]
        )

        def cli(*args, data=None, ok=True):
            p = sp.run(
                args,
                check=False,
                input=data,
                env=env,
                cwd=d,
                text=True,
                capture_output=True,
                timeout=35,
            )
            if ok:
                assert p.returncode == 0, (Path(args[0]).name, p.stderr[:500])
            return p

        for _ in range(60):
            if cli("kubectl", "get", "--raw=/readyz", ok=False).returncode == 0:
                break
            assert proc.poll() is None, "local kube-apiserver failed to start"
            time.sleep(0.5)
        else:
            raise RuntimeError("local API not ready")
        cli(
            "kubectl",
            "create",
            "-f",
            "-",
            data=json.dumps(
                {
                    "apiVersion": "storage.k8s.io/v1",
                    "kind": "StorageClass",
                    "metadata": {"name": "local-path"},
                    "provisioner": "kubernetes.io/no-provisioner",
                }
            ),
        )
        cli(
            "kubectl",
            "create",
            "-f",
            "-",
            data=json.dumps(
                {
                    "apiVersion": "networking.k8s.io/v1",
                    "kind": "IngressClass",
                    "metadata": {"name": "traefik"},
                    "spec": {"controller": "traefik.io/ingress-controller"},
                }
            ),
        )
        http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(d / "cert", d / "key")
        http.socket = tls.wrap_socket(http.socket, server_side=True)
        http.origin = 'https://localhost:' + str(http.server_port)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        stack.callback(http.server_close)
        stack.callback(http.shutdown)
        for mode in (modes or ("username-password", "oidc")):
            ns = "hermes-" + mode
            cfg = d / (mode + ".json")
            src = d / "answers.json"
            c = dict(
                BASE,
                namespace=ns,
                public_url="https://localhost:" + str(http.server_port),
                mode=mode,
            )
            if mode == "oidc":
                del c["username"]
                c.update(
                    issuer=c["public_url"],
                    client_id="hermes",
                    oidc_registration=c["public_url"] + "|hermes|" + c["public_url"] + "/auth/callback",
                )
            src.write_text(json.dumps(c))
            cli(ROOT / "configure.sh", "--non-interactive", "--config", cfg, "--from", src)
            args = [ROOT / "install.sh", "--config", cfg, "--confirm", "lab/" + ns]
            password = secrets.token_urlsafe(22)
            install = sp.Popen(
                args + (["--password-stdin"] if mode == "username-password" else []),
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=sp.PIPE,
                text=True,
                cwd=d,
                env=env,
            )
            try:
                install.stdin.write(password + "\n")
                install.stdin.close()
                install.stdin = None

                def kub(*args, ns=ns, **kwargs):
                    return cli("kubectl", "-n", ns, *args, **kwargs)

                for _ in range(80):
                    if (
                        kub(
                            "get", "service", "gateway", "-o", "name", ok=False
                        ).returncode
                        == 0
                    ):
                        break
                    if install.poll() is not None:
                        raise RuntimeError(install.stderr.read())
                    time.sleep(0.15)
                else:
                    raise RuntimeError("Install did not create Service")
                # Explicit fixture statuses only: no scheduler, storage or real Pod is involved.
                for n in ["home", "workspace"]:
                    kub(
                        "patch",
                        "pvc",
                        n,
                        "--subresource=status",
                        "--type=merge",
                        "-p",
                        json.dumps({"status": {"phase": "Bound"}}),
                    )
                kub(
                    "patch",
                    "deployment",
                    "gateway",
                    "--subresource=status",
                    "--type=merge",
                    "-p",
                    json.dumps(
                        {
                            "status": {
                                "replicas": 1,
                                "observedGeneration": 1,
                                "readyReplicas": 1,
                                "updatedReplicas": 1,
                                "availableReplicas": 1,
                            }
                        }
                    ),
                )
                out, err = install.communicate(timeout=25)
                assert install.returncode == 0, (out, err)
                assert password not in out + err
            finally:
                if install.poll() is None:
                    install.kill()
                    install.wait()

            saved_image = json.loads(cfg.read_text())
            assert saved_image.get('image', '').startswith('docker.io/nousresearch/hermes-agent:v1.')
            assert saved_image['image_amd64_digest'].startswith('sha256:')
            assert saved_image['image_arm64_digest'].startswith('sha256:')
            def version(kind, name):
                return kub(
                    "get", kind, name, "-o", "jsonpath={.metadata.resourceVersion}"
                ).stdout

            targets = [
                ("deployment", "gateway"),
                ("configmap", "gateway-policy"),
                ("pvc", "home"),
                ("pvc", "workspace"),
                ("service", "gateway"),
                ("ingress", "gateway"),
            ]
            if mode == "username-password":
                targets.append(("secret", "gateway-basic"))
            else:
                assert not kub(
                    "get", "secret", "gateway-basic", "--ignore-not-found", "-o", "name"
                ).stdout
            before = [version(*o) for o in targets]
            cli(*args)
            assert before == [version(*o) for o in targets]
            # Envtest has no kubelet. Only exec preflight and rollout readiness are
            # synthetic; the real install.sh performs all API reads/creates/patches.
            shim = d / 'shim'
            shim.mkdir(exist_ok=True)
            wrapper = shim / 'kubectl'
            wrapper.write_text('#!' + sys.executable + '\n' +
                'import subprocess, sys, os, json\n' +
                'args = sys.argv[1:]\n' +
                'real = ' + repr(str(bins / 'kubectl')) + '\n' +
                'if os.environ.get("FIXTURE_RACE_DEPLOYMENT") and "patch" in args and args[args.index("patch")+1:args.index("patch")+3] == ["deployment", "gateway"]:\n' +
                '    prefix = args[:args.index("patch")]\n' +
                '    subprocess.run([real, *prefix, "annotate", "deployment", "gateway", "fixture-race=preserve", "--overwrite"], check=True, stdout=subprocess.DEVNULL)\n' +
                'if "exec" in args:\n' +
                '    sys.stdin.read()\n' +
                '    print("Fixture metadata-only preflight (no kubelet)")\n' +
                '    sys.exit(0)\n' +
                'if "rollout" in args:\n' +
                '    import os\n' +
                '    if os.environ.get("FIXTURE_FAIL_ROLLOUT"): sys.exit(1)\n' +
                '    prefix = args[:args.index("rollout")]\n' +
                '    generation = subprocess.check_output([real, *prefix, "get", "deployment", "gateway", "-o", "jsonpath={.metadata.generation}"], text=True)\n' +
                '    import json\n' +
                '    subprocess.run([real, *prefix, "patch", "deployment", "gateway", "--subresource=status", "--type=merge", "-p", json.dumps({"status":{"observedGeneration":int(generation),"replicas":1,"readyReplicas":1,"updatedReplicas":1,"availableReplicas":1}})], check=True, stdout=subprocess.DEVNULL)\n' +
                'sys.exit(subprocess.run([real, *args], input=sys.stdin.read(), text=True).returncode)\n')
            wrapper.chmod(0o700)
            env['PATH'] = str(shim) + ':' + env['PATH']
            for ansible, ssh in (('enabled', 'disabled'), ('enabled', 'enabled'),
                                 ('disabled', 'enabled'), ('disabled', 'disabled')):
                src.write_text(json.dumps({'ansible_bootstrap': ansible, 'ssh_keygen': ssh}))
                cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
                protected = [version(*o) for o in targets if o[0] != 'deployment']
                result = cli(*args)
                assert 'Supported optional-feature diff' in result.stdout
                assert protected == [version(*o) for o in targets if o[0] != 'deployment']
                stable = [version(*o) for o in targets]
                cli(*args)
                assert stable == [version(*o) for o in targets]
            # Approval policy transitions use normal lifecycle; no Secret/PVC writes.
            for approval in (False, True):
                src.write_text(json.dumps({'skills_write_approval': approval}))
                cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
                protected = [version(*o) for o in targets if o[0] not in ('deployment', 'namespace')]
                cli(*args)
                assert protected == [version(*o) for o in targets if o[0] not in ('deployment', 'namespace')]
                mounted = kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.volumes[?(@.name=="policy")].configMap.name}').stdout
                data = json.loads(kub('get', 'configmap', mounted, '-o', 'jsonpath={.data}').stdout)
                assert json.loads(data['config.yaml'])['skills']['write_approval'] is approval
                stable = [version(*o) for o in targets]
                cli(*args)
                assert stable == [version(*o) for o in targets]
            print(mode + ': skills approval false/true, protected resources and no-write repeat verified', flush=True)
            # Normal configure/install must reconcile auth and exposure, preserving data identities.
            protected_targets = [('pvc', 'home'), ('pvc', 'workspace'), ('service', 'gateway')]
            protected_versions = [version(*o) for o in protected_targets]
            namespace_uid = kub('get', 'namespace', ns, '-o', 'jsonpath={.metadata.uid}').stdout
            signer_stamp = None
            previous_password_reference = None
            if mode == 'username-password':
                signer_stamp = kub('get', 'secret', 'gateway-basic', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}').stdout
            initial_url = c['public_url']
            for choice in ('oidc', 'username-password', 'oidc', 'username-password'):
                changes = {'mode': choice, 'public_url': initial_url,
                           'trusted_proxies': '192.0.2.11/32'}
                if choice == 'oidc':
                    changes.update(issuer=initial_url, client_id='hermes',
                                   oidc_registration=initial_url + '|hermes|' + initial_url + '/auth/callback')
                else:
                    changes['username'] = 'owner'
                src.write_text(json.dumps(changes))
                cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
                cancelled = cli(ROOT / 'install.sh', '--config', cfg, ok=False)
                assert cancelled.returncode, 'transition requires explicit approval'
                result = cli(*args, *(['--password-stdin'] if choice == 'username-password' else []),
                             data=secrets.token_urlsafe(24) + '\n')
                assert protected_versions == [version(*o) for o in protected_targets]
                assert namespace_uid == kub('get', 'namespace', ns, '-o', 'jsonpath={.metadata.uid}').stdout
                if choice == 'username-password':
                    current_signer = kub('get', 'secret', 'gateway-basic', '-o', 'jsonpath={.metadata.uid}|{.metadata.resourceVersion}').stdout
                    if signer_stamp:
                        assert signer_stamp == current_signer
                    signer_stamp = current_signer
                    current_password = kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.containers[0].env[?(@.name=="HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH")].valueFrom.secretKeyRef.name}').stdout
                    assert current_password and current_password != previous_password_reference
                    previous_password_reference = current_password
                else:
                    names = kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.containers[0].env[*].name}').stdout
                    assert 'BASIC_AUTH' not in names
                stable_revision = version('deployment', 'gateway')
                cli(*args)
                assert stable_revision == version('deployment', 'gateway')
                print(mode + ': auth/exposure transition -> ' + choice + '; native credential refs/signing identity, PVC/namespace identities and no-write repeat verified', flush=True)
            # Existing optional-feature lifecycle must still work after an auth revision.
            policy_before_features = kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.volumes[?(@.name=="policy")].configMap.name}').stdout
            for setting in ('enabled', 'disabled'):
                src.write_text(json.dumps({'ssh_keygen': setting}))
                cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
                cli(*args)
                assert policy_before_features == kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.volumes[?(@.name=="policy")].configMap.name}').stdout
                cli(*args)
            # URL-only changes use the same flow; old Ingress host is replaced, not aliased.
            src.write_text(json.dumps({'public_url': 'https://changed.example.test'}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            before_deploy = version('deployment', 'gateway')
            before_ns = version('namespace', ns)
            before_ingress = version('ingress', 'gateway')
            def inventory():
                return kub('get', 'configmaps,secrets', '-o', 'jsonpath={range .items[*]}{.metadata.uid}{"|"}{.metadata.resourceVersion}{";"}{end}').stdout
            before_inventory = inventory()
            assert cli(ROOT / 'install.sh', '--config', cfg, ok=False).returncode
            assert before_inventory == inventory()
            assert [before_deploy, before_ns, before_ingress] == [version('deployment', 'gateway'), version('namespace', ns), version('ingress', 'gateway')]
            # A real API resourceVersion race must reject the final patch, not overwrite the writer.
            previous_policy = kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.volumes[?(@.name=="policy")].configMap.name}').stdout
            env['FIXTURE_RACE_DEPLOYMENT'] = '1'
            raced = cli(*args, ok=False)
            del env['FIXTURE_RACE_DEPLOYMENT']
            assert raced.returncode
            assert version('namespace', ns) == before_ns
            assert previous_policy == kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.volumes[?(@.name=="policy")].configMap.name}').stdout
            assert kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.metadata.annotations.fixture-race}').stdout == 'preserve'
            # Inject a failure before rollout status; guarded rollback restores old fields.
            env['FIXTURE_FAIL_ROLLOUT'] = '1'
            failed = cli(*args, ok=False)
            del env['FIXTURE_FAIL_ROLLOUT']
            assert failed.returncode and 'rollback' in failed.stdout
            assert version('namespace', ns) == before_ns
            assert version('ingress', 'gateway') == before_ingress
            assert kub('get', 'deployment', 'gateway', '-o', 'jsonpath={.spec.template.spec.containers[0].readinessProbe.exec.command}').stdout.find('changed.example.test') < 0
            cli(*args)
            assert kub('get', 'ingress', 'gateway', '-o', 'jsonpath={.spec.rules[*].host}').stdout == 'changed.example.test'
            src.write_text(json.dumps({'public_url': initial_url}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            cli(*args)
            print(mode + ': URL host replacement, cancellation without creates, real API concurrency rejection and guarded rollout-failure rollback verified', flush=True)
            # Restore initial mode/exposure through the same normal lifecycle.
            changes = {'mode': mode, 'trusted_proxies': c['trusted_proxies']}
            if mode == 'oidc':
                changes.update(issuer=initial_url, client_id='hermes',
                               oidc_registration=initial_url + '|hermes|' + initial_url + '/auth/callback')
            else:
                changes['username'] = 'owner'
            src.write_text(json.dumps(changes))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            cli(*args)
            stable = [version(*o) for o in targets]
            # Unsupported desired-state change must not write any object.
            src.write_text(json.dumps({'storage_size': '20Gi'}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            assert cli(*args, ok=False).returncode
            assert stable == [version(*o) for o in targets]
            src.write_text(json.dumps({'storage_size': '10Gi'}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            # Unrelated Pod drift cannot be overwritten by a supported feature change.
            kub('patch', 'deployment', 'gateway', '--type=json', '-p', json.dumps([
                {'op': 'replace', 'path': '/spec/template/spec/containers/0/workingDir', 'value': '/unsafe'}]))
            drifted = [version(*o) for o in targets]
            src.write_text(json.dumps({'ssh_keygen': 'enabled'}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            assert cli(*args, ok=False).returncode
            assert drifted == [version(*o) for o in targets]
            # Restore only this fixture's deliberate drift for doctor assertions.
            kub('patch', 'deployment', 'gateway', '--type=json', '-p', json.dumps([
                {'op': 'replace', 'path': '/spec/template/spec/containers/0/workingDir', 'value': '/opt/data'}]))
            src.write_text(json.dumps({'ssh_keygen': 'disabled'}))
            cli(ROOT / 'configure.sh', '--non-interactive', '--config', cfg, '--from', src)
            http.provider = "basic" if mode == "username-password" else "self-hosted"
            http.gated = True
            http.anon = 401
            doctor = [ROOT / "doctor.sh", "--config", cfg]
            cli(*doctor)
            http.gated = False
            assert cli(*doctor, ok=False).returncode
            http.gated = True
            http.provider = "other"
            assert cli(*doctor, ok=False).returncode
            http.provider = "basic" if mode == "username-password" else "self-hosted"
            http.anon = 200
            assert cli(*doctor, ok=False).returncode
            print(
                mode
                + ": real configure/install on isolated Kubernetes API; four automatic feature transitions + no-write repeats; unsupported config/Pod drift rejected without writes; protected resource versions stable; doctor healthy + 3 auth failures (synthetic exec/readiness/TLS)"
            )
        c = dict(BASE, namespace="hermes-foreign")
        src.write_text(json.dumps(c))
        cfg = d / "foreign.json"
        cli(ROOT / "configure.sh", "--non-interactive", "--from", src, "--config", cfg)
        cli("kubectl", "create", "namespace", "hermes-foreign")
        p = cli(
            ROOT / "install.sh",
            "--config",
            cfg,
            "--confirm",
            "lab/hermes-foreign",
            ok=False,
        )
        assert p.returncode and "Refusing adoption" in p.stderr
        print("Foreign namespace rejected without adoption.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin_directory", type=Path)
    ap.add_argument("--mode", choices=("username-password", "oidc"), help="limit the disposable fixture starting mode")
    args = ap.parse_args()
    main(args.bin_directory.resolve(), [args.mode] if args.mode else None)
