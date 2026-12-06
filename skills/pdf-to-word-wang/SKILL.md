---
name: pdf-to-word-wang
description: Convert PDF files to Word DOCX, including scanned Chinese worksheets, mathematics, formulas, tables, and diagrams; also reformat recognized lessons into styled Chinese handouts. Use for PDF 转 Word、PDF 转 DOCX、可编辑文字、可编辑公式、图片版 Word、讲义排版、知识要点、经典例题、练习巩固、智者挑战、讲义背景, or requests to make a PDF editable. Default to editable text with native Word equations; create page-image DOCX only when explicitly requested, and add the three-module handout version when handout formatting is requested.
---

# Convert PDF to Word

## Choose the route

- **Default: editable version.** Produce `<原名>（可编辑版）.docx` with selectable text and native Word OMML equations. Use MinerU standard-tier recognition, Markdown cleanup, Pandoc, visual comparison, and DOCX validation.
- **Only on an explicit image-version request:** produce `<原名>（图片版）.docx`, one rendered PDF page per Word page, without OCR. Phrases such as “图片版”“每页作为图片”“不需要可编辑” authorize this route; a bare “转成 Word” does not.
- **Additional handout version:** when the user requests 讲义排版、三模块重排、讲义背景 or similar work, first complete the editable route, then additionally produce `<原名>（讲义版）.docx` as described below. Do not use the image-version route for a handout.

Do not overwrite an existing output. Copy an external input into the current workspace first; perform intermediate work there. Copy the verified deliverable to the user-requested destination and compare hashes.

Read [references/quality-checklist.md](references/quality-checklist.md) before visual review or troubleshooting.

## Prepare tools

**本机（Windows, phzha）环境已就绪，直接使用，不要重装：**

- Python 环境：`D:\software\pdf2word-venv\Scripts\python.exe`（Python 3.12.3 独立 venv，已装齐全部依赖）
- `mineru-kit`：`D:\software\pdf2word-venv\Scripts\mineru-kit.exe`（MinerU 4.2.3）
- standard 档模型已就绪并通过 `models verify`（`C:\Users\phzha\.mineru\models\`，ONNX 版面模型 + MinerU2.5-Pro GGUF）
- CJK 参考 DOCX（仅在该文件实际存在时使用）：`D:\KimiData\daimon-share\daimon\runtime\kimi-code\home\plugins\managed\kimi-word\skills\kimi-word\assets\reference.docx`；不存在时省略 Pandoc 的 `--reference-doc`，不要假定它已安装。

Git Bash 中便捷用法：`export PDF2WORD_PY=/d/software/pdf2word-venv/Scripts/python.exe`，下文所有 `python` 与 `mineru-kit` 均用该 venv 内的对应程序（`mineru-kit` 在 `Scripts/` 下）。细节与踩坑记录见 [references/setup.md](references/setup.md) 的"本机环境"一节。

换机器或上述路径失效时的通用流程：use the project environment when available. Otherwise locate Conda and use the environment authorized by the user. Confirm these dependencies instead of assuming their paths:

- `mineru-kit` with standard-tier local models; `basic` is only a quick draft, not the default quality route.
- Python packages `pymupdf`, `Pillow`, `python-docx`, `lxml`, and `pypandoc_binary`.
- A CJK-friendly Pandoc reference DOCX. If the `kimi-word` skill is installed, use `<kimi-word-skill-dir>/assets/reference.docx`; otherwise generate the DOCX without `--reference-doc`.

Quick checks:

```bash
command -v mineru-kit
python -c "import pymupdf, PIL, docx, lxml, pypandoc; print(pypandoc.get_pandoc_path())"
mineru-kit models show    # standard tier repos must read 就绪
```

If standard models are absent and installation is authorized:

```bash
mineru-kit models download --tier standard --vlm-engine llama-cpp --source modelscope
```

On a machine where `mineru-kit` itself or the Python environment is missing, follow [references/setup.md](references/setup.md) — it covers the full fresh-machine bootstrap on macOS and Windows (Conda, pip packages, model download, verification, smoke test, performance notes, and common failures). Installing tools or downloading models (several GB) requires user authorization first.

Set `SKILL_ROOT` to this skill's directory. All commands below use paths relative to the workspace. Shell snippets use bash syntax; on Windows run them in Git Bash, or adapt to PowerShell using the equivalents in references/setup.md.

## Editable version (default)

### 1. Recognize in page batches

Determine the PDF page count with PyMuPDF. Use batches of at most 20 pages; use smaller batches when memory or runtime requires it. For scanned pages:

```bash
mineru-kit parse "input.pdf" -o "work/standard-01.md" \
  --tier standard --pages 1-20 --ocr-mode ocr --disable-image-analysis
```

Continue with `21-40`, `41-60`, and so on. Keep the batches separate until all succeed. Do not use the retired `mineru -p ... -b pipeline` command.

### 2. Prepare clean Markdown

```bash
python "$SKILL_ROOT/scripts/prepare_editable.py" \
  "work/standard-01.md" "work/standard-02.md" \
  -o "work/editable.md" --strict
```

The script decodes base64 images, copies referenced local images into one assets directory, removes decorative images smaller than 150 px in **both** dimensions, constrains wide images, joins batches in the supplied order, and reports residual data URIs or suspicious math delimiters. Preserve geometry, axes, tables, knowledge diagrams, and meaningful illustrations. Use `--keep-small-images` when small images contain content.

Optionally pass `--page-break-before '^# 第.+讲'` to start matching top-level sections on new Word pages. Never bundle document-specific answer or formula replacements in this reusable workflow.

### 3. Compare against the original visually

Render originals for review:

```bash
python "$SKILL_ROOT/scripts/render_pdf.py" "input.pdf" "work/original-pages" --dpi 144
```

Use vision to compare every page when exhaustive accuracy is claimed; for long documents, review in batches. Treat OCR as a draft, not evidence of correctness. Check question numbers, variables, signs, superscripts, subscripts, fractions, radicals, absolute values, Greek letters, tables, and shaded/blank boxes. Correct only discrepancies confirmed against the original page. If full review was not completed, state that limitation plainly.

### 4. Build native-equation DOCX

Locate Pandoc and convert the reviewed Markdown:

```bash
PANDOC="$(python -c 'import pypandoc; print(pypandoc.get_pandoc_path())')"
"$PANDOC" "work/editable.md" -o "output（可编辑版）.docx" \
  --from=markdown --to=docx --standalone \
  --resource-path="work" \
  --reference-doc="<path-to-cjk-reference.docx>"   # omit this flag if none is available
python "$SKILL_ROOT/scripts/normalize_docx.py" "output（可编辑版）.docx"
```

Pandoc converts LaTeX math to Word OMML. The normalizer removes conflicting math run styles, sets explicit table widths, and adds East Asian fonts without rewriting the document through an office suite.

### 5. Validate and inspect

If the `kimi-word` skill is installed, prefer its full gate:

```bash
python "<kimi-word-skill-dir>/scripts/docx.py" validate "output（可编辑版）.docx"
```

If that installed version exposes a `render` command, use it; otherwise export the DOCX to PDF through Word/WPS and run `python "$SKILL_ROOT/scripts/render_pdf.py" "work/docx-qa.pdf" "work/docx-qa" --dpi 144`. Do not assume every kimi-word version supports `render`.

Without kimi-word, run the bundled structural check:

```bash
python "$SKILL_ROOT/scripts/check_docx.py" "output（可编辑版）.docx"
```

Require validation to pass. Inspect the rendered result (kimi-word) or the document opened in Word/WPS for blank pages, clipped equations, broken tables, missing diagrams, and garbled Chinese. If visual inspection was unavailable or covered only part of the document, report that limitation. Do not use LibreOffice for the visual check — its layout differs from Word.

## Additional handout version

Use the reviewed `work/editable.md`, not an unreviewed OCR draft. If the user supplies a Word/PDF layout sample, inspect it before composing and follow its visual hierarchy where possible; the fixed rules below take precedence. Without a sample, use the bundled layout and do not claim exact sample replication.

### 1. Recompose into three modules

Write `work/handout-source.md` with exactly these level-1 headings and no preamble:

```markdown
# 知识要点
- 汇总本次课全部知识要点……

# 经典例题
## 例题一
……
## 智者挑战·例题7
……

# 练习巩固
## 练习一
……
```

Apply these content rules:

1. **知识要点：** summarize all lesson knowledge points on one page. Preserve meaning; do not invent facts or omit a distinct topic. If rendering overflows, condense the summary rather than reducing the 12 pt body font.
2. **经典例题：** preserve source questions, order, diagrams, equations, and numbering. Use `例题一、例题二……`; designate the last item in this module as `智者挑战·例题N`, where `N` continues the preceding sequence (for example, after 例题6 use 例题7). If the source already names a challenge, preserve its content and normalize only the title. Do not add or delete questions merely to fit the template. Use at most two examples per page and generous inter-question spacing.
3. **练习巩固：** preserve the exercises in source order and title them `练习一、练习二……`. Use at most two exercises per page and the same generous inter-question spacing as classic examples.

Run the deterministic gate to normalize Chinese question numbers, reject missing/extra modules or discontinuous numbering, and insert module/example/practice page breaks:

```bash
python "$SKILL_ROOT/scripts/prepare_handout.py" \
  "work/handout-source.md" -o "work/handout.md"
```

### 2. Build and style the handout

```bash
"$PANDOC" "work/handout.md" -o "work/handout-normalized.docx" \
  --from=markdown --to=docx --standalone --resource-path="work"
python "$SKILL_ROOT/scripts/normalize_docx.py" "work/handout-normalized.docx"
python "$SKILL_ROOT/scripts/format_handout.py" \
  "work/handout-normalized.docx" "output（讲义版）.docx"
```

The formatter applies A4 pages, Microsoft YaHei 12 pt (小四) Chinese body text, Times New Roman 12 pt Latin letters/numbers, 96 pt spacing between questions (12 pt before the first question after a module heading) and 24 pt after each question heading, and the bundled `assets/handout-background.jpg` as a full-page image behind text on every page. Use `--background "<user-image>"` when the user supplies a different background. It preserves native OMML equations. The default text margins are 18 mm top/bottom and 20 mm left/right; adjust `--margin-mm` only when needed for the background's safe area.

### 3. Validate the rendered handout

Run the same DOCX validation as the editable route, then export through Word/WPS and inspect every available page. Confirm:

- All three modules occur once in the required order, and no source question or diagram was lost.
- 知识要点 occupies exactly one page; both 经典例题 and 练习巩固 have no more than two questions on any page, with clearly visible 96 pt pre-heading spacing; the final classic-example title is `智者挑战·例题N` with the correct number.
- The background appears on every page behind the content; Chinese and Latin fonts are correct; equations, tables, and diagrams are not clipped.
- If a pair of long examples or practices creates awkward pagination, revise the source arrangement without exceeding two per page or reducing body text below 12 pt; do not shrink the prescribed spacing merely to fit more questions.

## Image version (explicit request only)

```bash
python "$SKILL_ROOT/scripts/render_pdf.py" "input.pdf" "work/pages" --dpi 180
python "$SKILL_ROOT/scripts/image_docx.py" "work/pages" "output（图片版）.docx"
```

Then run the same validation and one-time visual checks above. Confirm page count, original order, orientation, and one image per PDF page. Do not OCR this route or describe its text as editable.

## Delivery

Return the DOCX file(s), identify each as editable/native-equation, handout-formatted, or image-based, and summarize checks actually completed. For a handout request, return both the editable and handout versions. Never claim page-by-page mathematical accuracy solely because OCR, Pandoc, or structural validation succeeded; never claim one-page knowledge points, two-question example/practice pages, generous spacing, or full-page backgrounds without visual inspection.
