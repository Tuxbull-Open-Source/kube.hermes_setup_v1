"""Loopback-only HTTPS issuer for the image smoke test (one synthetic code, no accounts)."""

import hashlib
import json
import ssl
import subprocess
import threading
import time
from base64 import urlsafe_b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs


def b64(x):
    return urlsafe_b64encode(x).rstrip(b"=").decode()


def issuer(d):
    key, cert = d / "issuer-key", d / "tmp" / "issuer.crt"
    subprocess.run(
        [
            "openssl",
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
            key,
            "-out",
            cert,
        ],
        check=True,
        capture_output=True,
    )
    modulus = int(
        subprocess.check_output(
            ["openssl", "rsa", "-in", key, "-noout", "-modulus"]
        ).split(b"=")[1],
        16,
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            if self.path == "/.well-known/openid-configuration":
                self.reply(
                    {
                        "issuer": url,
                        "authorization_endpoint": url + "/authorize",
                        "token_endpoint": url + "/token",
                        "jwks_uri": url + "/jwks",
                    }
                )
            elif self.path == "/jwks":
                self.reply(
                    {
                        "keys": [
                            {
                                "kty": "RSA",
                                "kid": "test",
                                "alg": "RS256",
                                "use": "sig",
                                "n": b64(modulus.to_bytes(256, "big")),
                                "e": "AQAB",
                            }
                        ]
                    }
                )
            else:
                self.reply({}, 404)

        def do_POST(self):
            body = parse_qs(
                self.rfile.read(int(self.headers["Content-Length"])).decode()
            )
            verifier = body.get("code_verifier", [""])[0]
            if (
                self.path != "/token"
                or body.get("code") != ["fixture-code"]
                or body.get("client_id") != ["hermes"]
                or body.get("redirect_uri")
                != ["https://agent.example.test/auth/callback"]
                or "client_secret" in body
                or self.headers.get("Authorization")
                or b64(hashlib.sha256(verifier.encode()).digest()) != server.challenge
            ):
                self.reply({"error": "invalid_grant"}, 400)
                return
            now = int(time.time())
            payload = {
                "iss": url,
                "aud": "hermes",
                "sub": "fixture-owner",
                "iat": now,
                "exp": now + 600,
            }
            message = (
                b64(b'{"alg":"RS256","kid":"test"}')
                + "."
                + b64(json.dumps(payload).encode())
            )
            signature = subprocess.check_output(
                ["openssl", "dgst", "-sha256", "-sign", key], input=message.encode()
            )
            self.reply(
                {
                    "token_type": "Bearer",
                    "access_token": "fixture-opaque",
                    "id_token": message + "." + b64(signature),
                }
            )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = "https://127.0.0.1:" + str(server.server_port)
    server.challenge = None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, url
