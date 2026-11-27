#!/usr/bin/env python3
"""Create an image-based DOCX with one rendered PDF page per Word page."""

import argparse
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Emu, Mm, Pt
from PIL import Image


def natural_key(path):
    return [int(piece) if piece.isdigit() else piece.lower() for piece in re.split(r"(\d+)", path.name)]


def image_list(image_dir):
    manifest_path = image_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return [image_dir / record["file"] for record in manifest["pages"]]
    return sorted(image_dir.glob("page-*.png"), key=natural_key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_dir", type=Path, help="Directory produced by render_pdf.py")
    parser.add_argument("output", type=Path)
    parser.add_argument("--margin-mm", type=float, default=10.0, help="Page margin in millimetres (default: 10)")
    args = parser.parse_args()

    if not 0 <= args.margin_mm <= 25:
        parser.error("--margin-mm must be between 0 and 25")
    images = image_list(args.image_dir)
    if not images:
        parser.error(f"No rendered pages found in {args.image_dir}")
    missing = [str(path) for path in images if not path.is_file()]
    if missing:
        parser.error("Rendered image not found: " + ", ".join(missing))

    document = Document()
    section = document.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = section.bottom_margin = Mm(args.margin_mm)
    section.left_margin = section.right_margin = Mm(args.margin_mm)
    section.header_distance = section.footer_distance = Mm(0)
    available_width = int(section.page_width - section.left_margin - section.right_margin)
    available_height = int(section.page_height - section.top_margin - section.bottom_margin)

    normal = document.styles["Normal"]
    normal.font.name = "SimSun"
    normal.font.size = Pt(10)
    normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "SimSun")

    for index, image_path in enumerate(images):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1
        with Image.open(image_path) as image:
            ratio = image.width / image.height
        if available_width / available_height < ratio:
            width = available_width
            height = int(width / ratio)
        else:
            height = available_height
            width = int(height * ratio)
        paragraph.add_run().add_picture(str(image_path), width=Emu(width), height=Emu(height))
        if index != len(images) - 1:
            document.add_page_break()

    document.core_properties.title = args.output.stem
    args.output.parent.mkdir(parents=True, exist_ok=True)
    document.save(args.output)

    checked = Document(args.output)
    if len(checked.inline_shapes) != len(images):
        raise RuntimeError("DOCX image count does not match the rendered page count")
    print(f"Created {args.output} with {len(images)} page image(s)")


if __name__ == "__main__":
    main()
