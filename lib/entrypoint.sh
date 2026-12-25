# Shared user-context launcher. Python dispatch rejects unsupported deployments
# before mutations; configure checks input offline, management checks live state.
hermes_python() {
    for candidate do
        case $candidate in ''|-*) continue ;; esac
        interpreter=$(command -v "$candidate" 2>/dev/null) || continue
        [ -f "$interpreter" ] && [ -x "$interpreter" ] || continue
        probe=$("$interpreter" -I -B -c 'import sys; print(sys.version_info >= (3, 10))' 2>/dev/null) || continue
        if [ "$probe" = True ]; then
            printf '%s\n' "$interpreter"
            return 0
        fi
    done
    printf '%s\n' 'Python 3.10+ required. Set HERMES_SETUP_PYTHON to a compatible executable (e.g. /usr/bin/python3.12) or unset it for automatic selection.' >&2
    return 1
}

hermes_entrypoint() {
    if [ "${HERMES_SETUP_PYTHON+x}" = x ]; then
        python=$(hermes_python "$HERMES_SETUP_PYTHON") || exit 1
    else
        python=$(hermes_python python3 python3.14 python3.13 python3.12 python3.11 python3.10) || exit 1
    fi
    action=$1
    shift
    if [ "$action" = maintenance ]; then
        exec "$python" -I -B "$HERMES_SETUP_ROOT/lib/maintenance.py" "$@"
    fi
    exec "$python" -I -B "$HERMES_SETUP_ROOT/lib/installer.py" "$action" "$@"
}
