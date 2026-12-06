# henry-skills

我自己用的 agent skills，可在 Claude Code / Codex / Antigravity CLI 等工具中安装。


## Skills

| Skill | 说明 |
| --- | --- |
| [convert-pdf-to-word](skills/convert-pdf-to-word/SKILL.md) | PDF 转可编辑 Word：本地 MinerU 识别（standard 档模型），公式转 Word 原生 OMML，逐页视觉核对，支持 macOS / Windows |
| [review-helper](skills/review-helper/SKILL.md) | 代码 / PR 结构化 review：修改前后 UML 与 Flowchart 对比、抽象与信息隐藏评估、新增功能零污染检查、线性业务流程、分支判断与过度兜底检查 |
| [read-code](skills/read-code/SKILL.md) | 通用代码流程梳理：从源码与测试验证调用链，按稳定编号与模块结构增量生成带 Mermaid 流程图、可点击代码索引和最小示例的流程文档 |
| [convert-cc-session](skills/convert-cc-session/SKILL.md) | Claude Code 会话导出：按 session ID 或 JSONL 路径生成保留用户轮次、工具调用与结果的可读 Markdown |
| [convert-codex-session](skills/convert-codex-session/SKILL.md) | Codex 会话导出：按 session ID 或 JSONL 路径生成可跨服务商续读的 Markdown，保留可读推理摘要和工具记录 |

## 安装

**Claude Code**

```
claude plugin marketplace add jayhenry/henry-skills
claude plugin install henry-skills@henry-skills
```

**Codex**

```
codex plugin marketplace add jayhenry/henry-skills
codex plugin add henry-skills@henry-skills
```

**Antigravity CLI（agy，Google 官方，Gemini CLI 已弃用）**

```
agy plugin install https://github.com/jayhenry/henry-skills
```

也可以用 `npx skills@latest add jayhenry/henry-skills -a antigravity`。

**其他 agent（cursor / opencode / windsurf 等）**

```
npx skills@latest add jayhenry/henry-skills
```

## 使用注意

`convert-pdf-to-word` 需要本机安装 `mineru-kit` 和 Python 依赖，并下载 standard 档模型（数 GB）。首次使用请按 [skills/convert-pdf-to-word/references/setup.md](skills/convert-pdf-to-word/references/setup.md) 完成环境准备。
