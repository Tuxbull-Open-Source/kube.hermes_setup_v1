"""Keep trusted controller programs and JSON requests out of Kubernetes exec URLs."""
import json

# One ASCII frame: eight hex digits of byte length, then a JSON envelope.
# Read exactly the frame, without relying on kubectl forwarding EOF. Preserve
# the original JSON text for gateway-specific parsers (including duplicate keys).
LIMIT = 40 * 1024 * 1024
BOOTSTRAP = f"""import io, json, sys
stream = sys.stdin.buffer
header = stream.read(8)
if len(header) != 8 or header.strip(b'0123456789abcdef'):
    sys.exit(1)
size = int(header, 16)
if not 0 < size <= {LIMIT}:
    sys.exit(1)
packet = stream.read(size)
if len(packet) != size:
    sys.exit(1)
source, args, body = json.loads(packet)
sys.argv = ['-c', *args]
sys.stdin = io.StringIO(body)
exec(compile(source, '<skill>', 'exec'))
"""


def frame(source, args, body):
    packet = json.dumps([source, args, body], ensure_ascii=True)
    if len(packet) > LIMIT:
        raise ValueError('Skill request too large.')
    return f'{len(packet):08x}' + packet


def gateway(app, config, source, *args, data='', timeout):
    return app.kube(config, 'exec', '-i', 'deployment/gateway', '-c', 'gateway', '--',
                    '/opt/hermes/.venv/bin/python', '-I', '-S', '-B', '-c', BOOTSTRAP,
                    data=frame(source, args, data), timeout=timeout)