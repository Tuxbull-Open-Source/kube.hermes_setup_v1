#!/bin/sh
# User-context Hermes Kubernetes configure; no automatic package installation.
set -eu
umask 077
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'Missing python3. Install it yourself:' '  Debian/Ubuntu: sudo apt-get install python3' '  Fedora/RHEL: sudo dnf install python3' >&2
    exit 1
fi
exec python3 -I -B "$(dirname "$0")/lib/installer.py" configure "$@"
