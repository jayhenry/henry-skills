#!/usr/bin/env python3
"""Lightweight DOCX sanity check for convert-pdf-to-word.

Fallback validator for environments without the kimi-word skill. It checks
package integrity and reports content statistics; it is NOT a full OOXML
schema validator. Exit 0 = pass, 1 = violation, 2 = usage error.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

try:
    from lxml import etree
except ImportError:  # lxml is a declared dependency of the skill
    print("FAILED: lxml is not installed; cannot parse document.xml")
    sys.exit(1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_docx.py <file.docx>")
        return 2

    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"FAILED: file not found: {path}")
        return 2

    failures: list[str] = []
    warnings: list[str] = []

    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        print(f"FAILED: {path.name} is not a valid ZIP/DOCX package")
        return 1

    bad = zf.testzip()
    if bad is not None:
        failures.append(f"corrupt member in package: {bad}")

    names = set(zf.namelist())
    for required in ("[Content_Types].xml", "_rels/.rels", "word/document.xml"):
        if required not in names:
            failures.append(f"missing required part: {required}")

    document = b""
    if "word/document.xml" in names:
        document = zf.read("word/document.xml")
        try:
            etree.fromstring(document)
        except etree.XMLSyntaxError as exc:
            failures.append(f"word/document.xml is not well-formed XML: {exc}")

    # Every image relationship target should exist in the package.
    rels_name = "word/_rels/document.xml.rels"
    if rels_name in names:
        rels = etree.fromstring(zf.read(rels_name))
        for rel in rels:
            target = rel.get("Target", "")
            if target.startswith(("http://", "https://")):
                continue
            resolved = "word/" + target if not target.startswith("/") else target.lstrip("/")
            resolved = str(Path(resolved).as_posix())
            # normalize any ".." segments
            parts: list[str] = []
            for part in resolved.split("/"):
                if part == "..":
                    if parts:
                        parts.pop()
                elif part not in ("", "."):
                    parts.append(part)
            resolved = "/".join(parts)
            if "media/" in resolved and resolved not in names:
                failures.append(f"dangling image relationship target: {target}")

    text = document.decode("utf-8", errors="replace")
    omath = len(re.findall(r"<m:oMath[ >]", text))
    images = text.count("<w:drawing>")
    tables = text.count("<w:tbl>")
    if omath == 0:
        warnings.append("no OMML equations found (fine for text-only documents)")

    for failure in failures:
        print(f"✗ {failure}")
    for warning in warnings:
        print(f"⚠ {warning}")
    print(f"oMath: {omath} | drawings: {images} | tables: {tables}")

    if failures:
        print("FAILED")
        return 1
    print("PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
