#!/usr/bin/env python3
"""将 Cursor / Claude 转录 JSONL（每行一条 JSON）转为 Markdown。

标题规则：
- 真实用户输入：`# 1. User`、`# 2. User`（仅计数非「纯 tool_result 回传」的 user 行）。
- 模型侧（assistant、unknown、以及仅含 tool_result 的 user 行）：按消息内 content 块展开为
  `## 1. model think`、`## 2. tool_use Read`、`## 3. tool_result of Read`、`## 4. model answer` …；
  二级标题序号在每次出现新的 `# N. User` 后从 1 重新计数。

大字段抬升：tool_result.content；Edit 的 input.old_string / new_string；
以及 tool_use 中 Bash 的 input.command、Write 的 input.content 在超过
`_HOIST_LONG_TOOL_INPUT_MIN_CHARS`（默认 50）字符时，JSON 内置为
「see content below」，正文在后续 Markdown 代码块中展示。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator

# 大字段抬升展示后，JSON 内用短占位符，正文在下方以可读 Markdown 呈现
_PH_TR_CONTENT = "see content below"
_PH_OLD_STRING = "see old_string below"
_PH_NEW_STRING = "see new_string below"
# tool_use.input 中 Bash command、Write content 等超过该字数则抬升（字符数）
_HOIST_LONG_TOOL_INPUT_MIN_CHARS = 50


class TranscriptState:
    """跨 JSONL 行追踪 tool_use id → 工具名，供 tool_result 标题使用。"""

    def __init__(self) -> None:
        self._tool_names: dict[str, str] = {}

    def register_tool_use(self, tool_id: Any, name: Any) -> None:
        if tool_id is not None and name:
            self._tool_names[str(tool_id)] = str(name)

    def tool_name_for_result(self, tool_use_id: Any) -> str:
        if tool_use_id is None:
            return "unknown"
        return self._tool_names.get(str(tool_use_id), "unknown")


def _fenced_code(lang: str, body: str) -> str:
    """用足够长的 fence，避免 body 内含 ``` 时破坏 Markdown。"""
    body = body.rstrip("\n") + "\n"
    fence = "```"
    while fence in body:
        fence += "`"
    lang = lang.strip() or ""
    prefix = f"{fence}{lang}\n" if lang else f"{fence}\n"
    return f"{prefix}{body}{fence}\n"


def _format_tool_result_block(block: dict[str, Any]) -> str:
    raw_content = block.get("content")
    if isinstance(raw_content, str) and raw_content:
        slim: dict[str, Any] = {**block, "content": _PH_TR_CONTENT}
        head = (
            f"<!-- tool_result -->\n{_fenced_code('json', json.dumps(slim, ensure_ascii=False, indent=2))}\n"
            f"**tool_result.content**（{_PH_TR_CONTENT}）\n\n{_fenced_code('text', raw_content)}"
        )
        return head
    if isinstance(raw_content, list) and raw_content:
        slim = {**block, "content": _PH_TR_CONTENT}
        below = json.dumps(raw_content, ensure_ascii=False, indent=2)
        return (
            f"<!-- tool_result -->\n{_fenced_code('json', json.dumps(slim, ensure_ascii=False, indent=2))}\n"
            f"**tool_result.content**（{_PH_TR_CONTENT}）\n\n{_fenced_code('json', below)}"
        )
    return f"<!-- tool_result -->\n{_fenced_code('json', json.dumps(block, ensure_ascii=False, indent=2))}"


def _format_tool_use_block(block: dict[str, Any]) -> str:
    inp = block.get("input")
    if not isinstance(inp, dict):
        return f"<!-- tool_use -->\n{_fenced_code('json', json.dumps(block, ensure_ascii=False, indent=2))}"

    slim_input = dict(inp)
    chunks_body: list[str] = []

    # Edit：有则始终抬升（与原行为一致）
    old_s = inp.get("old_string")
    new_s = inp.get("new_string")
    if isinstance(old_s, str) and old_s:
        slim_input["old_string"] = _PH_OLD_STRING
        chunks_body.append(
            f"**input.old_string**（{_PH_OLD_STRING}）\n\n{_fenced_code('text', old_s)}"
        )
    if isinstance(new_s, str) and new_s:
        slim_input["new_string"] = _PH_NEW_STRING
        chunks_body.append(
            f"**input.new_string**（{_PH_NEW_STRING}）\n\n{_fenced_code('text', new_s)}"
        )

    # Bash.command、Write.content 等：超过字数阈值用 see content below 占位
    for key in ("command", "content"):
        val = inp.get(key)
        if isinstance(val, str) and len(val) > _HOIST_LONG_TOOL_INPUT_MIN_CHARS:
            slim_input[key] = _PH_TR_CONTENT
            chunks_body.append(
                f"**input.{key}**（{_PH_TR_CONTENT}）\n\n{_fenced_code('text', val)}"
            )

    if not chunks_body:
        return f"<!-- tool_use -->\n{_fenced_code('json', json.dumps(block, ensure_ascii=False, indent=2))}"

    slim_block = {**block, "input": slim_input}
    head = f"<!-- tool_use -->\n{_fenced_code('json', json.dumps(slim_block, ensure_ascii=False, indent=2))}"
    return head + "\n\n" + "\n\n".join(chunks_body)


def _format_structured_block(block: dict[str, Any]) -> str | None:
    btype = block.get("type")
    if btype == "tool_result":
        return _format_tool_result_block(block)
    if btype == "tool_use":
        return _format_tool_use_block(block)
    return None


def _format_thinking_block(block: dict[str, Any]) -> str:
    parts: list[str] = ["<!-- thinking -->"]
    thinking = block.get("thinking")
    if isinstance(thinking, str) and thinking.strip():
        parts.append(thinking.strip())
    parts.append(_fenced_code("json", json.dumps(block, ensure_ascii=False, indent=2)))
    return "\n\n".join(parts)


def _format_fallback_block(block: dict[str, Any], btype: Any) -> str:
    inner = block.get("text")
    if isinstance(inner, str) and inner.strip():
        try:
            parsed = json.loads(inner)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            return _fenced_code("json", json.dumps(parsed, ensure_ascii=False, indent=2))
        return f"<!-- {btype} -->\n{inner}"
    return f"<!-- {btype} -->\n{_fenced_code('json', json.dumps(block, ensure_ascii=False, indent=2))}"


def _message_content(record: dict[str, Any]) -> Any:
    msg = record.get("message")
    if isinstance(msg, dict):
        return msg.get("content")
    if isinstance(msg, str):
        return msg
    if "content" in record:
        return record.get("content")
    return None


def _record_role(record: dict[str, Any]) -> str:
    """兼容 Cursor 顶层 role 与 Claude 的 type / message.role。"""
    r = record.get("role")
    if r is not None and str(r).strip() != "":
        return str(r).lower()
    msg = record.get("message")
    if isinstance(msg, dict):
        mr = msg.get("role")
        if mr is not None and str(mr).strip() != "":
            return str(mr).lower()
    t = record.get("type")
    if t is not None and str(t).strip() != "":
        return str(t).lower()
    return "unknown"


def _is_synthetic_tool_result_user(record: dict[str, Any]) -> bool:
    """Claude 将工具回传包装成 user 消息；应走 ## 编号而非新的 # User。"""
    if _record_role(record) != "user":
        return False
    raw = _message_content(record)
    if not isinstance(raw, list) or not raw:
        return False
    for b in raw:
        if not isinstance(b, dict) or b.get("type") != "tool_result":
            return False
    return True


def iter_model_segments_from_content(
    content: Any,
    state: TranscriptState,
) -> list[tuple[str, str]]:
    """将 assistant/unknown 消息的 content 拆成 (二级标题后缀, 正文) 列表。"""
    out: list[tuple[str, str]] = []
    if content is None:
        return out
    if isinstance(content, str):
        s = content.strip()
        return [("model answer", s)] if s else []
    if not isinstance(content, list):
        return [("model other", str(content))]

    for block in content:
        if not isinstance(block, dict):
            out.append(("model other", str(block)))
            continue

        btype = block.get("type")

        if btype == "text":
            t = str(block.get("text", "")).strip()
            if t:
                out.append(("model answer", t))
            continue

        if btype == "thinking":
            out.append(("model think", _format_thinking_block(block)))
            continue

        if btype == "tool_use":
            tid = block.get("id")
            name = block.get("name") or "unknown"
            state.register_tool_use(tid, name)
            body = _format_tool_use_block(block)
            out.append((f"tool_use {name}", body))
            continue

        if btype == "tool_result":
            tid = block.get("tool_use_id")
            tname = state.tool_name_for_result(tid)
            body = _format_tool_result_block(block)
            out.append((f"tool_result of {tname}", body))
            continue

        structured = _format_structured_block(block)
        if structured is not None:
            out.append((f"model {btype}" if btype else "model other", structured))
            continue

        inner = block.get("text")
        if isinstance(inner, str) and inner.strip():
            try:
                parsed = json.loads(inner)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict) and parsed.get("type") in (
                "thinking",
                "tool_use",
                "tool_result",
            ):
                out.extend(iter_model_segments_from_content([parsed], state))
                continue

        out.append((f"model {btype}" if btype else "model other", _format_fallback_block(block, btype)))

    return out


def iter_model_segments_from_record(
    record: dict[str, Any],
    state: TranscriptState,
) -> list[tuple[str, str]]:
    raw = _message_content(record)
    segments = iter_model_segments_from_content(raw, state)
    if segments:
        return segments
    body = json.dumps(record, ensure_ascii=False, indent=2)
    return [("model other", _fenced_code("json", body))]


def _extract_text_from_content(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return str(content)
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            parts.append(str(block))
            continue
        btype = block.get("type")
        if btype == "text":
            parts.append(str(block.get("text", "")))
        else:
            structured = _format_structured_block(block)
            if structured is not None:
                parts.append(structured)
                continue
            inner = block.get("text")
            if isinstance(inner, str) and inner.strip():
                try:
                    parsed = json.loads(inner)
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict):
                    structured_inner = _format_structured_block(parsed)
                    if structured_inner is not None:
                        parts.append(structured_inner)
                        continue
                parts.append(f"<!-- {btype} -->\n{inner}")
            else:
                parts.append(f"<!-- {btype} -->\n{_fenced_code('json', json.dumps(block, ensure_ascii=False, indent=2))}")
    return "\n\n".join(p for p in parts if p is not None)


def _body_for_record(record: dict[str, Any]) -> str:
    msg = record.get("message")
    if isinstance(msg, dict):
        return _extract_text_from_content(msg.get("content")).strip()
    if isinstance(msg, str):
        return msg.strip()
    if msg is None and "content" in record:
        return _extract_text_from_content(record.get("content")).strip()
    return json.dumps(record, ensure_ascii=False, indent=2)


def iter_records(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {e}") from e
            if isinstance(obj, dict):
                yield obj
            else:
                raise ValueError(f"{path}:{lineno}: expected JSON object, got {type(obj).__name__}")


def jsonl_to_markdown(
    path: Path,
    *,
    title: str = "对话转录",
    include_toc: bool = False,
) -> str:
    sections: list[str] = [f"# {title}\n", f"来源：`{path}`\n\n"]
    state = TranscriptState()
    user_idx = 0
    model_idx = 0
    toc_users: list[str] = []

    for record in iter_records(path):
        role = _record_role(record)
        if role == "user" and not _is_synthetic_tool_result_user(record):
            user_idx += 1
            model_idx = 0
            body = _body_for_record(record)
            h1 = f"# {user_idx}. User"
            toc_users.append(h1)
            sections.append(f"{h1}\n\n")
            sections.append(body if body else "_(空)_")
            sections.append("\n\n")
            continue

        for h2_suffix, seg_body in iter_model_segments_from_record(record, state):
            model_idx += 1
            sections.append(f"## {model_idx}. {h2_suffix}\n\n")
            sections.append(seg_body if seg_body else "_(空)_")
            sections.append("\n\n")

    if include_toc and toc_users:
        sections.insert(2, "## 目录（User）\n" + "".join(f"- {h}\n" for h in toc_users) + "\n")

    return "".join(sections).rstrip() + "\n"


def resolve_session(value: Path) -> Path:
    path = value.expanduser()
    if path.is_file():
        return path

    session_id = str(value)
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", session_id):
        raise FileNotFoundError(f"找不到 Claude Code session 文件：{value}")

    # 主会话位于项目目录下；仅匹配该层，避免把子代理记录当成主会话。
    matches = list((Path.home() / ".claude" / "projects").glob(f"*/{session_id.lower()}.jsonl"))
    if not matches:
        raise FileNotFoundError(f"找不到 Claude Code session ID：{session_id}")
    if len(matches) > 1:
        raise ValueError(f"session ID 匹配多个文件，请改用完整路径：{session_id}")
    return matches[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Claude Code session ID 或 .jsonl 路径")
    parser.add_argument("-o", "--output", type=Path, help="输出 .md 路径（默认与输入文件同名）")
    parser.add_argument("-t", "--title", default="对话转录", help="Markdown 主标题")
    parser.add_argument("--toc", action="store_true", help="生成简单目录")
    args = parser.parse_args(argv)

    try:
        source = resolve_session(args.input)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    md = jsonl_to_markdown(source, title=args.title, include_toc=args.toc)
    output = args.output or source.with_suffix(".md")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(md, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
