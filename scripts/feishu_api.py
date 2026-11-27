#!/usr/bin/env python3
"""Operate Feishu documents and bot messages through official APIs."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://open.feishu.cn/open-apis"
DEFAULT_APP_ID = "cli_aa7847827839dc14"
APP_SECRET_SERVICE = "codex-feishu-api"
USER_OAUTH_SERVICE = "codex-feishu-user-oauth"


class FeishuError(RuntimeError):
    pass


def keychain_value(service: str, app_id: str) -> str:
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-w", "-s", service, "-a", app_id],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise FeishuError(f"Keychain item is missing: service={service}") from exc
    return result.stdout.strip()


def request(method: str, path: str, *, token: str | None = None, body=None) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode(errors="replace"))
        except json.JSONDecodeError as decode_exc:
            raise FeishuError(f"HTTP {exc.code} from Feishu") from decode_exc
    code = payload.get("code", 0)
    if code != 0:
        msg = payload.get("msg") or payload.get("message") or "unknown error"
        if code in (230027, 230038):
            raise FeishuError(
                f"Feishu code={code}: cross-tenant/external chat delivery is forbidden ({msg})"
            )
        raise FeishuError(f"Feishu code={code}: {msg}")
    return payload


def tenant_token(app_id: str) -> str:
    secret = keychain_value(APP_SECRET_SERVICE, app_id)
    payload = request(
        "POST",
        "/auth/v3/tenant_access_token/internal",
        body={"app_id": app_id, "app_secret": secret},
    )
    return payload["tenant_access_token"]


def user_token(app_id: str) -> str:
    raw = keychain_value(USER_OAUTH_SERVICE, app_id)
    try:
        return json.loads(raw)["access_token"]
    except (json.JSONDecodeError, KeyError) as exc:
        raise FeishuError("The user OAuth Keychain bundle is invalid") from exc


def current_user_open_id(app_id: str) -> str:
    payload = request("GET", "/authen/v1/user_info", token=user_token(app_id))
    open_id = payload.get("open_id") or payload.get("data", {}).get("open_id")
    if not open_id:
        raise FeishuError("Could not resolve the current OAuth user's open_id")
    return open_id


def input_text(args, *, message: bool = False) -> str:
    value = args.message if message and getattr(args, "message", None) else args.text
    path = getattr(args, "content_file", None)
    if path:
        return Path(path).expanduser().read_text(encoding="utf-8")
    if value is not None:
        return value
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise FeishuError("Provide --text/--message, --content-file, or stdin")


def text_blocks(text: str) -> list[dict]:
    lines = text.splitlines() or [text]
    return [
        {
            "block_type": 2,
            "text": {
                "elements": [{"text_run": {"content": line or " "}}],
                "style": {},
            },
        }
        for line in lines
    ]


def append_text(token: str, document_id: str, text: str) -> None:
    blocks = text_blocks(text)
    for start in range(0, len(blocks), 50):
        request(
            "POST",
            f"/docx/v1/documents/{document_id}/blocks/{document_id}/children",
            token=token,
            body={"children": blocks[start : start + 50]},
        )


def create_document(token: str, title: str, text: str) -> tuple[str, str]:
    payload = request("POST", "/docx/v1/documents", token=token, body={"title": title})
    document_id = payload["data"]["document"]["document_id"]
    if text:
        append_text(token, document_id, text)
    return document_id, f"https://feishu.cn/docx/{document_id}"


def replace_text(token: str, document_id: str, text: str) -> None:
    payload = request(
        "GET", f"/docx/v1/documents/{document_id}/blocks?page_size=500", token=token
    )
    direct_children = [
        item
        for item in payload.get("data", {}).get("items", [])
        if item.get("parent_id") == document_id
    ]
    if direct_children:
        request(
            "DELETE",
            f"/docx/v1/documents/{document_id}/blocks/{document_id}/children/batch_delete",
            token=token,
            body={"start_index": 0, "end_index": len(direct_children)},
        )
    if text:
        append_text(token, document_id, text)


def read_document(token: str, document_id: str) -> dict:
    blocks: list[dict] = []
    page_token = None
    while True:
        query = "page_size=500"
        if page_token:
            query += "&page_token=" + urllib.parse.quote(page_token)
        payload = request(
            "GET", f"/docx/v1/documents/{document_id}/blocks?{query}", token=token
        )
        data = payload.get("data", {})
        blocks.extend(data.get("items", []))
        if not data.get("has_more"):
            break
        page_token = data.get("page_token")
    lines = []
    for block in blocks:
        for element in (block.get("text") or {}).get("elements", []):
            content = (element.get("text_run") or {}).get("content")
            if content is not None:
                lines.append(content)
    return {
        "document_id": document_id,
        "document_url": f"https://feishu.cn/docx/{document_id}",
        "block_count": len(blocks),
        "text": "\n".join(lines),
    }


def verify_document_text(expected: str, actual: str, operation: str) -> None:
    missing = [line for line in expected.splitlines() if line.strip() and line not in actual]
    if missing:
        preview = missing[0][:120]
        raise FeishuError(f"{operation} content was not found during read-back: {preview}")


def send_message(token: str, receive_id: str, receive_id_type: str, text: str) -> dict:
    payload = request(
        "POST",
        "/im/v1/messages?receive_id_type=" + urllib.parse.quote(receive_id_type),
        token=token,
        body={
            "receive_id": receive_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}, ensure_ascii=False),
        },
    )
    message_id = payload["data"]["message_id"]
    verification = request("GET", f"/im/v1/messages/{message_id}", token=token)
    items = verification.get("data", {}).get("items", [])
    if len(items) != 1 or items[0].get("message_id") != message_id:
        raise FeishuError("The sent message could not be verified by message_id")
    item = items[0]
    return {
        "message_id": message_id,
        "chat_id": item.get("chat_id"),
        "msg_type": item.get("msg_type"),
        "sender_type": (item.get("sender") or {}).get("sender_type"),
        "verified": True,
    }


def recipient(args) -> tuple[str, str]:
    if args.receive_chat_id:
        return args.receive_chat_id, "chat_id"
    if args.receive_open_id:
        return args.receive_open_id, "open_id"
    return current_user_open_id(args.app_id), "open_id"


def build_parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--app-id", default=DEFAULT_APP_ID)
    sub = result.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create")
    create.add_argument("--title", required=True)
    create.add_argument("--text")
    create.add_argument("--content-file")

    append = sub.add_parser("append")
    append.add_argument("--document-id", required=True)
    append.add_argument("--text")
    append.add_argument("--content-file")

    replace = sub.add_parser("replace")
    replace.add_argument("--document-id", required=True)
    replace.add_argument("--text")
    replace.add_argument("--content-file")

    read = sub.add_parser("read")
    read.add_argument("--document-id", required=True)

    send = sub.add_parser("send")
    send.add_argument("--text")
    send.add_argument("--content-file")
    send.add_argument("--receive-open-id")
    send.add_argument("--receive-chat-id")

    deliver = sub.add_parser("deliver")
    deliver.add_argument("--title", required=True)
    deliver.add_argument("--text")
    deliver.add_argument("--content-file")
    deliver.add_argument("--message")
    deliver.add_argument("--receive-open-id")
    deliver.add_argument("--receive-chat-id")
    return result


def main() -> int:
    args = build_parser().parse_args()
    token = tenant_token(args.app_id)

    if args.command == "read":
        output = {"status": "document_read", **read_document(token, args.document_id)}
    elif args.command == "create":
        text = input_text(args)
        document_id, url = create_document(token, args.title, text)
        verified = read_document(token, document_id)
        verify_document_text(text, verified["text"], "Created")
        output = {
            "status": "document_created_and_verified",
            "document_id": document_id,
            "document_url": url,
            "verified_text": verified["text"],
        }
    elif args.command == "append":
        text = input_text(args)
        append_text(token, args.document_id, text)
        verified = read_document(token, args.document_id)
        verify_document_text(text, verified["text"], "Appended")
        output = {"status": "document_appended_and_verified", **verified}
    elif args.command == "replace":
        text = input_text(args)
        replace_text(token, args.document_id, text)
        verified = read_document(token, args.document_id)
        verify_document_text(text, verified["text"], "Replacement")
        output = {"status": "document_replaced_and_verified", **verified}
    elif args.command == "send":
        text = input_text(args)
        receive_id, receive_id_type = recipient(args)
        output = {
            "status": "message_sent_and_verified",
            **send_message(token, receive_id, receive_id_type, text),
        }
    else:
        content = input_text(args)
        document_id, url = create_document(token, args.title, content)
        verified = read_document(token, document_id)
        verify_document_text(content, verified["text"], "Created")
        message = args.message or f"{args.title}\n{url}"
        receive_id, receive_id_type = recipient(args)
        output = {
            "status": "document_delivered_and_verified",
            "document_id": document_id,
            "document_url": url,
            "verified_text": verified["text"],
            "message": send_message(token, receive_id, receive_id_type, message),
        }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FeishuError, OSError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
