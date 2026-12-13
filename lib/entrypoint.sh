# Shared user-context launcher. Python dispatch rejects unsupported deployments
# before mutations; configure checks input offline, management checks live state.
hermes_entrypoint() {
    if ! command -v python3 >/dev/null 2>&1; then
        printf '%s\n' 'Missing python3; install Python 3.10+ using your package manager.' >&2
        exit 1
    fi
    action=$1
    shift
    if [ "$action" = maintenance ]; then
        exec python3 -I -B "$HERMES_SETUP_ROOT/lib/maintenance.py" "$@"
    fi
    exec python3 -I -B "$HERMES_SETUP_ROOT/lib/installer.py" "$action" "$@"
}
