# Installer defaults, created only if absent. Existing custom files are preserved.
# Hermes persistent local terminals take a login snapshot, including these aliases.
# For a nonpersistent bash -c, source this file on a separate line before use.
# Persistent PATH customization: append an absolute trusted directory here with
# export PATH="$PATH:/your/absolute/bin", then start a new terminal session.
# Restore scoped defaults after /etc/profile resets a login shell's PATH.
# Keep Hermes ahead of addons; never activate addon-venv/bin. Preserve custom
# entries and add only installed directories, without duplicates on re-source.
_hermes_path_rest=${PATH-}
_hermes_path_set=
PATH=
_hermes_path_add() {
    if [ -z "$_hermes_path_set" ]; then
        PATH=$1
        _hermes_path_set=1
    else
        case ":$PATH:" in
            *":$1:"*) ;;
            *) PATH="$PATH:$1" ;;
        esac
    fi
}
for _hermes_path_dir in /opt/hermes/bin /opt/hermes/.venv/bin; do
    [ ! -d "$_hermes_path_dir" ] || _hermes_path_add "$_hermes_path_dir"
done
while :; do
    _hermes_path_add "${_hermes_path_rest%%:*}"
    case $_hermes_path_rest in
        *:*) _hermes_path_rest=${_hermes_path_rest#*:} ;;
        *) break ;;
    esac
done
for _hermes_path_dir in /opt/data/ansible/bin /opt/data/uv/bin; do
    [ ! -d "$_hermes_path_dir" ] || _hermes_path_add "$_hermes_path_dir"
done
export PATH
unset _hermes_path_rest _hermes_path_set _hermes_path_dir
unset -f _hermes_path_add
alias ll='ls -l'
alias vim=pyvim
alias cda="cd /opt/data/workspace/ansible"
if [ -n "${BASH_VERSION:-}" ]; then
    shopt -s expand_aliases
fi
