# Feishu API Workflow

> This workflow is now maintained in the unified private repository
> `lizhenda1024/agent-workflows`. This standalone repository remains available
> for compatibility with existing installations.

A Codex skill for creating, reading, appending to, and replacing Feishu documents through the official API, and for sending and verifying Feishu bot messages.

## Install

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/lizhenda1024/feishu-api-workflow.git \
  ~/.codex/skills/feishu-api-workflow
```

Restart Codex or open a new task after installation. Invoke it explicitly with:

```text
Use $feishu-api-workflow to create a Feishu document.
```

## Credentials

Credentials are not included in this repository. The current helper reads them from macOS Keychain:

- App secret: service `codex-feishu-api`
- User OAuth bundle: service `codex-feishu-user-oauth`
- Keychain account: the Feishu App ID

Example for storing the app secret locally on macOS:

```bash
security add-generic-password \
  -U \
  -s codex-feishu-api \
  -a YOUR_FEISHU_APP_ID \
  -w 'YOUR_FEISHU_APP_SECRET'
```

Never commit App Secrets, OAuth tokens, bot tokens, or exported Keychain data.

The bundled script currently requires macOS because it uses the `security` command. Linux installations need an equivalent secure credential-provider implementation before API operations can run.
