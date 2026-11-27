#!/usr/bin/env python3
"""将 Codex session JSONL 转为可阅读、可交给另一会话的纯文本 Markdown。

只读取 response_item：event_msg 中的完成事件会重复记录同一条消息。
跳过系统/开发者指令、环境注入、用量统计和加密的思考内容。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if isinstance(block.get("text"), str):
                    parts.append(block["text"])
                else:
                    parts.append(f"[{block.get('type', 'unknown')} 内容无法转换为纯文本]")
        return "\n\n".join(parts)
    return json.dumps(content, ensure_ascii=False, indent=2)


def _format_body(body: str, *, preformatted: bool = False) -> str:
    if preformatted:
        return "\n".join("    " + line for line in body.splitlines())

    # 正文直接保留 Markdown；把自带标题降到 H3 以下，避免占用会话的 H1/H2。
    lines = body.splitlines()
    rendered = []
    fence_char = ""
    fence_length = 0
    skip_setext = False
    for index, line in enumerate(lines):
        if skip_setext:
            skip_setext = False
            continue
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            marker, suffix = fence.groups()
            if fence_char:
                if marker[0] == fence_char and len(marker) >= fence_length and not suffix.strip():
                    fence_char = ""
            elif marker[0] != "`" or "`" not in suffix:
                closing = re.compile(rf"^ {{0,3}}{re.escape(marker[0])}{{{len(marker)},}}[ \t]*$")
                if any(closing.match(other) for other in lines[index + 1 :]):
                    fence_char, fence_length = marker[0], len(marker)
                else:
                    line = line.replace(marker, "\\" + marker, 1)
            rendered.append(line)
            continue
        if fence_char:
            rendered.append(line)
            continue
        heading = re.match(r"^( {0,3})(#{1,6})([ \t]+|$)(.*)$", line)
        if heading:
            indent, marks, space, title = heading.groups()
            rendered.append(f"{indent}{'#' * min(6, len(marks) + 2)}{space}{title}")
        elif (
            line.strip()
            and not re.match(r"^ {0,3}(?:>|[-+*] |\d+[.)] )", line)
            and index + 1 < len(lines)
            and re.fullmatch(r" {0,3}(?:=+|-+)[ \t]*", lines[index + 1])
        ):
            level = 3 if lines[index + 1].lstrip().startswith("=") else 4
            rendered.append(f"{'#' * level} {line.strip()}")
            skip_setext = True
        else:
            rendered.append(line)
    return "\n".join(rendered)


def jsonl_to_markdown(path: Path) -> str:
    sections: list[str] = []
    tool_names: dict[str, str] = {}
    user_index = sub_index = 0

    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if record.get("type") != "response_item":
                continue

            item = record["payload"]
            kind = item.get("type")
            if kind == "message":
                role = item.get("role")
                if role == "user":
                    content_kinds = item.get("internal_chat_message_metadata_passthrough", {}).get(
                        "content_item_kinds"
                    )
                    if content_kinds and not any(k.startswith("user.") for k in content_kinds):
                        continue
                    user_index += 1
                    sub_index = 0
                    sections.append(f"# {user_index}. User\n\n{_format_body(_text(item.get('content')))}")
                    continue
                if role != "assistant" or not user_index:
                    continue
                label = "模型回答" if item.get("phase") != "commentary" else "模型过程消息"
                body = _text(item.get("content"))
            elif kind == "reasoning" and user_index:
                body = _text(item.get("summary", [])) if item.get("summary") else ""
                label = "模型思考摘要"
            elif kind in ("custom_tool_call", "function_call") and user_index:
                label = f"工具调用：{item.get('name', 'unknown')}"
                body = item.get("input", item.get("arguments", ""))
                if not isinstance(body, str):
                    body = _text(body)
                if item.get("call_id"):
                    tool_names[item["call_id"]] = item.get("name", "unknown")
            elif kind in ("custom_tool_call_output", "function_call_output") and user_index:
                call_id = item.get("call_id")
                label = f"工具结果：{tool_names.get(call_id, 'unknown')}"
                body = _text(item.get("output"))
            else:
                continue

            if body.strip():
                sub_index += 1
                preformatted = kind in (
                    "custom_tool_call", "function_call", "custom_tool_call_output", "function_call_output"
                )
                sections.append(f"## {user_index}.{sub_index} {label}\n\n{_format_body(body, preformatted=preformatted)}")

    return "\n\n".join(sections) + "\n" if sections else ""


def _resolve_session(value: Path) -> Path:
    if value.is_file():
        return value
    session_id = str(value)
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", session_id):
        raise FileNotFoundError(f"找不到 Codex session 文件：{value}")

    codex_home = Path.home() / ".codex"
    matches = [
        path
        for root in (codex_home / "sessions", codex_home / "archived_sessions")
        for path in root.rglob(f"*-{session_id.lower()}.jsonl")
    ]
    if not matches:
        raise FileNotFoundError(f"找不到 Codex session ID：{session_id}")
    if len(matches) > 1:
        raise ValueError(f"session ID 匹配多个文件，请改用完整路径：{session_id}")
    return matches[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Codex session JSONL 文件路径或 session ID")
    parser.add_argument("output", nargs="?", type=Path, help="输出 Markdown 路径，默认与输入同名")
    args = parser.parse_args()
    try:
        source = _resolve_session(args.input)
    except (FileNotFoundError, ValueError) as exc:
        parser.error(str(exc))
    output = args.output or source.with_suffix(".md")
    output.write_text(jsonl_to_markdown(source), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
