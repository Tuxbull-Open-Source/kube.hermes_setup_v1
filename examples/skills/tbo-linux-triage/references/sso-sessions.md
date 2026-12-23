# SSO session lifetime and silent sign-in

1. **Identify the event before interpreting the timeout.** Distinguish an app remaining open, an immediate redirect back without a prompt, password-only reauthentication and a fresh second factor. Establish one vs multiple clients, browser profile, overnight gap and approximate UTC window. A button labelled reauthenticate does not prove that the app requested a fresh credential check.

2. **Trace the active policy and change history.** For Kubernetes, use `kubectl -n <ns> get deploy <name> -o json` and `kubectl -n <ns> get rs -o json` through an in-process filter. Select only matching owners, revision times, images, config paths, mount references and override names. Compare the pod start, ConfigMap managed-field times, approved prior configuration and change log. Verify namespace and resource name before opening historical artifacts. A rollout need not change timeouts; metadata alone is not a historical diff. For Authelia, compare global `session` settings with `cookies[]` domain overrides for `expiration`, `inactivity` and `remember_me`. Check storage type, backend refresh interval and remaining config layers; report unverified overrides rather than reading Secrets.

3. **Build two UTC timelines.** Prefer existing audit telemetry. If an authorized Authelia SQLite store is needed, resolve the configured storage path through the mount, PVC and PV claimRef. Use a short read-only connection (`sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=0.25)` for an absolute Path; `PRAGMA query_only=ON`). Stop if recovery or sidecar creation is required; do not use immutable mode on a live database. Verify schema with `PRAGMA table_info` and timestamp representation before running bounded queries. For UTC text timestamps bind matching lower and exclusive upper bounds:

```sql
SELECT auth_type, count(*), max(datetime(time))
FROM authentication_logs WHERE successful=1 AND time>=? AND time<? GROUP BY auth_type;
SELECT datetime(responded_at), client_id FROM oauth2_consent_session
WHERE granted=1 AND responded_at>=? AND responded_at<? ORDER BY responded_at DESC LIMIT 50;
```

Check retention, query limits and missing timestamps. Use elapsed epoch seconds, not time-of-day formatting which wraps after 24 hours. Keep identities, IPs, cookies, tokens and request bodies out of output. A grant is not a token refresh or evidence of application access. A gap between grants is not inactivity. Instance-wide records do not establish continuous use by one person or browser; require existing privacy-safe correlation before attributing events.

4. **Test the mechanism against the deployed version.** Trace OIDC authorization and consent separately from proxy authorization and password reauthentication. In the matching Authelia tag search `internal/handlers` for `handleAuthnCookieValidateInactivity`, `handleOAuth2AuthorizationConsentSessionUpdates`, `handleSessionValidateRefresh` and `SaveSession`. Follow the configured provider and pinned session library in `go.mod` through cookie expiry and server-side TTL. Check whether a profile refresh saves even unchanged details, whether expiry is recomputed from now, and whether a separate absolute age check exists. Do not equate an LDAP profile check with fresh authentication or assume every request extends expiry.

5. **Choose the next distinguishing check.** For silent OIDC redirects compare existing sanitized evidence of `prompt`, `max_age`, `auth_time` and cookie expiry before/after, never raw URLs, headers or tokens. If no IdP redirect occurred, investigate the relying party's own session and refresh policy within scope. Report observed grants, plausible renewal mechanisms and unproven browser continuity separately. Do not promise that shortening a rolling timeout enforces an absolute lifetime.
