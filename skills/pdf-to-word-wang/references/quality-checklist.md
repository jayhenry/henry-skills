# Quality checklist

## Recognition review

Compare the OCR Markdown with the rendered original, not with another OCR output. Work in page batches and record which ranges were actually reviewed.

Check especially:

- Question numbers, option labels, section numbering, and missing lines.
- `x`, `y`, `a`, and Greek `α`; minus signs versus dashes; `1`, `l`, and `I`.
- Superscripts, subscripts, fraction numerators and denominators, radicals, and absolute-value bars.
- Mixed numbers, negative numbers, multiplication and division signs, decimal points, and units.
- Filled squares, blank boxes, underlines, and other mathematical placeholders. Do not silently replace an unreadable symbol with a guess.
- Table row/column alignment, diagram labels, number lines, geometry points, and shaded regions.

Keep a document-specific correction in the working Markdown only after visual confirmation. Never generalize a correction from one document into the reusable scripts.

## Markdown gates

Before Pandoc:

- No residual `data:image` URI or accidental literal `\n` escape.
- No suspicious odd count of unescaped `$` on a line. Inspect currency or other legitimate exceptions manually.
- No leaked LaTeX source outside intended math delimiters.
- All referenced images exist and display. Small decorative icons may be removed; mathematical or instructional images must remain.
- Page breaks occur only at intended section boundaries.

Use `prepare_editable.py --strict` as a gate, then resolve every reported item. The gate detects syntax hazards; it does not prove OCR accuracy.

## DOCX gates

After Pandoc and `normalize_docx.py`:

1. Run structural validation and require `PASSED`.
2. Count `m:oMath` elements when equations are expected; a count of zero is a warning, not an automatic failure for text-only documents.
3. Confirm expected diagrams and tables remain.
4. Render or open once and inspect available pages for clipping, overflow, near-blank pages, broken tables, missing fonts, and formula layout problems.
5. State any render-page limit or unchecked source-page range. Do not claim exhaustive visual QA from a partial review.

## Handout-version gates

- Use the reviewed editable Markdown as the content source. The level-1 module sequence is exactly 知识要点 → 经典例题 → 练习巩固, with no extra module.
- Reconcile every source example, exercise, table, and instructional diagram with the recomposed handout. Summarize only the knowledge-points module; do not silently drop or invent questions.
- Confirm the final classic example is `智者挑战·例题N`, its number continues the preceding sequence, and earlier example/practice numbers remain continuous.
- Chinese body text is Microsoft YaHei 12 pt (小四); Latin letters and numbers are Times New Roman 12 pt. Native OMML equations remain editable.
- Inspect rendered pages: knowledge points fit exactly one page; no classic-example or practice page contains more than two questions; question headings have 96 pt space before them between questions (12 pt for the first question after a module heading) and 24 pt after them, producing a clearly visible gap; no pair overflows badly.
- The selected background appears on every page, behind rather than covering text. Check all sections, including first/even-page variants when enabled.
- A page break or structural validator alone does not prove one-page knowledge points, readable spacing, correct font substitution, or background placement.

## Image-version gates

- The user explicitly requested an image-based document.
- The manifest order matches the original PDF page order and contains every requested page.
- The DOCX inline-image count equals the manifest page count.
- Rotation and orientation look correct; pages are neither cropped nor duplicated.
- Do not run OCR and do not call the result editable.

## Common failures

- **`mineru` command or old backend arguments fail:** use `mineru-kit parse`; check the installed version's `--help` rather than mixing old command syntax.
- **A long recognition batch times out:** retain completed batches and rerun only the missing range with fewer pages.
- **Standard models are unavailable:** download them only in an authorized environment. A basic-tier result is a draft and still needs visual checking.
- **Pandoc cannot find images:** pass the Markdown directory as `--resource-path`; keep generated relative links intact.
- **Formulas appear as plain LaTeX:** inspect dollar delimiters and malformed OCR commands before reconversion; do not fix the DOCX by pasting screenshots.
- **Chinese fonts or table widths are inconsistent:** run `normalize_docx.py`, then repeat structural validation.
- **A small but meaningful image disappeared:** rerun preparation with `--keep-small-images` or a lower `--min-image-size`.
