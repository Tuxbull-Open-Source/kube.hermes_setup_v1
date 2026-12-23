"""Local configure, guarded install/reconciliation and read-only diagnosis. Standard library."""

import argparse
import base64
import fcntl
import getpass
import hashlib
import http.client
import ipaddress
import json
import os
import re
import secrets
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

# Entry points use python -I; load only sibling installer modules explicitly.
sys.path.insert(0, str(Path(__file__).resolve().parent))

IMAGE = "docker.io/nousresearch/hermes-agent:v1.0.2@sha256:08cb9e4a747055943ab6e7d9c3940c1a622cd032e7bf2f0c63cf9afcb080158a"
OWNER = "hermes-setup-id"
DNS = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
FIELDS = [
    "context",
    "namespace",
    "public_url",
    "storage_class",
    "ingress_class",
    "storage_size",
    "mode",
]
EXTRA = {"username-password": ["username"], "oidc": ["issuer", "client_id"]}


class InputError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InputError(message)


def pairs(items):
    require(len(dict(items)) == len(items), "Duplicate JSON key.")
    return dict(items)


def load(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=pairs)


BOOLEAN_FIELDS = ('skills_write_approval', 'session_token_auth')


def validate_types(c):
    require(
        isinstance(c, dict) and all(type(v) is bool if k in BOOLEAN_FIELDS else isinstance(v, str)
                                    for k, v in c.items()),
        "Use non-secret strings except skills_write_approval and session_token_auth; each must be a JSON boolean.",
    )


def validate(c, *, configured=True):
    validate_types(c)
    mode = c.get("mode", "")
    require(
        mode in EXTRA,
        "Choose username-password (native Webapp form) or oidc; never HTTP Basic Auth.",
    )
    keys = set(FIELDS + EXTRA[mode])
    if 'starter_role' in c:
        from starter import ROLE_ID
        keys.add('starter_role')
        require(isinstance(c['starter_role'], str) and re.fullmatch(ROLE_ID, c['starter_role']), 'Invalid starter role ID.')
    keys.update(c.keys() & BOOLEAN_FIELDS)
    if 'oidc_registration' in c:
        keys.add('oidc_registration')
        require(mode == 'oidc' and c['oidc_registration'] ==
                c.get('issuer', '') + '|' + c.get('client_id', '') + '|' + c.get('public_url', '') + '/auth/callback',
                'OIDC registration acknowledgment must match issuer|client_id|PUBLIC_URL/auth/callback.')
    image_keys = {'image', 'image_amd64_digest', 'image_arm64_digest'}
    if image_keys.intersection(c):
        keys.update(image_keys)
        require(re.fullmatch(r'docker.io/nousresearch/hermes-agent:v1\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)@sha256:[a-f0-9]{64}', c.get('image', ''))
                and all(re.fullmatch(r'sha256:[a-f0-9]{64}', c.get(k, ''))
                        for k in ('image_amd64_digest', 'image_arm64_digest')),
                'Invalid resolved official stable 1.x image or platform digests.')
    if "ansible_bootstrap" in c:
        keys.add("ansible_bootstrap")
        require(c["ansible_bootstrap"] in ("enabled", "disabled"),
                "ansible_bootstrap must be enabled or disabled.")
    if "ssh_keygen" in c:
        keys.add("ssh_keygen")
        require(c["ssh_keygen"] in ("enabled", "disabled"),
                "ssh_keygen must be enabled or disabled.")
    if "trusted_proxies" in c:
        keys.add("trusted_proxies")
        for peer in c["trusted_proxies"].split(","):
            network = ipaddress.ip_network(peer.strip(), strict=True)
            require(
                network.prefixlen > 0
                and not network.is_multicast
                and not network.is_unspecified,
                "Use explicit trusted proxy IPs/CIDRs, never all addresses.",
            )
    if "ssh_target" in c or "ssh_identity" in c:
        keys.update(["ssh_target", "ssh_identity"])
        require(
            re.fullmatch(
                r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*",
                c.get("ssh_target", ""),
            ),
            "Invalid SSH target.",
        )
        require(
            Path(c.get("ssh_identity", "")).is_absolute(),
            "SSH identity must be an absolute path.",
        )
    if configured or "installation_id" in c:
        keys.add("installation_id")
        require(
            re.fullmatch("[a-f0-9]{32}", c.get("installation_id", "")),
            "Missing/invalid installation identity; run configure.sh.",
        )
    require(
        set(c) == keys,
        "Missing or unexpected configuration fields; never put passwords in answers.",
    )
    require(
        re.fullmatch(r"[\w][\w.:@/-]{0,240}", c["context"], re.ASCII),
        "Invalid explicit kubectl context.",
    )
    require(
        re.fullmatch(DNS, c["namespace"])
        and len(c["namespace"]) <= 63
        and c["namespace"]
        not in {
            "default",
            "kube-system",
            "kube-public",
            "kube-node-lease",
            "hermes",
            "sso",
        },
        "Use a dedicated, non-system namespace.",
    )
    require(
        re.fullmatch(DNS + r"(\." + DNS + ")*", c["storage_class"])
        and len(c["storage_class"]) <= 253,
        "Invalid StorageClass name.",
    )
    require(re.fullmatch(DNS, c["ingress_class"]), "Invalid IngressClass.")
    require(
        re.fullmatch(r"[1-9][0-9]*(?:Gi|Mi)", c["storage_size"]),
        "Use a positive storage size in Mi or Gi.",
    )
    for key in ["public_url"] + (["issuer"] if mode == "oidc" else []):
        u = urlsplit(c[key])
        host = u.hostname or ""
        pattern = r"https://" + DNS + r"(?:\." + DNS + r")+(?::[1-9][0-9]{0,4})?"
        if key == "issuer":
            pattern += r"(?:/[a-zA-Z0-9._~-]+)*/?"
        local_test = re.fullmatch(
            r"https://localhost:[1-9][0-9]{0,4}", c[key]
        )
        require(
            (local_test or re.fullmatch(pattern, c[key]))
            and (u.port is None or u.port <= 65535)
            and not host.endswith(".localhost")
            and not re.fullmatch("[0-9.]+", host),
            "Use a DNS HTTPS origin (issuer may include a path).",
        )
        if key == "issuer":
            require(
                local_test or u.port in (None, 443), "The issuer must use standard HTTPS TCP 443."
            )
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:@-]{0,127}", c[EXTRA[mode][-1]]),
        "Invalid username/client ID.",
    )
    if c.get('session_token_auth') is False:
        del c['session_token_auth']  # Preserve legacy renderer inputs when disabled.
    return c


# Only these non-secret operator fields are accepted from preseed/ENV.
OPERATOR_FIELDS = tuple(FIELDS + ["trusted_proxies",
    "ansible_bootstrap", "ssh_keygen", *BOOLEAN_FIELDS, "starter_role", "username", "issuer", "client_id", "oidc_registration", "ssh_target", "ssh_identity"])
CONFIG_ENV = {key: "HERMES_SETUP_" + key.upper() for key in OPERATOR_FIELDS}
TOKEN_WARNING = ('Session token: a single shared bearer string bypasses SSO/MFA. Use only on a trusted LAN '
                 'or behind a VPN, never on the public Internet. Enable after base install with maintenance.sh plan '
                 'and maintenance.sh upgrade. Saving settings alone does not grant or revoke access.')


def configure(a):
    import configure_guidance as guidance

    path = Path(a.config)
    require(not any(p.is_symlink() for p in (path, *path.parents)),
            "Refusing symlinked configuration path.")
    old = None
    before = None
    if path.exists():
        require(path.stat().st_mode & 0o7777 == 0o600,
                "Configuration must be mode 600.")
        require(path.parent.stat().st_mode & 0o7777 == 0o700,
                "Configuration directory must be mode 700.")
        before = path.read_bytes()
        old = validate(load(path))
    c = dict(old) if old else {"storage_size": "10Gi",
                               "ansible_bootstrap": "disabled", "ssh_keygen": "disabled"}
    explicit_tools = set()
    c.setdefault('skills_write_approval', True)
    if not old:
        c['starter_role'] = 'none'
    if a.source:
        source = load(a.source)
        validate_types(source)
        require(set(source) <= set(OPERATOR_FIELDS) | {"installation_id"},
                "Unexpected input fields; never put passwords or secrets in answers.")
        # Legacy full-config fixtures are accepted, but cannot select instance identity.
        if "installation_id" in source:
            identity = source.pop("installation_id")
            require(re.fullmatch("[a-f0-9]{32}", identity), "Invalid legacy installation identity.")
            require(not old or identity == old["installation_id"],
                    "Input cannot replace installation_id; omit it from preseed answers.")
            print("Legacy installation_id ignored as input; identity is managed internally.")
        require(all(v.strip() for v in source.values() if isinstance(v, str)),
                "Blank input values are invalid; omit fields to retain saved settings.")
        explicit_tools.update(source.keys() & {"ansible_bootstrap", "ssh_keygen"})
        c.update(source)
    # Never inspect arbitrary environment values, and never apply ENV in install/doctor.
    for key, name in CONFIG_ENV.items():
        value = os.environ.get(name, "")
        if value:
            require(value.strip() and all(ch.isprintable() for ch in value),
                    "Invalid configuration ENV value; use nonblank printable text.")
            if key in ('ansible_bootstrap', 'ssh_keygen'):
                explicit_tools.add(key)
            if key in BOOLEAN_FIELDS:
                require(value in ('true', 'false'), name + ' must be exactly true or false.')
                c[key] = value == 'true'
            else:
                c[key] = value
    require(all(all(ch.isprintable() for ch in value) for value in c.values() if isinstance(value, str)),
            "Configuration values must be printable text.")
    identity = old['installation_id'] if old else uuid.uuid4().hex

    root = Path(__file__).resolve().parents[1]
    app = sys.modules[__name__]
    original_role = (old or {}).get('starter_role', 'none')
    pending_selection = None
    prior_selection = None
    if old:
        require(c.get('starter_role', 'none') == original_role,
                'Use the interactive Starter menu for an absent namespace; align a running profile in an agent session.')

    def prepare(c):
        required = FIELDS + EXTRA.get(c.get("mode"), [])
        missing = [key for key in required if not c.get(key)]
        require(not missing, "Missing required configuration: " + ", ".join(missing) +
                ". Run configure.sh interactively or supply --from FILE / HERMES_SETUP_<FIELD>.")
        # Changing auth mode discards only inactive authentication fields, not unrelated settings.
        for key in {"username", "issuer", "client_id"} - set(EXTRA.get(c.get("mode"), [])):
            c.pop(key, None)
        if c["mode"] != "oidc":
            c.pop("oidc_registration", None)
        c["installation_id"] = identity
        validate(c)
        if old:
            require(all(c.get(key) == old.get(key) for key in
                        ("context", "namespace", "ssh_target", "ssh_identity")),
                    "Cannot change an existing instance target (context/namespace/SSH). "
                    "Use a separate --config in a private directory for a new instance and unused namespace; "
                    "this is not adoption or migration.")
            if c.get('starter_role', 'none') != original_role:
                require(target_state(c)[0] == 'Namespace absent', 'Starter locked: namespace absence not verified.')
            elif 'starter_role' not in old:
                c.pop('starter_role', None)  # Legacy absence is stock; do not rewrite it.
        if c.get('session_token_auth') and (not old or target_state(c)[0] == 'Namespace absent'):
            raise InputError('Namespace absent or new configuration: set Session token to No. '
                             'Enable it only after the base installation is healthy.')
        if not old or c.get('starter_role', 'none') != original_role:
            from starter_install import preflight
            preflight(sys.modules[__name__], c)
        return c

    def token_review(c):
        return c.get('session_token_auth') or (old and old.get('session_token_auth'))

    observations = {}

    def target_state(c):
        if a.non_interactive:
            return 'Offline', None
        key = tuple(c.get(k) for k in guidance.TARGET)
        if key not in observations:
            observations[key] = guidance.observe(sys.modules[__name__], c, old)
        return observations[key]

    def next_step(c):
        target = target_state(c)
        return '\nNext steps (' + target[0] + '):\n' + guidance.advice(c, old, target, path)

    def summary(c, title):
        print('\n' + title + '\n' + '-' * len(title))
        if token_review(c):
            print(TOKEN_WARNING)
        print('Desired configuration (non-secret operator fields):')
        print(json.dumps({key: c[key] for key in OPERATOR_FIELDS if key in c}, indent=2))

    if not a.non_interactive:
        from choice_menu import choose
        from walkthrough import CONTEXT, suggestion, transport
        menu = sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get('TERM', 'dumb') not in ('', 'dumb')
        print('Review desired settings. Enter retains the suggestion. No passwords here.')
        print('Read-only bounded discovery supplies suggestions; TLS/DNS/classes remain operator-managed.')

        class Back(Exception):
            pass

        screen = None
        from starter import catalog
        entries = catalog(root)
        labels = {k: v['label'] for k, v in entries.items()}
        if old:
            import skill_selection as selection
            prior_selection = selection.read(app, path, old)

        def starter_labels():
            role = c.get('starter_role', 'none')
            label = labels.get(role, role)
            if old and 'starter_role' not in old and role == 'none':
                label += ' (legacy)'
            record = pending_selection if role != original_role else prior_selection
            defaults = set(entries.get(role, {}).get('skills', []))
            selected = set(record['skills']) if record else defaults
            return {role: f'{label} | {len(selected)} selected (+{len(selected-defaults)}/-{len(defaults-selected)})'}

        def read_answer(label):
            return screen.input(label) if screen else input(label)

        def prompt(label):
            value = read_answer(label)
            if menu and value.strip() == ':back':
                raise Back
            return value

        def section(title):
            print('\n' + title + '\n' + '-' * len(title))

        def select_starter():
            nonlocal pending_selection
            if old and target_state(c)[0] != 'Namespace absent':
                read_answer('Starter locked. A saved profile can change only when the namespace is absent. Enter to return.')
                return
            choices = [(key, entry['alias'], entry['label']) for key, entry in entries.items()]
            section('Starter')
            pick = screen.choose if screen else choose
            role = pick('Starter choice', choices, c.get('starter_role', 'none'))
            if role is None:
                raise Back
            if old:
                if role == c.get('starter_role', 'none'):
                    return
                replacement = None
                if role != original_role and prior_selection:
                    options = [('defaults', 'defaults', 'Use new profile defaults'),
                               ('keep', 'keep', 'Keep selected skills'), ('cancel', 'cancel', 'Cancel')]
                    action = pick('Existing skill selection', options, 'cancel')
                    if action not in ('defaults', 'keep'):
                        raise Back
                    state = selection.InitialSelection(root, role)
                    if action == 'keep':
                        state.selection = set(prior_selection['skills'])
                    replacement = selection.record_for(app, root, c, state)
                pending_selection = replacement
                c['starter_role'] = role
                return
            c['starter_role'] = role
            entry = entries[c['starter_role']]
            name = entry['label']
            print('Selected starter: ' + name)
            for tool in {'ansible_bootstrap', 'ssh_keygen'} - explicit_tools:
                c[tool] = 'disabled'
            if entry['suggested_defaults']:
                hints = []
                for tool, value in entry['suggested_defaults'].items():
                    if tool not in explicit_tools:
                        c[tool] = value
                    hints.append(f'{tool}={value}')
                print(f'Suggested tools for {name}: ' + ', '.join(hints) +
                      '. Explicit settings win; Enter accepts each displayed value.')


        def ask(key, label, hint=None):
            print()
            if hint:
                print(hint)
            proposed = suggestion(c, key, legacy=bool(old))
            default = c.get(key, False if key == 'session_token_auth' else proposed)
            display = ('yes' if default else 'no') if isinstance(default, bool) else default
            if key in ("public_url", "issuer") and any(ch in default for ch in "@?#"):
                display = "<invalid URL hidden; replace with a non-secret HTTPS URL>"
            suffix = f" [{display}]" if display else ''
            if screen and key in FIELDS + EXTRA.get(c.get("mode"), []):
                label = "* " + label
            toggle = (('disabled', 'Disabled'), ('enabled', 'Enabled'))
            fixed = {'mode': (('username-password', 'Native username/password'), ('oidc', 'OpenID Connect (SSO)')),
                     'ansible_bootstrap': toggle, 'ssh_keygen': toggle,
                     **dict.fromkeys(BOOLEAN_FIELDS, (('yes', 'Yes'), ('no', 'No')))}
            if screen and key in fixed:
                options = [(v, v, title) for v, title in fixed[key]]
                current = display if display in {v for v, _, _ in options} else options[0][0]
                answer = screen.choose(label.split(':', 1)[0], options, current, hint=hint)
                if answer is None:
                    raise Back
            else:
                answer = prompt(f"{label}{suffix}: ").strip()
            if not answer and key not in c and proposed:
                answer = proposed
            if answer and key in ('ansible_bootstrap', 'ssh_keygen'):
                explicit_tools.add(key)
            if answer:
                if key in BOOLEAN_FIELDS:
                    require(answer in ('yes', 'no'), label.split(':', 1)[0] + ': answer yes or no.')
                    c[key] = answer == 'yes'
                else:
                    c[key] = answer

        fields = (
            ("context", "Kubernetes context (required)"),
            ("namespace", "Dedicated namespace (required)"),
            ("storage_class", "Storage class for persistent data"),
            ("ingress_class", "Ingress class for Webapp routing"),
            ("public_url", "Webapp URL (required, e.g. https://hermes.example.com)"),
            ("storage_size", "Persistent data capacity including workspace (Mi/Gi)"),
            ("trusted_proxies", "Trusted proxy IPs/CIDRs, comma separated (absent means loopback only)"),
            ("ansible_bootstrap", "Optional Ansible bootstrap: enabled/disabled"),
            ("ssh_keygen", "Optional SSH key generation inside Hermes Agent: enabled/disabled"),
            ("skills_write_approval", "Require approval for skill_manage writes: yes/no (default true)"),
        )
        def edit_section(title, field=None):
            section(title)
            if title == 'Starter':
                select_starter()
                return
            if title == 'Authentication / SSO':
                authentication(field)
                return
            if title == 'Context' and field in (None, 'ssh_target', 'ssh_identity'):
                transport(c, prompt)
            field_groups = {'Context': ('context',), 'Kubernetes': ('namespace', 'storage_class', 'ingress_class'),
                            'Application': ('public_url', 'storage_size', 'trusted_proxies'),
                            'Options': ('ansible_bootstrap', 'ssh_keygen', 'skills_write_approval')}
            for key, label in fields:
                if key not in field_groups[title] or field not in (None, key):
                    continue
                ask(key, label)
                if key == 'context':
                    require(re.fullmatch(CONTEXT, c.get('context', ''), re.ASCII),
                            'Invalid explicit kubectl context; no cluster discovery performed.')

        def authentication(field=None):
            def auth_field(key, label, hint=None):
                if field in (None, key):
                    ask(key, label, hint)
            auth_field("mode", "Authentication: username-password or oidc (required)")
            require(c.get("mode") in EXTRA, "Choose username-password or oidc.")
            if c['mode'] == 'oidc':
                auth_field('issuer', 'SSO provider URL (required, e.g. https://sso.example.com)',
                    "Use the identity provider's issuer URL, not the Hermes Webapp URL. Provider paths are allowed.\n"
                    "Hint: Check your provider's OpenID Connect discovery document (.well-known/openid-configuration) and use its issuer value.\n"
                    "Docs: docs/CMD_INSTALL.md#authentication-and-exposure")
                auth_field('client_id', 'SSO application ID (required, e.g. hermes-test)',
                    "Use the client ID of the Hermes application registered with the SSO provider, not a username or password.\n"
                    "Hint: Use the same client ID in your SSO provider's application registration.")
            else:
                auth_field('username', 'username (required)')
            if c["mode"] == "oidc" and field in (None, 'oidc_registration'):
                require(all(c.get(key) for key in ('issuer', 'client_id', 'public_url')),
                        'Set the issuer, client ID and Webapp URL before acknowledging registration.')
                require(all(not any(ch in c.get(key, '') for ch in '@?#') for key in ('issuer', 'public_url')),
                        'Use credential-free issuer/public URLs before acknowledging client registration.')
                registration = c.get("issuer", "") + "|" + c.get("client_id", "") + "|" + c.get("public_url", "") + "/auth/callback"
                print("\nSSO client settings:\n"
                      "  Issuer: " + c.get('issuer', '') + "\n"
                      "  Client ID: " + c.get('client_id', '') + "\n"
                      "  Redirect URI: " + c.get('public_url', '') + "/auth/callback\n"
                      "  Client type: Public (no client secret)\n"
                      "  PKCE: S256\n"
                      "This installer does not register or modify the provider's application.\n"
                      "Acknowledgment is not proof of registration or successful login.")
                if c.get("oidc_registration") != registration:
                    c.pop("oidc_registration", None)
                    confirmed = (screen.decision('Is this client registered at your SSO provider with the settings shown above?',
                                                 'Not yet — I’ll register it before installing', 'Yes — continue with SSO setup') if screen else
                                 prompt("\nType yes to acknowledge this registration (Enter defers): ").strip() == "yes")
                    if confirmed:
                        c["oidc_registration"] = registration
                else:
                    print('Matching registration acknowledgment retained.')
            if field == 'session_token_auth' and not old and not c.get('session_token_auth'):
                read_answer('Session token requires a healthy base installation. Enter to return.')
            elif old or c.get('session_token_auth'):
                auth_field('session_token_auth', 'Session token access: yes/no (default no)', TOKEN_WARNING)

        sections = ['Starter', 'Context', 'Kubernetes', 'Application', 'Options', 'Authentication / SSO']
        if menu:
            from setup_screen import overview, session
            with session() as screen:
                actions = sections + ['Review and save', 'Cancel']
                current = actions[0]
                context_reviewed = bool(old)
                while True:
                    options = [(x, x.lower(), x) for x in actions]
                    if screen:
                        screen.clear_notes()
                        screen.target_state = target_state(c)[0] if context_reviewed else 'Select target'
                        screen.saved_identity = bool(old)
                        selected = screen.choose('Setup menu', options, current, overview(c, starter_labels(), FIELDS + EXTRA.get(c.get('mode'), [])))
                        screen.section = selected[0] if isinstance(selected, tuple) else selected
                    else:
                        selected = choose('Setup menu', options, current)
                    require(selected != 'Cancel', 'Save cancelled; configuration unchanged.')
                    if selected == 'Review and save':
                        try:
                            ready = prepare(dict(c))
                        except ValueError as exc:
                            print('Cannot save:', exc)
                            read_answer('Enter to return to setup: ')
                            continue
                        summary(ready, 'Summary')
                        accepted = (screen.decision('Review configuration', 'Return to editing', 'Save configuration') if screen else
                                    read_answer('Type yes to save, or Enter to return to setup: ').strip() == 'yes')
                        if accepted:
                            c = ready
                            break
                        continue
                    snapshot, prior_tools = dict(c), set(explicit_tools)
                    print('Enter keeps the displayed value. Type :back to discard this section and return.')
                    try:
                        if isinstance(selected, tuple):
                            edit_section(*selected)
                        else:
                            edit_section(selected)
                        if selected == 'Context' or selected == ('Context', 'context'):
                            context_reviewed = True
                        # Field-level edits invalidate acknowledgment for the old registration.
                        if 'oidc_registration' in c and c['oidc_registration'] != (
                                c.get('issuer', '')+'|'+c.get('client_id', '')+'|'+c.get('public_url', '')+'/auth/callback'):
                            c.pop('oidc_registration')
                    except (Back, ValueError) as exc:
                        c.clear()
                        c.update(snapshot)
                        explicit_tools.clear()
                        explicit_tools.update(prior_tools)
                        if isinstance(exc, ValueError):
                            print('Section not applied:', exc)
                            read_answer('Enter to return to setup: ')
                        current = selected
                        continue
                    current = selected[0] if isinstance(selected, tuple) else actions[actions.index(selected) + 1]
        else:
            if old:
                print('Starter (saved):', starter_labels()[original_role])
            for title in sections[1:] if old else sections:
                edit_section(title)
            c = prepare(c)
            summary(c, 'Summary')
            print('Saving does not deploy.')
            require(input('\nSave desired configuration? Type yes: ').strip() == 'yes',
                    'Save cancelled; configuration unchanged.')
    else:
        c = prepare(c)
    if old and not a.non_interactive and c.get('session_token_auth'):
        require(guidance.observe(app, c, old)[0] != 'Namespace absent',
                'Namespace absent: set Session token to No before installing. Nothing saved.')
    require(path.read_bytes() == before if before is not None else not path.exists(),
            "Configuration changed during review; rerun configure.sh.")
    if old == c:
        summary(c, 'Saved configuration')
        print('Configuration unchanged. No cluster changes made.', next_step(c))
        return
    if not path.parent.exists():
        path.parent.mkdir(mode=0o700, parents=True)
        path.parent.chmod(0o700)  # Clear inherited setgid on this newly created directory.
    require(path.parent.stat().st_mode & 0o7777 == 0o700,
            "Configuration directory must be mode 700.")
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        try:
            os.fchmod(f.fileno(), 0o600)
            json.dump(c, f, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
            if before is None:
                os.link(f.name, path)  # Atomic no-overwrite first publication.
            elif old and c.get('starter_role', 'none') != original_role:
                fd = os.open(path.parent / 'install.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'a') as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    require(guidance.observe(app, c, old)[0] == 'Namespace absent',
                            'Starter locked: namespace absence no longer verified. Nothing saved.')
                    require(path.read_bytes() == before and selection.read(app, path, old) == prior_selection,
                            'Configuration or skill selection changed; reopen setup.')
                    if pending_selection:
                        selection.publish(selection.location(path), pending_selection)
                    try:
                        os.replace(f.name, path)
                    except OSError:
                        if pending_selection:
                            selection.publish(selection.location(path), prior_selection)
                        raise
            else:
                os.replace(f.name, path)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)
    saved = load(path)
    require(saved == c, 'Saved configuration readback mismatch.')
    summary(saved, 'Saved configuration')
    print("Configuration saved. No cluster changes made.", next_step(saved), flush=True)


def latest_stable_tag(tags):
    require(isinstance(tags, list), 'Invalid official registry tag list.')
    stable = [tag for tag in tags if isinstance(tag, str) and
              re.fullmatch(r'v1\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', tag)]
    require(stable, 'Official registry has no stable 1.x tag; no fallback selected.')
    return max(stable, key=lambda tag: tuple(map(int, tag[1:].split('.'))))


def public_get(host, path, headers=None):
    """Bounded HTTPS GET, no redirects and no local credential/config discovery."""
    require(host in ('auth.docker.io', 'registry-1.docker.io') and path.startswith('/'),
            'Unexpected registry destination.')
    conn = http.client.HTTPSConnection(host, timeout=20, context=ssl.create_default_context())
    try:
        conn.request('GET', path, headers=headers or {})
        response = conn.getresponse()
        require(response.status == 200, 'Official registry lookup failed; no fallback image selected.')
        raw = response.read(4 * 1024 * 1024 + 1)
        require(len(raw) <= 4 * 1024 * 1024, 'Official registry response exceeded safety limit.')
        return raw, {key.lower(): value for key, value in response.getheaders()}
    finally:
        conn.close()


def resolve_image():
    """Select latest numeric stable 1.x only, pin index and Linux platform manifests."""
    raw, _ = public_get('auth.docker.io',
        '/token?service=registry.docker.io&scope=repository:nousresearch/hermes-agent:pull')
    token = json.loads(raw).get('token')
    require(isinstance(token, str) and token, 'Public registry pull token unavailable.')
    headers = {'Authorization': 'Bearer ' + token,
               'Accept': 'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json'}
    path = '/v2/nousresearch/hermes-agent/tags/list?n=1000'
    tags, seen = [], set()
    while path:
        require(path not in seen and len(seen) < 100, 'Registry pagination loop/limit; selection incomplete.')
        seen.add(path)
        raw, response_headers = public_get('registry-1.docker.io', path, headers)
        page = json.loads(raw).get('tags')
        require(isinstance(page, list), 'Invalid official registry tags response.')
        tags.extend(page)
        link = response_headers.get('link')
        if link:
            match = re.fullmatch(r'<(/v2/nousresearch/hermes-agent/tags/list\?[^<>\s]+)>;\s*rel="next"', link)
            require(match is not None, 'Unexpected registry pagination destination; token not forwarded.')
            path = match.group(1)
        else:
            path = None
    tag = latest_stable_tag(tags)
    raw, response_headers = public_get('registry-1.docker.io',
        '/v2/nousresearch/hermes-agent/manifests/' + tag, headers)
    digest = 'sha256:' + hashlib.sha256(raw).hexdigest()
    require(response_headers.get('docker-content-digest') == digest,
            'Official image index digest mismatch.')
    index = json.loads(raw)
    platforms = {}
    for item in index.get('manifests', []):
        platform = item.get('platform', {})
        arch = platform.get('architecture')
        if platform.get('os') == 'linux' and arch in ('amd64', 'arm64'):
            require(arch not in platforms and re.fullmatch(r'sha256:[a-f0-9]{64}', item.get('digest', '')),
                    'Missing/ambiguous Linux image platform digest.')
            platforms[arch] = item['digest']
    require(set(platforms) == {'amd64', 'arm64'}, 'Official image lacks expected Linux amd64/arm64 platforms.')
    return {'image': 'docker.io/nousresearch/hermes-agent:' + tag + '@' + digest,
            **{'image_' + arch + '_digest': value for arch, value in platforms.items()}}


def select_install_image(c, namespace_exists):
    # Absence of saved image fields on an existing release means the legacy pin,
    # not permission to change its fingerprint or migrate application data.
    if namespace_exists or 'image' in c:
        return c
    print('Image preflight: resolving latest official stable 1.x (fresh namespace only).', flush=True)
    selected = validate(dict(c, **resolve_image()))
    print('Selected image: ' + selected['image'], flush=True)
    return selected


def save_image_selection(path, previous, selected):
    """Persist reviewed immutable selection before creating any cluster objects."""
    path = Path(path)
    require(not any(p.is_symlink() for p in (path, *path.parents))
            and path.stat().st_mode & 0o7777 == 0o600
            and path.parent.stat().st_mode & 0o7777 == 0o700,
            'Image selection requires the protected configuration path.')
    require(validate(load(path)) == previous, 'Configuration changed during install; rerun before writing.')
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as f:
        try:
            os.fchmod(f.fileno(), 0o600)
            json.dump(validate(selected), f, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
            require(validate(load(path)) == previous, 'Configuration changed during install; rerun before writing.')
            os.replace(f.name, path)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)


def provider(c):
    return "basic" if c["mode"] == "username-password" else "self-hosted"


def providers_match(c, actual):
    expected = [provider(c)] + (['session-token'] if c.get('session_token_auth') else [])
    return (isinstance(actual, list) and all(isinstance(p, str) for p in actual)
            and sorted(actual) == sorted(expected))


def token_reference(objects):
    pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    return next((v['secret']['secretName'] for v in pod['volumes'] if v['name'] == 'session-token'), None)


def resource(c, kind, name, *, api="v1", **body):
    meta = {"name": name, "labels": {OWNER: c["installation_id"]}}
    if kind != "Namespace":
        meta["namespace"] = c["namespace"]
    return dict(apiVersion=api, kind=kind, metadata=meta, **body)


PROBE = """import http.client, json, sys
conn = http.client.HTTPConnection('127.0.0.1', 9120, timeout=2)
headers = {'Host': sys.argv[2], 'Accept': 'application/json'}
conn.request('GET', '/api/status', headers=headers)
r = conn.getresponse()
if r.status != 200: sys.exit('Webapp status HTTP %d' % r.status)
d = json.loads(r.read(65537)); conn.close()
if d.get('auth_required') is not True or d.get('auth_providers') != [sys.argv[1]]: sys.exit(1)
conn.request('GET', '/api/auth/me', headers=headers)
sys.exit(0 if conn.getresponse().status == 401 else 1)
"""


def render(c, *, legacy_skills_policy=False):
    if c.get('session_token_auth') is False:
        c = {k: v for k, v in c.items() if k != 'session_token_auth'}
    label = {OWNER: c["installation_id"], "app.kubernetes.io/name": "hermes-gateway"}
    sel = {"matchLabels": label}
    settings = {
        "webapp": {
            "enabled": True,
            "host": "0.0.0.0",
            "port": 9120,
            "public_url": c["public_url"],
        },
        "dashboard": {
            "trusted_proxies": [
                p.strip() for p in c.get("trusted_proxies", "127.0.0.1/32").split(",")
            ],
            "session_token_auth": {"enabled": False},
        },
        "terminal": {"cwd": "/opt/data/workspace"},
    }
    if not legacy_skills_policy:
        settings['skills'] = {'write_approval': c.get('skills_write_approval', True)}
    env = {
        "HERMES_HOME": "/opt/data",
        "TERMINAL_CWD": "/opt/data/workspace",
        "HERMES_MANAGED_DIR": "/opt/webapp-policy",
    }
    if c["mode"] == "oidc":
        settings["dashboard"]["oauth"] = {
            "provider": "self-hosted",
            "self_hosted": {"issuer": c["issuer"], "client_id": c["client_id"]},
        }
    else:
        env["HERMES_DASHBOARD_BASIC_AUTH_USERNAME"] = c["username"]
    env = [{"name": k, "value": v} for k, v in env.items()]
    if c["mode"] == "username-password":
        for key in ["PASSWORD_HASH", "SECRET"]:
            env.append(
                {
                    "name": "HERMES_DASHBOARD_BASIC_AUTH_" + key,
                    "valueFrom": {
                        "secretKeyRef": {"name": "gateway-basic", "key": key}
                    },
                }
            )
    config = resource(
        c,
        "ConfigMap",
        "gateway-policy",
        immutable=True,
        data={
            "config.yaml": json.dumps(settings, indent=2),
            "volumes.py": Path(__file__).with_name("volumes.py").read_text(),
        },
    )
    home = resource(
        c,
        "PersistentVolumeClaim",
        "home",
        spec={
            "accessModes": ["ReadWriteOnce"],
            "storageClassName": c["storage_class"],
            "resources": {"requests": {"storage": c["storage_size"]}},
        },
    )
    container = {
        "name": "gateway",
        "image": c.get('image', IMAGE),
        "args": ["gateway", "run", "--no-supervise"],
        "workingDir": "/opt/data",
        "env": env,
        "ports": [{"name": "webapp", "containerPort": 9120}],
        "volumeMounts": [
            {"name": "home", "mountPath": "/opt/data"},
            {"name": "policy", "mountPath": "/opt/webapp-policy", "readOnly": True},
        ],
        "readinessProbe": {
            "exec": {
                "command": [
                    "/opt/hermes/.venv/bin/python",
                    "-I",
                    "-c",
                    PROBE,
                    provider(c),
                    urlsplit(c["public_url"]).netloc,
                ]
            },
            "periodSeconds": 10,
            "timeoutSeconds": 5,
            "failureThreshold": 1,
        },
    }
    pod = {
        "automountServiceAccountToken": False,
        "enableServiceLinks": False,
        "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
        "containers": [container],
        "volumes": [
            {"name": n, "persistentVolumeClaim": {"claimName": n}}
            for n in ("home",)
        ]
        + [{"name": "policy", "configMap": {"name": "gateway-policy"}}],
    }
    pod["initContainers"] = [
        {
            "name": "prepare-volumes",
            "image": c.get('image', IMAGE),
            "command": [
                "/opt/hermes/.venv/bin/python",
                "-I",
                "-B",
                "/opt/webapp-policy/volumes.py",
                c["installation_id"],
            ],
            "securityContext": {
                "runAsUser": 0,
                "allowPrivilegeEscalation": False,
                "capabilities": {
                    "drop": ["ALL"],
                    "add": ["CHOWN", "FOWNER", "DAC_OVERRIDE"],
                },
            },
            "volumeMounts": container["volumeMounts"],
        }
    ]
    addon = []
    if c.get("ansible_bootstrap") == "enabled":
        root = Path(__file__).resolve().parents[1]
        seed = root / 'examples'
        templates = {str(p.relative_to(seed)): p.read_text()
                     for p in sorted((seed / 'workspace/ansible').rglob('*')) if p.is_file()}
        for relative in ('skills/tbo-ansible/SKILL.md', 'home/.profile', 'home/.bash_profile', 'home/.bashrc'):
            templates[relative] = (seed / relative).read_text()
        data = {'ansible_bootstrap.py': Path(__file__).with_name('ansible_bootstrap.py').read_text(),
                'templates.json': json.dumps(templates, sort_keys=True),
                'requirements.txt': Path(__file__).with_name('requirements.txt').read_text()}
        name = 'gateway-ansible-' + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
        addon = [resource(c, 'ConfigMap', name, immutable=True, data=data)]
        pod['volumes'].append({'name': 'ansible-bootstrap', 'configMap': {'name': name}})
        container['volumeMounts'].append({'name': 'ansible-bootstrap', 'mountPath': '/opt/ansible-bootstrap', 'readOnly': True})
        pod['initContainers'][0]['securityContext']['capabilities']['add'] += ['SETUID', 'SETGID']
        # Initialize home first, then let the addon create ordinary directories.
        prepare = pod['initContainers'][0]['command']
        addon_command = ['/opt/hermes/.venv/bin/python', '-I', '-B',
                         '/opt/ansible-bootstrap/ansible_bootstrap.py']
        pod['initContainers'][0]['command'] = [
            '/bin/sh', '-ec', shlex.join(prepare) + '; exec ' + shlex.join(addon_command)]
    # Inherit the vendor PATH unchanged; addon wrappers never expose their Python.
    # Append user bins so writable user commands do not shadow vendor/system tools.
    addon_path = '/opt/data/ansible/bin:/opt/data/uv/bin:' if c.get('ansible_bootstrap') == 'enabled' else ''
    container['command'] = ['/bin/sh', '-c',
        'export PATH="' + addon_path + '$PATH:/opt/data/home/bin:/opt/data/home/.local/bin"; '
        'exec /opt/hermes/docker/entrypoint-dispatch.sh "$@"', '--']
    if c.get("ssh_keygen") == "enabled":
        data = {"ssh_bootstrap.py": Path(__file__).with_name("ssh_bootstrap.py").read_text()}
        name = "gateway-ssh-" + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
        addon.append(resource(c, "ConfigMap", name, immutable=True, data=data))
        pod["volumes"].append({"name": "ssh-bootstrap", "configMap": {"name": name}})
        container["volumeMounts"].append({"name": "ssh-bootstrap", "mountPath": "/opt/ssh-bootstrap", "readOnly": True})
        init = pod["initContainers"][0]
        for capability in ("SETUID", "SETGID"):
            if capability not in init["securityContext"]["capabilities"]["add"]:
                init["securityContext"]["capabilities"]["add"].append(capability)
        init["command"] = ["/bin/sh", "-ec", shlex.join(init["command"]) +
            "; exec " + shlex.join(["/opt/hermes/.venv/bin/python", "-I", "-B",
                                   "/opt/ssh-bootstrap/ssh_bootstrap.py", "--namespace", c["namespace"]])]
    deploy = resource(
        c,
        "Deployment",
        "gateway",
        api="apps/v1",
        spec={
            "replicas": 1,
            "strategy": {"type": "Recreate"},
            "selector": sel,
            "template": {"metadata": {"labels": label}, "spec": pod},
        },
    )
    service = resource(
        c,
        "Service",
        "gateway",
        spec={
            "type": "ClusterIP",
            "selector": label,
            "ports": [{"name": "webapp", "port": 9120, "targetPort": "webapp"}],
        },
    )
    namespace = resource(c, "Namespace", c["namespace"])
    fingerprint_config = {k: v for k, v in c.items() if k != 'starter_role'}
    if not legacy_skills_policy:
        fingerprint_config.setdefault('skills_write_approval', True)
    namespace["metadata"]["annotations"] = {
        "hermes-setup-config": hashlib.sha256(
            json.dumps({k: v for k, v in fingerprint_config.items() if k not in ('ansible_bootstrap', 'ssh_keygen', 'oidc_registration')}, sort_keys=True).encode()
        ).hexdigest()
    }
    ingress = resource(
        c,
        "Ingress",
        "gateway",
        api="networking.k8s.io/v1",
        spec={
            "ingressClassName": c["ingress_class"],
            "rules": [
                {
                    "host": urlsplit(c["public_url"]).hostname,
                    "http": {
                        "paths": [
                            {
                                "path": "/",
                                "pathType": "Prefix",
                                "backend": {
                                    "service": {
                                        "name": "gateway",
                                        "port": {"number": 9120},
                                    }
                                },
                            }
                        ]
                    },
                }
            ],
        },
    )
    return [namespace, config, home, deploy, service, ingress, *addon]


def revision_objects(c, password_secret='gateway-basic', *, legacy_skills_policy=False, session_token_secret=None):
    """Immutable auth revision; records only validated, non-secret desired state."""
    c = {k: v for k, v in c.items() if k != 'starter_role' and not (k == 'session_token_auth' and v is False)}
    enabled = c.get('session_token_auth', False)
    if enabled is True:
        require(isinstance(session_token_secret, str) and re.fullmatch('gateway-session-token-[a-f0-9]{24}', session_token_secret),
                'Invalid session token Secret selection.')
    else:
        require(enabled is False and session_token_secret is None, 'Unexpected session token Secret selection.')
    objects = render(c, legacy_skills_policy=legacy_skills_policy)
    policy = next(o for o in objects if o['kind'] == 'ConfigMap')
    settings = json.loads(policy['data']['config.yaml'])
    active = 'basic' if c['mode'] == 'username-password' else 'self_hosted'
    # The upstream providers register independently, not by oauth.provider.
    # A deny-list prevents stale user config/.env from enabling the other login.
    settings['plugins'] = {'disabled': ['dashboard_auth/' + name for name in
        ('basic', 'self_hosted', 'nous', 'session_token', 'drain') if name != active]}
    if enabled:
        settings['dashboard']['session_token_auth']['enabled'] = True
        settings['plugins']['disabled'].remove('dashboard_auth/session_token')
    if c['mode'] == 'username-password':
        settings['dashboard']['basic_auth'] = {'password': ''}
    else:
        settings['dashboard']['oauth']['self_hosted']['client_secret'] = ''
    policy['data']['config.yaml'] = json.dumps(settings, indent=2)
    if c['mode'] == 'username-password':
        policy['data']['.env'] = (
            'HERMES_DASHBOARD_BASIC_AUTH_USERNAME=' + c['username'] + '\n'
            'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD=\n'
            'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH=${HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH_2}\n'
            'HERMES_DASHBOARD_BASIC_AUTH_SECRET=${HERMES_DASHBOARD_BASIC_AUTH_SECRET_2}\n')
    else:
        policy['data']['.env'] = (
            'HERMES_DASHBOARD_OIDC_ISSUER=' + c['issuer'] + '\n'
            'HERMES_DASHBOARD_OIDC_CLIENT_ID=' + c['client_id'] + '\n'
            'HERMES_DASHBOARD_OIDC_CLIENT_SECRET=\n'
            'HERMES_DASHBOARD_OIDC_SCOPES="openid profile email"\n')
    release = {'config': c, 'password_secret': password_secret}
    if enabled:
        release['session_token_secret'] = session_token_secret
    policy['data']['release.json'] = json.dumps(release, sort_keys=True)
    name = 'gateway-policy-' + hashlib.sha256(json.dumps(policy['data'], sort_keys=True).encode()).hexdigest()[:16]
    policy['metadata']['name'] = name
    pod = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    if c['mode'] == 'username-password':
        pod['containers'][0]['env'].append({'name': 'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD', 'value': ''})
    else:
        pod['containers'][0]['env'] += [
            {'name': 'HERMES_DASHBOARD_OIDC_ISSUER', 'value': c['issuer']},
            {'name': 'HERMES_DASHBOARD_OIDC_CLIENT_ID', 'value': c['client_id']},
            {'name': 'HERMES_DASHBOARD_OIDC_CLIENT_SECRET', 'value': ''},
            {'name': 'HERMES_DASHBOARD_OIDC_SCOPES', 'value': 'openid profile email'},
        ]
    next(v for v in pod['volumes'] if v['name'] == 'policy')['configMap']['name'] = name
    for e in pod['containers'][0]['env']:
        if e['name'] == 'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH':
            e['valueFrom']['secretKeyRef']['name'] = password_secret
    if c['mode'] == 'username-password':
        pod['containers'][0]['env'] += [
            {'name': 'HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH_2', 'valueFrom': {'secretKeyRef': {'name': password_secret, 'key': 'PASSWORD_HASH'}}},
            {'name': 'HERMES_DASHBOARD_BASIC_AUTH_SECRET_2', 'valueFrom': {'secretKeyRef': {'name': 'gateway-basic', 'key': 'SECRET'}}},
        ]
    if enabled:
        gateway = pod['containers'][0]
        # The base renderer shares the mounts list with prepare-volumes. Do not expose the token there.
        gateway['volumeMounts'] = gateway['volumeMounts'] + [
            {'name': 'session-token', 'mountPath': '/run/secrets/hermes', 'readOnly': True}]
        pod['volumes'].append({'name': 'session-token', 'secret': {
            'secretName': session_token_secret, 'defaultMode': 0o444,
            'items': [{'key': 'SESSION_TOKEN', 'path': 'session-token'}]}})
        gateway['env'].append({'name': 'HERMES_DASHBOARD_SESSION_TOKEN',
                               'value': 'file:/run/secrets/hermes/session-token'})
        # Preserve the byte-for-byte legacy probe for every installation that did not opt in.
        gateway['readinessProbe']['exec']['command'][3] = PROBE.replace(
            "d.get('auth_providers') != [sys.argv[1]]",
            "d.get('auth_providers') not in ([sys.argv[1], 'session-token'], ['session-token', sys.argv[1]])")
    return objects


def kube_command(c, args):
    timeout = "310s" if args[0] == "rollout" else "20s"
    command = [
        "kubectl",
        "--context",
        c["context"],
        "--namespace",
        c["namespace"],
        "--request-timeout=" + timeout,
        *args,
    ]
    if c.get("ssh_target"):
        require(
            re.fullmatch(
                r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*",
                c["ssh_target"],
            ),
            "Invalid SSH target.",
        )
        require(
            Path(c.get("ssh_identity", "")).is_absolute(),
            "SSH identity must be an absolute path.",
        )
        return [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ConnectTimeout=10",
            "-i",
            c["ssh_identity"],
            c["ssh_target"],
            shlex.join(command),
        ]
    return command


def prerequisites(c):
    tool = "ssh" if c.get("ssh_target") else "kubectl"
    if shutil.which(tool):
        return
    if tool == "ssh":
        hint = "Debian/Ubuntu: sudo apt-get install openssh-client; Fedora/RHEL: sudo dnf install openssh-clients"
    else:
        hint = "Install kubectl manually (Linux amd64/arm64; curl required):\n" + (
            '  arch=$(uname -m); case "$arch" in x86_64) arch=amd64;; aarch64) arch=arm64;; *) exit 1;; esac\n'
            "  version=$(curl -fsSL https://dl.k8s.io/release/stable.txt)\n"
            '  mkdir -p "$HOME/.local/bin"\n'
            '  curl -fL "https://dl.k8s.io/release/$version/bin/linux/$arch/kubectl" -o "$HOME/.local/bin/kubectl"\n'
            '  curl -fL "https://dl.k8s.io/release/$version/bin/linux/$arch/kubectl.sha256" -o "$HOME/.local/bin/kubectl.sha256"\n'
            '  (cd "$HOME/.local/bin" && printf "%s  kubectl\\n" "$(cat kubectl.sha256)" | sha256sum --check) && chmod 755 "$HOME/.local/bin/kubectl"\n'
            '  export PATH="$HOME/.local/bin:$PATH"'
        )
    raise InputError("Missing " + tool + ". " + hint + ". No packages were installed.")


def kube(c, *args, data=None, timeout=None):
    prerequisites(c)
    p = subprocess.run(
        kube_command(c, args),
        check=False,
        input=data if data is not None else "",
        text=True,
        capture_output=True,
        timeout=timeout if timeout is not None else (330 if args[0] == "rollout" else 40),
    )
    require(
        p.returncode == 0,
        f"kubectl {args[0]} failed (exit {p.returncode}); verify target, permissions and resource state. No cleanup was attempted; raw output suppressed to protect credentials.",
    )
    return p.stdout.rstrip("\r\n")


def object_exists(c, obj):
    kind, name = obj["kind"], obj["metadata"]["name"]
    state = lookup(
        c, kind, name, ["metadata.name", "metadata.labels." + OWNER], optional=True
    )
    if not state:
        return False
    require(
        state == name + "|" + c["installation_id"],
        f"{kind}/{name}: foreign ownership; refusing adoption.",
    )
    return True


def lookup(c, kind, name, fields, optional=False):
    # Only the named fields leave kubectl. Secret metadata only; never data or logs.
    expr = '{"|"}'.join("{." + f + "}" for f in fields)
    flags = ["--ignore-not-found"] if optional else []
    return kube(c, "get", kind, name, *flags, "-o", "jsonpath=" + expr)


def basic_secret(c, stdin):
    if stdin:
        require(
            not sys.stdin.isatty(), "Use a private pipe or file for --password-stdin."
        )
        raw = sys.stdin.buffer.read(1026)
        raw = raw.removesuffix(b"\n")
        password = raw.decode("utf-8")
    else:
        require(
            sys.stdin.isatty() and sys.stderr.isatty(),
            "First username/password install requires a private terminal or --password-stdin.",
        )
        password = getpass.getpass("New Webapp password: ")
        require(
            password == getpass.getpass("Repeat password: "), "Passwords did not match."
        )
    require(
        12 <= len(password.encode()) <= 1024
        and all(ch.isprintable() for ch in password),
        "Use 12–1024 bytes of printable password text, one line.",
    )
    return native_secret(c, password)


def native_secret(c, password):
    """New immutable password hash and signing key for a fresh login boundary."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    encoded = "$".join(
        [
            "scrypt",
            "16384",
            "8",
            "1",
            base64.b64encode(salt).decode(),
            base64.b64encode(dk).decode(),
        ]
    )
    return resource(
        c,
        "Secret",
        "gateway-basic",
        type="Opaque",
        immutable=True,
        stringData={"PASSWORD_HASH": encoded, "SECRET": secrets.token_urlsafe(48)},
    )


def namespace_state(c, objects):
    # Include name to distinguish NotFound from an existing, unlabelled namespace.
    fields = [
        "metadata.name",
        "metadata.labels." + OWNER,
        "metadata.annotations.hermes-setup-config",
        "status.phase",
    ]
    state = lookup(c, "namespace", c["namespace"], fields, optional=True)
    if not state:
        return False
    expected = [
        c["namespace"],
        c["installation_id"],
        objects[0]["metadata"]["annotations"]["hermes-setup-config"],
        "Active",
    ]
    require(
        state.split("|") == expected,
        "Namespace already exists with foreign identity, different configuration, or non-Active state. Refusing adoption.",
    )
    return True


def contains(actual, expected):
    """Allow API defaulted map fields, but not extra list entries (env, volumes)."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            k in actual and contains(actual[k], v) for k, v in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(contains(a, e) for a, e in zip(actual, expected))
        )
    return actual == expected


def deployment_spec(c, objects=None):
    """Project only installer-owned fields; never retrieve an environment dump."""
    fields = ['automountServiceAccountToken', 'enableServiceLinks', 'securityContext', 'volumes']
    queries = ['spec.template.spec.' + k for k in fields]
    for group in ('containers', 'initContainers'):
        queries += ['spec.template.spec.' + group + '[*].name']
        queries += ['spec.template.spec.' + group + '[0].' + k for k in
                    ('image', 'args', 'command', 'workingDir', 'volumeMounts', 'securityContext', 'ports', 'readinessProbe')]
    expected_env = next(o for o in (objects or render(c)) if o['kind'] == 'Deployment')['spec']['template']['spec']['containers'][0]['env']
    queries += ['spec.template.spec.containers[0].env[*].name']
    for item in expected_env:
        key = 'valueFrom' if 'valueFrom' in item else 'value'
        queries.append('spec.template.spec.containers[0].env[?(@.name=="' + item['name'] + '")].' + key)
    expression = '{"\\u001e"}'.join('{.' + q + '}' for q in queries)
    values = iter(kube(c, 'get', 'deployment', 'gateway', '-o', 'jsonpath=' + expression).split('\x1e'))
    result = {k: json.loads(next(values)) for k in fields}
    for group, name in (('containers', 'gateway'), ('initContainers', 'prepare-volumes')):
        require(next(values) == name, 'Unexpected container list; refusing reconciliation.')
        obj = {'name': name}
        for k in ('image', 'args', 'command', 'workingDir', 'volumeMounts', 'securityContext', 'ports', 'readinessProbe'):
            value = next(values)
            if value:
                obj[k] = value if k in ('image', 'workingDir') else json.loads(value)
        result[group] = [obj]
    require(next(values).split() == [e['name'] for e in expected_env], 'Unexpected environment names; values were not requested.')
    env = []
    for item in expected_env:
        value = next(values)
        key = 'valueFrom' if 'valueFrom' in item else 'value'
        env.append({'name': item['name'], key: json.loads(value) if key == 'valueFrom' else value})
    result['containers'][0]['env'] = env
    return result


def verify_release(c, objects):
    require(
        namespace_state(c, objects),
        "Namespace missing; review the target and run install.sh.",
    )
    for obj in objects[1:]:
        kind, name = obj["kind"], obj["metadata"]["name"]
        fields = ["metadata.labels." + OWNER]
        expected = [c["installation_id"]]
        if kind == "Deployment":
            actual = deployment_spec(c, objects)
            require(
                contains(actual, obj["spec"]["template"]["spec"])
                and actual['containers'][0].get('command') == obj['spec']['template']['spec']['containers'][0].get('command'),
                "Deployment template drift; refusing to overwrite.",
            )
            fields += [
                "spec.template.spec.containers[*].image",
                "spec.template.spec.initContainers[*].image",
                "status.readyReplicas",
                "status.updatedReplicas",
                "spec.replicas",
                "spec.template.spec.containers[0].workingDir",
                "spec.template.spec.containers[0].args[*]",
            ]
            expected += [
                c.get('image', IMAGE),
                c.get('image', IMAGE),
                "1",
                "1",
                "1",
                "/opt/data",
                "gateway run --no-supervise",
            ]
        elif kind == "Ingress":
            require(
                json.loads(lookup(c, kind, name, ["spec"])) == obj["spec"],
                "Ingress route drift.",
            )
        elif kind == "ConfigMap":
            require(
                json.loads(lookup(c, kind, name, ["data"])) == obj["data"],
                "Managed configuration drift.",
            )
        elif kind == "PersistentVolumeClaim":
            fields += ["status.phase", "spec.storageClassName", "spec.resources.requests.storage", "spec.accessModes[*]"]
            expected += ["Bound", c["storage_class"], obj['spec']['resources']['requests']['storage'], 'ReadWriteOnce']
        elif kind == "Service":
            require(
                lookup(
                    c,
                    kind,
                    name,
                    ["spec.externalIPs[*]", "spec.publishNotReadyAddresses"],
                )
                in ("|", "|false"),
                "Service exposes an unexpected external or unready route.",
            )
            fields += ["spec.type", "spec.ports[*].port", "spec.selector." + OWNER]
            expected += ["ClusterIP", "9120", c["installation_id"]]
        require(
            lookup(c, kind, name, fields).split("|") == expected,
            f"{kind}/{name}: wrong ownership, specification, or readiness. Inspect this object; do not reinstall over it.",
        )

    if c.get('session_token_auth'):
        import session_token
        session_token.verify(sys.modules[__name__], c, token_reference(objects))
    if c["mode"] == "username-password":
        require(
            lookup(
                c, "secret", "gateway-basic", ["metadata.labels." + OWNER, "immutable"]
            )
            == c["installation_id"] + "|true",
            "Authentication Secret ownership/immutability mismatch; values were not read.",
        )
        deployment = next(o for o in objects if o['kind'] == 'Deployment')
        for entry in deployment['spec']['template']['spec']['containers'][0]['env']:
            if 'valueFrom' in entry:
                secret_name = entry['valueFrom']['secretKeyRef']['name']
                require(lookup(c, 'secret', secret_name, ['metadata.labels.' + OWNER, 'immutable', 'type']) ==
                        c['installation_id'] + '|true|Opaque', 'Authentication Secret metadata mismatch; no values read.')


def reviewed_feature_baseline(c, previous, actual, *, read_policy=None):
    """Only exact reviewed predecessor policies/launcher, followed by full release verification."""
    digests = {
        # v0.6.1, v0.3.6, MS4 and d18db5b: only the option-owned Ansible skill text differs.
        'ansible-bootstrap': (
            'ab57a8f08d142d58a95c4bd4630aaa6d47d56bd209dd1c7a168ae6551b508a6a',
            'd03265fcfbfcd1ec52742139782efe5fdadd04dfb2d97288be3e6a0867786ccc',
            '912e96263d2f76b874315f9a89ec7cfa79bec0ca880d68e2d311cfbd4ae82703',
            '3da59bcd471c9fcdcd3994d9f60ef14b627e478e7e8c9a78a5e815504d13d39c',
        ),
        'ssh-bootstrap': (
            'a59c2d0b33dbf9f30b909c08adf7fe9339b393db8d689ff82243e84acbaff8f9',
            '6e46f3bdf5e83b93843f234a1bb093fe70da055f0d84b530e954dbea67f9a71c',
        ),
    }
    pod = next(o for o in previous if o['kind'] == 'Deployment')['spec']['template']['spec']
    for feature, reviewed in digests.items():
        if read_policy is not None and feature != 'ansible-bootstrap':
            continue  # Archive compatibility covers only reviewed Ansible revisions.
        prefix = 'gateway-' + feature.split('-')[0] + '-'
        mounted = [v['configMap']['name'] for v in actual['volumes']
                   if v['name'] == feature and 'configMap' in v]
        digest = next((d for d in reviewed if mounted == [prefix + d[:16]]), None)
        if digest is None:
            continue  # Full verify_release rejects any unknown policy/specification.
        data = (read_policy(mounted[0]) if read_policy is not None else
                json.loads(lookup(c, 'configmap', mounted[0], ['data'])))
        require(hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest() == digest,
                'Unrecognized previous feature policy; refusing migration.')
        if feature == 'ssh-bootstrap':
            # Both reviewed predecessors predate the explicit namespace argument.
            # Reconstruct only that exact command; never copy live init commands.
            suffix = ' ' + shlex.join(['--namespace', c['namespace']])
            command = pod['initContainers'][0]['command']
            require(command[:2] == ['/bin/sh', '-ec'] and command[2].endswith(suffix),
                    'Unexpected desired SSH bootstrap command; refusing migration.')
            command[2] = command[2][:-len(suffix)]
        for obj in previous:
            if obj['kind'] == 'ConfigMap' and obj['metadata']['name'].startswith(prefix):
                obj['metadata']['name'], obj['data'] = mounted[0], data
        for volume in pod['volumes']:
            if volume['name'] == feature:
                volume['configMap']['name'] = mounted[0]
    if read_policy is not None:
        return previous  # archives must still match today's full launch commands
    legacy_command = (['/bin/sh', '-c',
        'export PATH="/opt/data/ansible/bin:$PATH"; exec /opt/hermes/docker/entrypoint-dispatch.sh "$@"', '--']
        if c.get('ansible_bootstrap') == 'enabled' else None)
    if actual['containers'][0].get('command') == legacy_command:
        if legacy_command is None:
            pod['containers'][0].pop('command', None)
        else:
            pod['containers'][0]['command'] = legacy_command
    return previous


def feature_preflight(c):
    """Read-only runtime checks, shared by feature and managed-policy transitions."""
    if c.get('ansible_bootstrap') == 'enabled':
        print('Ansible preflight: checking existing addon as UID/GID 10000 (no repair).', flush=True)
        script = Path(__file__).with_name('ansible_bootstrap.py').read_text()
        print(kube(c, 'exec', '-i', 'deployment/gateway', '-c', 'gateway', '--',
                   '/opt/hermes/.venv/bin/python', '-I', '-B', '-', '--check',
                   '--requirements-text', Path(__file__).with_name('requirements.txt').read_text(), data=script), flush=True)
    if c.get('ssh_keygen') == 'enabled':
        script = Path(__file__).with_name('ssh_bootstrap.py').read_text()
        print(kube(c, 'exec', '-i', 'deployment/gateway', '-c', 'gateway', '--',
                   '/opt/hermes/.venv/bin/python', '-I', '-B', '-', '--check',
                   '--namespace', c['namespace'], data=script), flush=True)


def reconcile_features(c, objects, a, render_fn=render):
    """Reconcile only reviewed optional features, never general deployment drift."""
    desired = next(o for o in objects if o['kind'] == 'Deployment')['spec']['template']['spec']
    # Capture before reading/validating the template and before an interactive pause.
    stamp = lookup(c, 'deployment', 'gateway', ['metadata.uid', 'metadata.resourceVersion']).split('|')
    actual = deployment_spec(c, objects)
    if contains(actual, desired) and actual['containers'][0].get('command') == desired['containers'][0].get('command'):
        verify_release(c, objects)
        print('Existing installation verified; no writes or restart.', flush=True)
        return
    baseline = dict(c)
    for field, volume in (('ansible_bootstrap', 'ansible-bootstrap'), ('ssh_keygen', 'ssh-bootstrap')):
        baseline[field] = 'enabled' if any(v['name'] == volume for v in actual['volumes']) else 'disabled'
    previous = reviewed_feature_baseline(baseline, render_fn(baseline), actual)
    verify_release(baseline, previous)
    expected = next(o for o in previous if o['kind'] == 'Deployment')['spec']['template']['spec']
    require(actual['containers'][0].get('command') == expected['containers'][0].get('command'),
            'Unexpected gateway command; refusing feature reconciliation.')
    print("Supported optional-feature diff (non-secret):", flush=True)
    for field in ("ansible_bootstrap", "ssh_keygen"):
        print("  " + field + ": " + baseline.get(field, "disabled") + " -> " + c.get(field, "disabled"), flush=True)
    for label, spec in (("previous", actual), ("desired", desired)):
        print("  " + label + " policies: " + ", ".join(v["configMap"]["name"] for v in spec["volumes"]
              if v["name"] in ("ansible-bootstrap", "ssh-bootstrap")), flush=True)
    print("One gateway restart; home PVC, keys, provider settings and authentication preserved.", flush=True)
    approve(c, a)
    require(len(stamp) == 2 and all(stamp), 'Missing Deployment concurrency metadata.')
    feature_preflight(c)
    require(lookup(c, 'deployment', 'gateway', ['metadata.uid', 'metadata.resourceVersion']).split('|') == stamp,
            'Deployment changed during review/preflight; rerun install without overwriting it.')
    for obj in objects:
        if obj['kind'] == 'ConfigMap' and obj['metadata']['name'].startswith(('gateway-ansible-', 'gateway-ssh-')):
            if object_exists(c, obj):
                require(json.loads(lookup(c, 'configmap', obj['metadata']['name'], ['data'])) == obj['data'],
                        'Addon policy drift; refusing overwrite.')
            else:
                kube(c, 'create', '-f', '-', '-o', 'name', data=json.dumps(obj))
            require(json.loads(lookup(c, 'configmap', obj['metadata']['name'], ['data'])) == obj['data'],
                    'Addon policy creation not verified.')
    prefix = '/spec/template/spec'
    patch = [{'op': 'test', 'path': '/metadata/uid', 'value': stamp[0]},
             {'op': 'test', 'path': '/metadata/resourceVersion', 'value': stamp[1]}]
    for key in ('volumes',):
        patch.append({'op': 'replace', 'path': prefix + '/' + key, 'value': desired[key]})
    patch.append({'op': 'replace', 'path': prefix + '/initContainers/0/securityContext/capabilities/add',
                  'value': desired['initContainers'][0]['securityContext']['capabilities']['add']})
    for group in ('containers', 'initContainers'):
        patch.append({'op': 'replace', 'path': prefix + '/' + group + '/0/volumeMounts',
                      'value': desired[group][0]['volumeMounts']})
        path = prefix + '/' + group + '/0/command'
        if 'command' in desired[group][0]:
            patch.append({'op': 'add', 'path': path, 'value': desired[group][0]['command']})
        elif 'command' in actual[group][0]:
            patch.append({'op': 'remove', 'path': path})
    print('Reconcile: optional-feature-only Deployment patch; gateway will restart, home PVC and authentication remain unchanged.', flush=True)
    kube(c, 'patch', 'deployment', 'gateway', '--type=json', '-p', json.dumps(patch))
    kube(c, 'rollout', 'status', 'deployment/gateway', '--timeout=300s')
    verify_release(c, objects)
    print('Optional-feature reconciliation verified. No base policy, credential or PVC replacement.', flush=True)


def approve(c, a):
    target = c["context"] + "/" + c["namespace"]
    if not a.confirm and sys.stdin.isatty():
        a.confirm = input("\nApply displayed plan: type " + target + " to confirm: ")
    require(a.confirm == target, "No changes approved; use --confirm CONTEXT/NAMESPACE or an interactive terminal.")


def require_single_layout(c):
    """Read-only guard before management, independent of editable saved fields."""
    inventory = json.loads(kube(c, 'get', 'persistentvolumeclaims', '-n', c['namespace'], '-o', 'json'))
    require(isinstance(inventory, dict) and isinstance(inventory.get('items'), list),
            'Cannot verify namespace PVC count.')
    require(len(inventory['items']) <= 1,
            'More than one PVC in the namespace is unsupported. '
            'See archive/bevore_v0.3.0_deployment.md before proceeding.')


def install(c, a, objects):
    require_single_layout(c)
    require(not a.confirm or a.confirm == c["context"] + "/" + c["namespace"],
            "--confirm must match CONTEXT/NAMESPACE.")
    require(
        not a.password_stdin or c["mode"] == "username-password",
        "OIDC does not accept a password.",
    )
    print(
        "Preflight: checking ownership and shared prerequisites (read-only).",
        flush=True,
    )
    from reconcile import handle
    if handle(sys.modules[__name__], c, a, objects):
        return
    exists = namespace_state(c, objects)
    previous_config = c
    c = select_install_image(c, exists)
    if c is not previous_config:
        objects = render(c)
    for kind, name in [
        ("storageclass", c["storage_class"]),
        ("ingressclass", c["ingress_class"]),
    ]:
        require(
            lookup(c, kind, name, ["metadata.name"]) == name, f"{kind} unavailable."
        )
    secret_meta = resource(c, "Secret", "gateway-basic")
    candidates = ([secret_meta] if c["mode"] == "username-password" else []) + objects[
        1:
    ]
    present = (
        {
            o["kind"] + "/" + o["metadata"]["name"]: object_exists(c, o)
            for o in candidates
        }
        if exists
        else {}
    )
    missing = [
        o
        for o in candidates
        if not present.get(o["kind"] + "/" + o["metadata"]["name"])
    ]
    require(
        not present.get("Deployment/gateway")
        or present.get("PersistentVolumeClaim/home"),
        "Home claim missing for an existing Deployment; restore operator-managed backup, never initialize replacement data.",
    )
    import starter_install
    transaction = starter_install.plan(sys.modules[__name__], c, objects, exists,
                                       present.get('Deployment/gateway'), config=getattr(a, 'config', None))
    if exists and present.get('Deployment/gateway'):
        # Preserve partial route/service recovery only after verifying the complete
        # remaining release. Never combine that recovery with feature changes.
        routes = [o for o in missing if o['kind'] in ('Service', 'Ingress')]
        if routes:
            require(len(routes) == len(missing), 'Incomplete base release; operator recovery required.')
            verify_release(c, [o for o in objects if o not in routes])
        else:
            require(all(o['kind'] == 'ConfigMap' and o['metadata']['name'].startswith(
                ('gateway-ansible-', 'gateway-ssh-')) for o in missing),
                'Incomplete base release; operator recovery required.')
            reconcile_features(c, objects, a)
            return
    print("\nCreate plan:\n" + "\n".join("  " + o["kind"] + "/" + o["metadata"]["name"]
          for o in ([] if exists else objects[:1]) + missing), flush=True)
    approve(c, a)
    if c["mode"] == "oidc" and not present.get("Deployment/gateway"):
        from reconcile import discovery
        discovery(sys.modules[__name__], c)
    if secret_meta in missing:
        require(
            not present.get("Deployment/gateway"),
            "Authentication Secret missing for existing Deployment; refusing credential rotation.",
        )
        secret = basic_secret(c, a.password_stdin)
        missing[missing.index(secret_meta)] = secret
    if c is not previous_config:
        save_image_selection(a.config, previous_config, c)
    # Create-only: ownership collisions/races are never overwritten. Partial runs resume.
    print(flush=True)
    for obj in ([] if exists else objects[:1]) + missing:
        kind, name = obj["kind"], obj["metadata"]["name"]
        if transaction and kind == 'PersistentVolumeClaim' and name == 'home':
            value = transaction[0]
            uid = starter_install.namespace_uid(sys.modules[__name__], c, value)
            obj['metadata'].setdefault('annotations', {})[starter_install.ANNOTATION] = value + ':' + uid
        if transaction and kind == 'Deployment':
            starter_install.finish(sys.modules[__name__], c, transaction)
        print(f"Create: {kind}/{name}", flush=True)
        kube(c, "create", "-f", "-", "-o", "name", data=json.dumps(obj))
    print("\nReadiness: waiting up to 300 seconds for gateway.", flush=True)
    kube(c, "rollout", "status", "deployment/gateway", "--timeout=300s")
    verify_release(c, objects)
    print("\nGateway and home PVC verified. URL: " + c["public_url"], flush=True)
    print(
        "Run doctor.sh for HTTPS checks; complete browser login separately. Provider setup remains operator-owned.",
        flush=True,
    )


def check_oidc_redirect(c, status, location):
    """Check native login-start without following it or logging state/PKCE values.

    This proves discovery/start-login, NOT provider client registration or admission.
    """
    require(status == 302 and isinstance(location, str) and len(location) <= 16384,
            "OIDC login did not produce an authorization redirect; verify issuer readiness.")
    target = urlsplit(location)
    require(target.scheme == 'https' and target.hostname and not target.username
            and not target.password and not target.fragment,
            "OIDC authorization endpoint must be credential-free HTTPS.")
    params = parse_qs(target.query)
    expected = {'client_id': c['client_id'], 'redirect_uri': c['public_url'] + '/auth/callback',
                'response_type': 'code', 'code_challenge_method': 'S256'}
    require(all(params.get(key) == [value] for key, value in expected.items()),
            "OIDC login client, callback or S256 parameters do not match saved configuration.")
    require(len(params.get('scope', [])) == 1
            and set(params['scope'][0].split()) == {'openid', 'profile', 'email'}
            and len(params.get('state', [])) == 1 and bool(params['state'][0])
            and len(params.get('code_challenge', [])) == 1
            and re.fullmatch(r'[A-Za-z0-9_-]{43}', params['code_challenge'][0]),
            "OIDC login scopes, state or PKCE challenge are missing or invalid.")


def probe_https(c):
    origin = urlsplit(c["public_url"])
    paths = ["/api/status", "/api/auth/me"]
    if c['mode'] == 'oidc':
        paths.append('/auth/login?provider=self-hosted')
    for path in paths:
        conn = http.client.HTTPSConnection(
            origin.hostname,
            origin.port,
            timeout=8,
            context=ssl.create_default_context(),
        )
        try:
            conn.request("GET", path, headers={"Accept": "application/json"})
            r = conn.getresponse()
            if path == "/api/status":
                require(
                    r.status == 200,
                    "HTTPS status endpoint did not return 200; inspect TLS routing.",
                )
                status = json.loads(r.read(65537))
                require(
                    isinstance(status, dict)
                    and status.get("auth_required") is True
                    and providers_match(c, status.get("auth_providers")),
                    "HTTPS endpoint has wrong auth gate or provider; close the route and inspect configuration.",
                )
            elif path.startswith('/auth/login'):
                check_oidc_redirect(c, r.status, r.getheader('Location'))
            else:
                require(
                    r.status == 401,
                    "Anonymous identity request was not rejected with 401; inspect the route before use.",
                )
        finally:
            conn.close()


def main():
    os.umask(0o077)
    action = sys.argv[1]
    parser = argparse.ArgumentParser(
        prog={
            "configure": "configure.sh",
            "install": "install.sh",
            "doctor": "doctor.sh",
        }[action]
    )
    parser.add_argument(
        "--config",
        default=str(Path(__file__).resolve().parents[1] / ".state" / "instance.json"),
        help="local non-secret installation configuration",
    )
    if action == "configure":
        parser.epilog = ("Interactive walkthrough: bounded read-only discovery through your chosen local/SSH transport. "
                         "Confirm context, class and unique Pod-CIDR suggestions; explicit ENV/file/saved values win. "
                         "Noninteractive configuration is offline and never guesses targets or proxy networks. "
                         "Skill write approval defaults to true: interactive yes/no, JSON boolean skills_write_approval, "
                         "or HERMES_SETUP_SKILLS_WRITE_APPROVAL=true/false. See README.")
        parser.add_argument("--from", dest="source", help="partial non-secret JSON preseed (still interactive)")
        parser.add_argument("--non-interactive", action="store_true",
                            help="resolve inputs, validate and save without any prompts")
    if action == "doctor":
        parser.epilog = ("Grouped read-only diagnostics using saved settings; bounded API, HTTPS and runtime UID probes. "
                         "Mandatory failures or blocked checks return nonzero. No repairs, credential reads or paid inference. "
                         "Effective agent PATH/aliases and browser acceptance remain manual. See docs/CMD_DOCTOR.md.")
    if action == "install":
        group = parser.add_mutually_exclusive_group()
        group.add_argument(
            "--render",
            "--dry-run",
            action="store_true",
            help="offline JSON manifest; no cluster reads/writes or passwords",
        )
        group.add_argument(
            "--confirm",
            metavar="CONTEXT/NAMESPACE",
            help="approve the displayed create or supported authentication/exposure/feature plan",
        )
        parser.add_argument(
            "--password-stdin",
            action="store_true",
            help="new native login or explicit return-to-native/username change: private password input",
        )
    a = parser.parse_args(sys.argv[2:])
    if action == "configure":
        configure(a)
        return
    require(not Path(a.config).is_symlink(), "Refusing symlinked configuration.")
    require(
        Path(a.config).stat().st_mode & 0o077 == 0, "Configuration must be mode 600."
    )
    c = validate(load(a.config))
    require(action == 'doctor' or not c.get('session_token_auth'),
            'Install the base without session_token_auth first. Use maintenance.sh plan and upgrade for token-enabled deployments.')
    objects = render(c)
    if action == "doctor":
        require_single_layout(c)
        from doctor import run
        sys.exit(run(sys.modules[__name__], c))
    elif a.render:
        require(not a.password_stdin, "Offline render never needs a password.")
        if c.get('starter_role', 'none') != 'none':
            print('Steady-state manifests only. install.sh separately validates and copies the selected starter '
                  'before first gateway startup; never apply this List to initialize a starter.', file=sys.stderr)
        if 'image' not in c:
            print('Offline image is the legacy v1.0.2 reference only: a fresh install resolves latest stable 1.x; '
                  'an existing legacy deployment retains this pin.', file=sys.stderr)
        print(
            json.dumps({"apiVersion": "v1", "kind": "List", "items": objects}, indent=2)
        )
    else:
        require_single_layout(c)
        with open(Path(a.config).parent / "install.lock", "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise InputError("Another install is running for this configuration.")
            install(c, a, objects)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Existing data and resources were not removed.")
    except subprocess.TimeoutExpired:
        sys.exit(
            "Error: command timed out; inspect named resources before retrying. No cleanup attempted."
        )
    except InputError as exc:
        sys.exit("Error: " + str(exc))
    except (OSError, ValueError, EOFError, http.client.HTTPException):
        sys.exit(
            "Error: cannot read configuration, contact Kubernetes, or verify HTTPS/JSON. Check inputs, DNS, CA trust and network access."
        )
