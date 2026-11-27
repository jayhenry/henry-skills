#!/usr/bin/env python3
"""Normalize Pandoc DOCX math styles, table widths, and East Asian fonts."""

import argparse
import os
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS = {"w": W, "m": M}
qn = etree.QName


def serialize(root):
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?", help="Default: normalize the input in place")
    args = parser.parse_args()
    source = args.input
    destination = args.output or source
    if not source.is_file():
        parser.error(f"DOCX not found: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(source, "r") as archive:
        infos = archive.infolist()
        payloads = {info.filename: archive.read(info.filename) for info in infos}
    required = {"word/document.xml", "word/styles.xml"}
    if not required.issubset(payloads):
        parser.error("Not a valid Word document with document.xml and styles.xml")

    document = etree.fromstring(payloads["word/document.xml"])
    removed_styles = 0
    for run_properties in document.xpath(".//m:rPr[m:nor and m:sty]", namespaces=NS):
        for style in run_properties.xpath("./m:sty", namespaces=NS):
            run_properties.remove(style)
            removed_styles += 1

    normalized_tables = 0
    for table in document.xpath(".//w:tbl", namespaces=NS):
        grid_widths = [
            int(column.get(qn(W, "w"), "0"))
            for column in table.xpath("./w:tblGrid/w:gridCol", namespaces=NS)
        ]
        total_width = sum(grid_widths) if grid_widths else 7920
        table_properties = table.find(qn(W, "tblPr"))
        if table_properties is None:
            table_properties = etree.Element(qn(W, "tblPr"))
            table.insert(0, table_properties)
        table_width = table_properties.find(qn(W, "tblW"))
        if table_width is None:
            table_width = etree.SubElement(table_properties, qn(W, "tblW"))
        table_width.set(qn(W, "type"), "dxa")
        table_width.set(qn(W, "w"), str(total_width))

        first_row = table.find(qn(W, "tr"))
        if first_row is not None and grid_widths:
            for index, cell in enumerate(first_row.findall(qn(W, "tc"))):
                cell_properties = cell.find(qn(W, "tcPr"))
                if cell_properties is None:
                    cell_properties = etree.Element(qn(W, "tcPr"))
                    cell.insert(0, cell_properties)
                cell_width = cell_properties.find(qn(W, "tcW"))
                if cell_width is None:
                    cell_width = etree.Element(qn(W, "tcW"))
                    cell_properties.insert(0, cell_width)
                cell_width.set(qn(W, "type"), "dxa")
                cell_width.set(qn(W, "w"), str(grid_widths[min(index, len(grid_widths) - 1)]))
        normalized_tables += 1

    styles = etree.fromstring(payloads["word/styles.xml"])
    added_fonts = 0
    for style in styles.xpath(".//w:style", namespaces=NS):
        style_id = style.get(qn(W, "styleId"), "")
        name_node = style.find(qn(W, "name"))
        style_name = name_node.get(qn(W, "val"), "") if name_node is not None else ""
        is_heading = any(token in (style_id + " " + style_name).lower() for token in ("heading", "title", "toc"))
        east_asia = "Microsoft YaHei" if is_heading else "SimSun"
        for fonts in style.xpath(".//w:rFonts[not(@w:eastAsia)]", namespaces=NS):
            if fonts.get(qn(W, "ascii")) or fonts.get(qn(W, "hAnsi")):
                fonts.set(qn(W, "eastAsia"), east_asia)
                added_fonts += 1

    payloads["word/document.xml"] = serialize(document)
    payloads["word/styles.xml"] = serialize(styles)
    temporary_handle = tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".docx", delete=False)
    temporary_path = Path(temporary_handle.name)
    temporary_handle.close()
    try:
        with zipfile.ZipFile(temporary_path, "w") as archive:
            for info in infos:
                archive.writestr(info, payloads[info.filename])
        with zipfile.ZipFile(temporary_path, "r") as archive:
            if archive.testzip() is not None:
                raise RuntimeError("Normalized DOCX failed its ZIP integrity check")
        os.replace(temporary_path, destination)
    finally:
        temporary_path.unlink(missing_ok=True)

    print(f"Removed conflicting math styles: {removed_styles}")
    print(f"Normalized table widths: {normalized_tables}")
    print(f"Added East Asian font declarations: {added_fonts}")
    print(f"Normalized: {destination}")


if __name__ == "__main__":
    main()
