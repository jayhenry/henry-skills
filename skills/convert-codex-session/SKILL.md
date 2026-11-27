---
name: convert-codex-session
description: Export a Codex session JSONL as readable Markdown so a new session can reconstruct the visible conversation across API providers. Use when asked to convert, inspect, transfer, or continue a Codex session through plain text.
---

# Convert Codex session

Set `SKILL_ROOT` to this skill's directory, then use the bundled script with a Codex session JSONL path or a full session ID:

```bash
python "$SKILL_ROOT/scripts/convert_codex_session.py" <session.jsonl-or-id> [output.md]
```

For an ID, the script finds the matching JSONL under `~/.codex/sessions/` or `~/.codex/archived_sessions/`. The default output is a `.md` file beside that JSONL. The script reads `response_item` records in order, omits duplicate UI events and injected instructions, numbers real User turns as H1 and model/tool entries within each turn as H2, and renders their readable text. It preserves prose as Markdown, lowers headings inside prose below the conversation headings, and indents tool code and logs. Encrypted reasoning is omitted; readable reasoning summaries are included.

Check that the output contains the expected User turns, then give the user the Markdown file path. For cross-provider continuation, the new session can read this file as context. The export does not migrate native session state or decrypt hidden content.
