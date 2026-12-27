# Connect Hermes to Context7 after installation

Context7 lets Hermes look up library documentation and code examples through the
Model Context Protocol (MCP). For example, Hermes can check which options a
function accepts in the version your project uses instead of guessing from memory.

Context7 receives your lookup queries. Keep private code, credentials and internal
system details out of them.

## Prepare your API key

Create a key in the [Context7 dashboard](https://context7.com/dashboard). If you
already have one, reuse it. Enter it in Hermes’ masked `CONTEXT7_API_KEY` field
when prompted, or save it beforehand as `CONTEXT7_API_KEY` in the active gateway
profile’s `$HERMES_HOME/.env` (normally `/opt/data/.env` in this deployment).
Never paste the key into chat, `config.yaml` or Git.

## Copy this prompt into Hermes

```text
Set up the official Context7 MCP server in my active Hermes profile.

1. Check for an existing server named context7. Reuse a matching entry.
   If it differs, stop and ask before replacing it.
2. If absent, use Hermes’ native MCP setup to add context7 over HTTPS:
   URL: https://mcp.context7.com/mcp
   Authorization header: Bearer ${CONTEXT7_API_KEY}
   Store the variable reference literally. If the key is missing, offer
   the masked input or guide me to the active profile’s .env and wait.
   Never ask for the key in chat or display secrets. Do not restart Hermes.
3. Verify that Hermes discovers the Context7 tools. Then resolve the Python
   library Requests and query its docs for separate connect and read timeouts.
4. Report connection and lookup results separately. Show the timeout example
   with its source. If a check fails, tell me which one and what to try next.
```

A successful lookup returns a `requests.get` example with a `timeout` pair and a
link to the Requests documentation. A connected status alone is not enough.
