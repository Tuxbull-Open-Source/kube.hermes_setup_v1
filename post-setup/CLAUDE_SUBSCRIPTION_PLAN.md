# Use a Claude subscription with Hermes after installation

This optional, experimental setup uses the [Nous Research DirectSDK provider](https://github.com/NousResearch/hermes-official-plugins/tree/main/claude-subscription-directsdk) and the official Claude Code CLI. Hermes still runs the tools and handles approvals. Neither `configure.sh` nor `install.sh` installs Claude or changes your model.

Use a private, single-user instance. Anyone who can run commands as the gateway user may be able to use your subscription. The home PVC and its backups can contain login data. Keep them private. Do not put credentials in Git, manifests, chat or support logs.

## Before you start

- Use your own eligible Claude account and review [Anthropic's authentication rules](https://code.claude.com/docs/en/legal-and-compliance). This is not the native Anthropic API-key provider.
- To avoid paid overages, disable **Extra usage** in your Claude account **before** testing. The plugin's `stop` setting reacts to reported overage use; it is not a spending cap. Check fallback providers separately.
- Note your current provider and model so you can switch back. Review existing Claude installations and plugin settings before replacing anything.

## 1. Install in the Webapp terminal

Open the **Hermes Webapp terminal**, not a shell on the Kubernetes node. Run the following in the same terminal. This example assumes the installer's default layout: UID `10000`, `HOME=/opt/data/home`, `HERMES_HOME=/opt/data`. Stop if these differ. A plain `kubectl exec` can run as root with a different home.

```sh
id -u
printf 'HOME=%s\nHERMES_HOME=%s\n' "$HOME" "$HERMES_HOME"
hermes --version
npm --version
```

The lab used Hermes 1.0.7, npm 12, Claude Code 2.1.353 and plugin 0.5.6. The CLI version below is pinned; the Hermes catalog selects the plugin revision. Review the catalog entry before installing. npm 12 needs permission to run the Claude package's native binary installer. Grant it only to that package for this command.

```sh
npm install -g --prefix "$HOME/.local" --allow-scripts=@anthropic-ai/claude-code @anthropic-ai/claude-code@2.1.353
export PATH="$PATH:$HOME/.local/bin"
claude --version
hermes plugins info claude-subscription-directsdk
hermes plugins install claude-subscription-directsdk --enable
```

If a new terminal reports `claude: command not found`, repeat the `export` or use `"$HOME/.local/bin/claude"` directly. The export only affects the current shell.

## 2. Point the gateway at the terminal login

The gateway may run with `HOME=/opt/data` while the Webapp terminal uses `/opt/data/home`. Without an explicit directory, the gateway can look in `/opt/data/.claude` even after a successful terminal login. Set the **plugin** directory, not the global `HOME`.

```sh
hermes config set plugins.entries.claude-subscription-directsdk-experimental.settings.claude_config_dir /opt/data/home/.claude
hermes config set plugins.entries.claude-subscription-directsdk-experimental.settings.extra_usage stop
claude auth login
```

Complete the official sign-in in your browser. Select your Claude subscription, not API billing. Check the login locally; the status output can identify your account.

```sh
claude auth status
hermes auth status claude-subscription-directsdk-experimental
```

## 3. Verify from a new chat

Run `hermes model` and choose **Claude Code (subscription)**, then a model offered to your account. Open a new Webapp chat and ask it to run `pwd` and report the result. This sends a real request and consumes quota. Check the selected provider, the tool result and Claude's usage page. A successful CLI login alone does not prove that the gateway can send a request or how it was billed.

If the chat returns **HTTP 401** while the terminal is signed in, compare `configDirectory` from `claude auth status` with the plugin directory in step 2. Correct the path before signing in again. Do not copy token files between homes.

To stop using Claude, select your previous provider and model with `hermes model` and start a new chat. Switching providers does not remove the plugin or sign you out. If you also want to end the CLI login, run `"$HOME/.local/bin/claude" auth logout` as the same user.
