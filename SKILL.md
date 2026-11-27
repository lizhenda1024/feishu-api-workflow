---
name: feishu-api-workflow
description: Create, edit, append to, or read Feishu documents through the official API, and send or verify Feishu bot messages through the official API. Use whenever a task involves changing a Feishu document, creating a Feishu document, delivering a document link, or notifying the user in Feishu. Do not use Feishu UI for these business operations.
---

# Feishu API workflow

Use the bundled `scripts/feishu_api.py` for Feishu document and messaging operations. Business actions must use official APIs; browser/UI interaction is allowed only when a one-time application permission or OAuth grant must be configured.

## Operating rules

- Read the app secret from macOS Keychain service `codex-feishu-api`; read the user OAuth bundle from `codex-feishu-user-oauth`. Never print, copy into files, or commit credentials or tokens.
- Default app ID is `cli_aa7847827839dc14`.
- For an unspecified document target, create a new document. Never edit an existing document unless the user identifies it or clearly authorizes that existing document to be changed.
- After creating or editing a document, read it back and verify the expected content.
- Send notifications as the app bot with a tenant token. If no recipient is specified, resolve the current OAuth user and send directly to that user.
- After sending, read the message back and verify the returned `message_id`.
- Do not attempt bot or user-token delivery to external-tenant P2P chats. Feishu rejects these with `230027` or `230038`; explain that limitation instead of falling back to UI messaging.
- Do not create a group unless the user asks for one or direct bot delivery demonstrably fails.

## Commands

Set the script path once:

```bash
FEISHU_API="$HOME/.codex/skills/feishu-api-workflow/scripts/feishu_api.py"
```

Create and verify a new document:

```bash
python3 "$FEISHU_API" create --title "标题" --content-file /absolute/path/content.md
```

Append to an explicitly authorized document and verify it:

```bash
python3 "$FEISHU_API" append --document-id DOCUMENT_ID --text "追加内容"
```

Replace the contents of an explicitly authorized document and verify it:

```bash
python3 "$FEISHU_API" replace --document-id DOCUMENT_ID --content-file /absolute/path/content.md
```

Read a document:

```bash
python3 "$FEISHU_API" read --document-id DOCUMENT_ID
```

Send a bot message to the current user and verify it:

```bash
python3 "$FEISHU_API" send --text "任务完成，结果如下……"
```

Create a document and send its link to the current user:

```bash
python3 "$FEISHU_API" deliver --title "标题" --content-file /absolute/path/content.md --message "文档已生成"
```

Use `--receive-open-id` or `--receive-chat-id` only when the user supplied or authorized that recipient. Report the JSON result containing document IDs/URLs or message verification as evidence.
