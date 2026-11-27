#!/usr/bin/env python3
"""Combine OCR Markdown batches, localize images, and report math hazards."""

import argparse
import base64
import io
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

IMAGE_PATTERN = re.compile(
    r"!\[([^\]]*)\]\(\s*(?:<([^>]+)>|([^)]+?))\s*\)(\{[^{}\n]*\})?"
)
PAGE_BREAK = '```{=openxml}\n<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n```'


def markdown_link(target):
    return f"<{target}>" if any(character.isspace() for character in target) else target


class Preparer:
    def __init__(self, output, assets_dir, minimum_size, keep_small):
        self.output = output
        self.assets_dir = assets_dir
        self.minimum_size = minimum_size
        self.keep_small = keep_small
        self.kept = 0
        self.removed = 0
        self.part_number = 0
        self.image_number = 0

    def store_image(self, raw, suffix_hint):
        self.image_number += 1
        width = height = None
        detected_suffix = None
        try:
            with Image.open(io.BytesIO(raw)) as image:
                width, height = image.size
                detected_suffix = (image.format or "").lower()
        except Exception:
            pass
        suffix = detected_suffix or suffix_hint.lstrip(".").lower() or "png"
        if suffix == "jpeg":
            suffix = "jpg"
        suffix = re.sub(r"[^a-z0-9]", "", suffix) or "png"
        filename = f"part-{self.part_number:02d}-img-{self.image_number:03d}.{suffix}"
        destination = self.assets_dir / filename
        destination.write_bytes(raw)
        relative = Path(os.path.relpath(destination, self.output.parent)).as_posix()
        return relative, width, height

    def process_text(self, text, input_path):
        self.part_number += 1
        self.image_number = 0

        def replace_image(match):
            alt = match.group(1)
            target = match.group(2) if match.group(2) is not None else match.group(3)
            attributes = match.group(4) or ""
            raw = None
            suffix_hint = "png"

            if target.startswith("data:image/"):
                header, separator, payload = target.partition(",")
                if not separator or ";base64" not in header:
                    raise ValueError(f"Unsupported image data URI in {input_path}")
                media_type = header[5:].split(";", 1)[0]
                suffix_hint = media_type.split("/", 1)[1].split("+", 1)[0]
                try:
                    raw = base64.b64decode(re.sub(r"\s+", "", payload), validate=True)
                except Exception as exc:
                    raise ValueError(f"Cannot decode base64 image in {input_path}: {exc}") from exc
            else:
                parsed = urlsplit(target)
                if parsed.scheme or parsed.netloc:
                    return match.group(0)
                source = (input_path.parent / unquote(parsed.path)).resolve()
                if not source.is_file():
                    print(f"Warning: image not found, retaining link: {source}", file=sys.stderr)
                    return match.group(0)
                raw = source.read_bytes()
                suffix_hint = source.suffix

            relative, width, height = self.store_image(raw, suffix_hint)
            if (
                not self.keep_small
                and width is not None
                and width < self.minimum_size
                and height < self.minimum_size
            ):
                (self.output.parent / relative).unlink(missing_ok=True)
                self.removed += 1
                return ""
            if not attributes and width is not None and width > 700:
                attributes = "{width=90%}"
            self.kept += 1
            return f"![{alt}]({markdown_link(relative)}){attributes}"

        return IMAGE_PATTERN.sub(replace_image, text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="Markdown batches in original page order")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--assets-dir", type=Path, help="Default: <output-stem>-assets beside the output")
    parser.add_argument("--min-image-size", type=int, default=150, help="Remove images smaller than this in both dimensions")
    parser.add_argument("--keep-small-images", action="store_true", help="Retain all images regardless of dimensions")
    parser.add_argument("--page-break-before", help="Regex for headings that should start a new page; first match is unchanged")
    parser.add_argument("--strict", action="store_true", help="Fail on residual data URIs or odd unescaped dollar counts")
    args = parser.parse_args()

    if args.min_image_size < 1:
        parser.error("--min-image-size must be positive")
    missing = [str(path) for path in args.inputs if not path.is_file()]
    if missing:
        parser.error("Markdown input not found: " + ", ".join(missing))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    assets_dir = args.assets_dir or args.output.parent / f"{args.output.stem}-assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    preparer = Preparer(args.output, assets_dir, args.min_image_size, args.keep_small_images)
    parts = []
    for input_path in args.inputs:
        text = input_path.read_text(encoding="utf-8")
        parts.append(preparer.process_text(text, input_path))

    text = "\n\n".join(parts)
    # Remove accidental literal newline escapes without damaging commands such as \neq.
    text = re.sub(r"\\n(?![A-Za-z])", "", text)
    text = text.replace(".\\]", ".")

    if args.page_break_before:
        try:
            heading_pattern = re.compile(args.page_break_before, re.MULTILINE)
        except re.error as exc:
            parser.error(f"Invalid --page-break-before regex: {exc}")
        matches = list(heading_pattern.finditer(text))
        if matches:
            seen = 0

            def add_break(match):
                nonlocal seen
                seen += 1
                if seen == 1:
                    return match.group(0)
                return PAGE_BREAK + "\n\n" + match.group(0)

            text = heading_pattern.sub(add_break, text)

    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{4,}", "\n\n\n", text).strip() + "\n"
    args.output.write_text(text, encoding="utf-8")

    odd_math = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if len(re.findall(r"(?<!\\)\$", line)) % 2:
            odd_math.append((line_number, line))
    residual_data = text.count("data:image")
    literal_newlines = len(re.findall(r"\\n(?![A-Za-z])", text))

    print(f"Output: {args.output}")
    print(f"Kept images: {preparer.kept}; removed small images: {preparer.removed}")
    print(f"Residual data URIs: {residual_data}; literal newline escapes: {literal_newlines}")
    print(f"Lines with an odd number of unescaped dollar signs: {len(odd_math)}")
    for line_number, line in odd_math[:20]:
        print(f"  line {line_number}: {line}")

    if args.strict and (residual_data or literal_newlines or odd_math):
        raise SystemExit("Strict checks failed; review the Markdown before DOCX conversion")


if __name__ == "__main__":
    main()
