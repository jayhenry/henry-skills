---
name: convert-cc-session
description: Export a Claude Code session as readable Markdown from its session ID or JSONL path. Use when asked to convert, inspect, transfer, or continue a Claude Code conversation through plain text.
---

# Convert Claude Code session

Set `SKILL_ROOT` to this skill's directory, then use the bundled converter with a full Claude Code session UUID or a JSONL file path:

```bash
python "$SKILL_ROOT/scripts/convert_cc_session.py" <session-id-or-jsonl-path> [-o output.md] [--toc] [-t title]
```

For an ID, the script finds the matching main-session JSONL under `~/.claude/projects/*/`. If several project directories contain the same ID, use a full path. By default, it writes a `.md` file beside the JSONL and prints that path. `-o` selects a different output location.

The export groups real user messages and model/tool content under numbered headings, preserving tool calls and results. Check that the Markdown contains the expected user turns, then give the user its path. Another session can read the file as context; the export does not migrate Claude Code's native session state.
