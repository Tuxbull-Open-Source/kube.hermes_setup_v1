#!/bin/sh
set -eu
umask 077
HERMES_SETUP_ROOT=$(dirname "$0")
. "$HERMES_SETUP_ROOT/lib/entrypoint.sh"
hermes_entrypoint maintenance "$@"
