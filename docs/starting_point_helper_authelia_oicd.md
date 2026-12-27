# Group-restricted Hermes Webapp login with Authelia (OIDC)

**Goal:** only members of the directory group `lab-operators` may sign in to `https://assistant.example.org`, and they must complete MFA. Authelia checks membership **before** issuing an authorization code. Hermes does not need the user's group list. This controls admission to one shared Hermes instance; it does not give members separate workspaces or roles.

**Keep session-token access off.** A bearer token bypasses Authelia, including the group check and MFA. On an existing gateway, verify the active providers with [doctor](CMD_DOCTOR.md#what-is-checked). If tokens are enabled, complete the [maintenance procedure](CMD_MAINTENANCE.md#private-session-tokens) to disable them; saving a setting alone does not revoke access.

## 1. Prepare the directory and HTTPS endpoints

Use an existing FreeIPA or Active Directory (AD), a read-only LDAP lookup account, and a working SMTP notifier for enrollment and recovery. Provide trusted HTTPS for `https://login.example.org` (Authelia) and `https://assistant.example.org` (Hermes). Trust the directory CA and use LDAPS or StartTLS; do not disable certificate verification.

| Directory | Example lookup settings | What to verify |
|---|---|---|
| FreeIPA | `ldaps://ipa.example.org:636`, base `dc=example,dc=org`, username `uid`, group name `cn` | Start from the installer's [FreeIPA example](https://github.com/Tuxbull-Open-Source/kube.authelia_setup/blob/main/examples/config.json). Check that its user and group filters match your directory and exclude disabled users. |
| Active Directory | `ldaps://dc.example.org:636`, base `DC=example,DC=org`, implementation `activedirectory`, username `sAMAccountName` | Set AD-specific user **and** group filters; the installer's explicit FreeIPA filters do not become AD filters when you change the implementation. Follow [Authelia's LDAP reference](https://www.authelia.com/configuration/first-factor/ldap/). Test direct membership first; do not assume nested groups resolve. |

Choose one enabled member and one enabled non-member for acceptance. Confirm the lookup account can resolve both users and returns `lab-operators` for the member only. Keep bind passwords, OTPs, cookies and tokens out of Git, tickets and agent transcripts.

## 2. Register one public client and one deny-by-default policy

In the [Authelia installer](https://github.com/Tuxbull-Open-Source/kube.authelia_setup), prepare the two JSON inputs below. For an existing issuer, **add** these entries to its maintained inputs; do not replace the client list or policy map. Register a separate client ID and exact callback for each additional Hermes instance. Do not use wildcard callbacks.

**Policies JSON** (map):

```json
{
  "assistant_members": {"group": "lab-operators", "policy": "two_factor"}
}
```

**Clients JSON** (list):

```json
[
  {
    "client_id": "assistant-lab",
    "client_name": "Lab assistant",
    "redirect_uris": ["https://assistant.example.org/auth/callback"],
    "authorization_policy": "assistant_members",
    "require_pkce": true
  }
]
```

From the Authelia checkout:

```sh
./configure.sh --no-install
./install.sh --render-only
```

Supply the directory, notifier, HTTPS routing and JSON inputs when prompted. Inspect the render privately: the client must be **public, no secret**, authorization code with **PKCE S256**; its named policy must default to `deny` and match `group:lab-operators` with `two_factor`. This is an **OIDC client policy**, not a forward-auth rule. On a shared issuer, check that unrelated clients, policies and MFA settings are unchanged. Preserve an independent administrative recovery path and the issuer's keys and data before applying an approved change.

```sh
./install.sh
./doctor.sh
```

## 3. Point Hermes at the issuer

From the **Hermes installer** checkout, run `./configure.sh`, select external OIDC and enter:

| Field | Example |
|---|---|
| Issuer | `https://login.example.org` (must match discovery exactly) |
| Client ID | `assistant-lab` |
| Webapp public URL | `https://assistant.example.org` |
| Expected callback | `https://assistant.example.org/auth/callback` |

Acknowledge registration only after checking the exact callback in Authelia. Hermes does not register the client for you. The Webapp requests `openid profile email`. Even if the client permits `groups`, do not add it to Hermes for this login gate.

For a [fresh install](CMD_INSTALL.md#first-install), run `./install.sh` after approval, then `./doctor.sh`. For an existing gateway, check the [login-mode and image restrictions](CMD_INSTALL.md#safe-authentication-and-exposure-reconciliation) **before changing saved settings**. A maintenance plan cannot switch native login to OIDC.

## 4. Prove admission and MFA separately

Use a separate fresh browser session for each account, starting at the **Webapp** URL. An existing Authelia session may already satisfy MFA. Use an enrolled Authelia second factor; a successful LDAP bind (even if directory OTP is configured) is not proof of Authelia's second-factor challenge.

| Test | Pass condition |
|---|---|
| Valid non-member | Directory sign-in succeeds, then the issuer denies this client; no Hermes session opens. A bad password does not test the group rule. Denial may occur before MFA. |
| Valid member, before MFA | Stop at the second-factor challenge. The protected Webapp is not accessible in that session. |
| Same member, after MFA | Complete MFA and consent if prompted. The callback returns to the Webapp and the workspace opens. Consent need not mention groups. |

If the member is denied, check the exact client-to-policy binding and the **group name Authelia resolves** before changing any rule. If the non-member enters, stop and inspect the binding and alternate login paths. A healthy issuer or a successful redirect is not a login test; removing group membership does not revoke an already-issued Webapp session.
