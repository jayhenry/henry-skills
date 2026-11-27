#!/usr/bin/env python3
"""Render selected PDF pages to PNG files and write an ordered manifest."""

import argparse
import json
import re
from pathlib import Path

import pymupdf


def parse_pages(specification, page_count):
    if not specification:
        return list(range(page_count))
    pages = set()
    for item in specification.split(","):
        item = item.strip()
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", item)
        if not match:
            raise ValueError(f"Invalid page range: {item!r}; use forms such as 1-20,22,25-27")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > page_count:
            raise ValueError(f"Page range {item!r} is outside 1-{page_count}")
        pages.update(range(start - 1, end))
    return sorted(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--dpi", type=int, default=180, help="Rendering resolution (default: 180)")
    parser.add_argument("--pages", help="One-based ranges such as 1-20,22,25-27; default: all pages")
    args = parser.parse_args()

    if args.dpi < 72 or args.dpi > 600:
        parser.error("--dpi must be between 72 and 600")
    if not args.pdf.is_file():
        parser.error(f"PDF not found: {args.pdf}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(args.pdf) as document:
        try:
            selected = parse_pages(args.pages, len(document))
        except ValueError as exc:
            parser.error(str(exc))
        if not selected:
            parser.error("No pages selected")

        records = []
        for index in selected:
            page = document[index]
            pixmap = page.get_pixmap(dpi=args.dpi, alpha=False)
            filename = f"page-{index + 1:04d}.png"
            destination = args.output_dir / filename
            pixmap.save(destination)
            records.append({
                "page": index + 1,
                "file": filename,
                "pixel_width": pixmap.width,
                "pixel_height": pixmap.height,
                "width_points": page.rect.width,
                "height_points": page.rect.height,
            })
            print(f"Rendered page {index + 1}/{len(document)}: {destination}")

    manifest = {
        "source_pdf": args.pdf.name,
        "dpi": args.dpi,
        "pages": records,
    }
    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rendered {len(records)} page(s); manifest: {manifest_path}")


if __name__ == "__main__":
    main()
