# OIDC client registration preflight

A shared identity provider can interrupt sign-in for unrelated applications. Check the following before proposing a change:

- Identify the issuer, application, active configuration sources and their precedence. Compare the effective registry with the maintained source using only approved, non-sensitive fields. Do not dump client secrets, environment values, cookies, tokens or authorization URLs.
- Check for duplicate client IDs and unexpected callback reuse. Match the application's redirect URI exactly to its registration. Verify the intended grant, required scopes, access policy and default denial for unauthorized users. Do not widen redirects or permissions to make a test pass.
- Establish the current discovery result and configuration validation status. Check replica count and update strategy: replacing a single instance can interrupt every client. Identify how to restore the previous registration and regain access independently of this login path.

Validate both the baseline and proposed configuration with the matching release and the same effective inputs. Separate pre-existing warnings from regressions. A successful syntax check against an unused configuration file does not validate the live registration.

After an approved change, report the effective registration, provider discovery and application login separately. With authorized test accounts, verify a permitted user reaches the application through the callback and an excluded user is denied by policy. A password error is not proof of policy denial. If accounts are unavailable, leave those checks unverified. Stop on unintended access or disruption to other clients.

## Verify session freshness

Agree whether the boundary applies to new sign-ins, existing application access or both. Inspect effective per-domain and per-client overrides. Test idle expiry separately from absolute time since the required factor, including continuous activity, background renewal and explicit consent. Reproduce in an approved isolated fixture with synthetic identities, positive and negative controls and a check just beyond the boundary. Demonstrate which factor was actually requested; do not describe partial mitigation as enforcement.
