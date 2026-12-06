#!/usr/bin/env python3
"""Apply Wang handout fonts, A4 layout, and a full-page background to DOCX."""

import argparse
import os
import posixpath
import re
import tempfile
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
NS = {"w": W, "r": R, "rel": REL, "ct": CT, "wp": WP, "a": A, "pic": PIC}
qn = etree.QName
HEADER_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header"
IMAGE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
HEADER_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"
A4_WIDTH_EMU = 210 * 36000
A4_HEIGHT_EMU = 297 * 36000


def serialize(root):
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True, standalone=True)


def child(parent, tag, first=False):
    node = parent.find(qn(W, tag))
    if node is None:
        node = etree.Element(qn(W, tag))
        if first:
            parent.insert(0, node)
        else:
            parent.append(node)
    return node


def reorder_children(parent, order):
    positions = {qn(W, tag): index for index, tag in enumerate(order)}
    parent[:] = sorted(parent, key=lambda node: positions.get(node.tag, len(order)))


def set_fonts_and_size(run_properties, size=None, bold=None):
    fonts = child(run_properties, "rFonts", first=True)
    for key, value in (("ascii", "Times New Roman"), ("hAnsi", "Times New Roman"),
                       ("cs", "Times New Roman"), ("eastAsia", "Microsoft YaHei")):
        fonts.set(qn(W, key), value)
    for key in ("asciiTheme", "hAnsiTheme", "csTheme", "eastAsiaTheme"):
        fonts.attrib.pop(qn(W, key), None)
    if bold is not None:
        for tag in ("b", "bCs"):
            node = child(run_properties, tag)
            node.set(qn(W, "val"), "1" if bold else "0")
    if size is not None:
        for tag in ("sz", "szCs"):
            node = child(run_properties, tag)
            node.set(qn(W, "val"), str(size))
    reorder_children(run_properties, [
        "rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike",
        "dstrike", "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid",
        "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz", "szCs",
        "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs",
        "em", "lang", "eastAsianLayout", "specVanish", "oMath", "rPrChange",
    ])


def heading_level(paragraph):
    style = paragraph.find("./w:pPr/w:pStyle", namespaces=NS)
    value = style.get(qn(W, "val"), "") if style is not None else ""
    match = re.fullmatch(r"(?:Heading|heading)\s*([12])", value)
    return int(match.group(1)) if match else 0


def paragraph_text(paragraph):
    return "".join(paragraph.xpath(".//w:t/text()", namespaces=NS)).strip()


def style_document(document, styles):
    defaults = styles.find("./w:docDefaults/w:rPrDefault/w:rPr", namespaces=NS)
    if defaults is None:
        rpr_default = styles.find("./w:docDefaults/w:rPrDefault", namespaces=NS)
        if rpr_default is None:
            doc_defaults = styles.find(qn(W, "docDefaults"))
            if doc_defaults is None:
                doc_defaults = etree.Element(qn(W, "docDefaults"))
                styles.insert(0, doc_defaults)
            rpr_default = etree.SubElement(doc_defaults, qn(W, "rPrDefault"))
        defaults = etree.SubElement(rpr_default, qn(W, "rPr"))
    set_fonts_and_size(defaults, size=24)

    for style in styles.xpath(".//w:style", namespaces=NS):
        if style.get(qn(W, "type")) not in ("paragraph", "character"):
            continue
        run_properties = child(style, "rPr")
        style_id = style.get(qn(W, "styleId"), "")
        match = re.fullmatch(r"(?:Heading|heading)\s*([12])", style_id)
        level = int(match.group(1)) if match else 0
        set_fonts_and_size(run_properties, size={1: 32, 2: 28}.get(level, 24), bold=True if level else None)
        reorder_children(style, [
            "name", "basedOn", "next", "link", "autoRedefine", "hidden", "uiPriority",
            "semiHidden", "unhideWhenUsed", "qFormat", "locked", "personal", "personalCompose",
            "personalReply", "rsid", "pPr", "rPr", "tblPr", "trPr", "tcPr",
        ])

    run_count = 0
    previous_level = 0
    for paragraph in document.xpath(".//w:body//w:p", namespaces=NS):
        level = heading_level(paragraph)
        size = {1: 32, 2: 28}.get(level, 24)
        paragraph_properties = child(paragraph, "pPr", first=True)
        spacing = child(paragraph_properties, "spacing")
        heading_before = "240" if level == 2 and previous_level == 1 else "1920"
        spacing.set(qn(W, "before"), "0" if level == 1 else heading_before if level == 2 else "0")
        spacing.set(qn(W, "after"), "240" if level == 1 else "480" if level == 2 else "120")
        if not level:
            spacing.set(qn(W, "line"), "276")
            spacing.set(qn(W, "lineRule"), "auto")
        else:
            child(paragraph_properties, "keepNext")
            if level == 1:
                justification = child(paragraph_properties, "jc")
                justification.set(qn(W, "val"), "center")
        reorder_children(paragraph_properties, [
            "pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
            "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens",
            "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN",
            "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing",
            "mirrorIndents", "suppressOverlap", "jc", "textDirection", "textAlignment",
            "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange",
        ])
        for run in paragraph.xpath(".//w:r", namespaces=NS):
            run_properties = child(run, "rPr", first=True)
            set_fonts_and_size(run_properties, size=size, bold=True if level else None)
            run_count += 1
        previous_level = level
    return run_count


def set_a4_sections(document, margin_mm):
    margin_top_bottom = round(margin_mm * 1440 / 25.4)
    margin_left_right = round(20 * 1440 / 25.4)
    sections = document.xpath(".//w:sectPr", namespaces=NS)
    for section in sections:
        page_size = child(section, "pgSz")
        page_size.set(qn(W, "w"), "11906")
        page_size.set(qn(W, "h"), "16838")
        margins = child(section, "pgMar")
        for key, value in (("top", margin_top_bottom), ("bottom", margin_top_bottom),
                           ("left", margin_left_right), ("right", margin_left_right),
                           ("header", 0), ("footer", 567), ("gutter", 0)):
            margins.set(qn(W, key), str(value))
    return sections


def unique_name(payloads, stem, suffix):
    candidate = f"{stem}{suffix}"
    counter = 1
    while candidate in payloads:
        candidate = f"{stem}{counter}{suffix}"
        counter += 1
    return candidate


def new_relationship_id(relationships):
    used = {node.get("Id", "") for node in relationships}
    number = 1
    while f"rId{number}" in used:
        number += 1
    return f"rId{number}"


def resolve_target(source_part, target):
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))


def background_paragraph(relationship_id, drawing_id):
    xml = f"""<w:p xmlns:w="{W}" xmlns:r="{R}" xmlns:wp="{WP}" xmlns:a="{A}" xmlns:pic="{PIC}">
  <w:pPr><w:spacing w:before="0" w:after="0" w:line="1" w:lineRule="exact"/></w:pPr>
  <w:r><w:drawing>
    <wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="0" behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1">
      <wp:simplePos x="0" y="0"/>
      <wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>
      <wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV>
      <wp:extent cx="{A4_WIDTH_EMU}" cy="{A4_HEIGHT_EMU}"/>
      <wp:effectExtent l="0" t="0" r="0" b="0"/>
      <wp:wrapNone/>
      <wp:docPr id="{drawing_id}" name="Handout background" descr="Full-page handout background"/>
      <wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="0"/></wp:cNvGraphicFramePr>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
        <pic:pic>
          <pic:nvPicPr><pic:cNvPr id="0" name="handout-background"/><pic:cNvPicPr/></pic:nvPicPr>
          <pic:blipFill><a:blip r:embed="{relationship_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
          <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{A4_WIDTH_EMU}" cy="{A4_HEIGHT_EMU}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
        </pic:pic>
      </a:graphicData></a:graphic>
    </wp:anchor>
  </w:drawing></w:r>
</w:p>"""
    return etree.fromstring(xml.encode("utf-8"))


def patch_header(payloads, header_name, media_name):
    if header_name in payloads:
        header = etree.fromstring(payloads[header_name])
    else:
        header = etree.Element(qn(W, "hdr"), nsmap={"w": W, "r": R})
    for paragraph in header.xpath("./w:p[.//wp:docPr[@name='Handout background']]", namespaces=NS):
        header.remove(paragraph)

    basename = posixpath.basename(header_name)
    rels_name = f"word/_rels/{basename}.rels"
    if rels_name in payloads:
        relationships = etree.fromstring(payloads[rels_name])
    else:
        relationships = etree.Element(qn(REL, "Relationships"), nsmap={None: REL})
    relationship_id = new_relationship_id(relationships)
    relationship = etree.SubElement(relationships, qn(REL, "Relationship"))
    relationship.set("Id", relationship_id)
    relationship.set("Type", IMAGE_REL)
    relationship.set("Target", f"media/{posixpath.basename(media_name)}")
    drawing_ids = [int(value) for value in header.xpath(".//wp:docPr/@id", namespaces=NS) if str(value).isdigit()]
    header.insert(0, background_paragraph(relationship_id, max(drawing_ids, default=0) + 1))
    payloads[header_name] = serialize(header)
    payloads[rels_name] = serialize(relationships)


def apply_background(payloads, document, sections, background, content_types):
    suffix = background.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png"):
        raise ValueError("Background must be a JPG or PNG image")
    with Image.open(background) as image:
        image.verify()
    media_name = unique_name(payloads, "word/media/handout-background", suffix)
    payloads[media_name] = background.read_bytes()

    extension = suffix.lstrip(".")
    defaults = content_types.findall(qn(CT, "Default"))
    if not any(node.get("Extension", "").lower() == extension for node in defaults):
        node = etree.SubElement(content_types, qn(CT, "Default"))
        node.set("Extension", extension)
        node.set("ContentType", "image/png" if extension == "png" else "image/jpeg")

    rels_name = "word/_rels/document.xml.rels"
    relationships = etree.fromstring(payloads[rels_name])
    relationship_by_id = {node.get("Id"): node for node in relationships}
    new_header_name = None
    new_header_relationship = None
    headers_to_patch = set()

    settings = etree.fromstring(payloads["word/settings.xml"]) if "word/settings.xml" in payloads else None
    even_headers = settings is not None and bool(settings.xpath("./w:evenAndOddHeaders", namespaces=NS))

    for section in sections:
        required_types = ["default"]
        if section.find(qn(W, "titlePg")) is not None:
            required_types.append("first")
        if even_headers:
            required_types.append("even")
        for header_type in required_types:
            reference = section.find(f"./w:headerReference[@w:type='{header_type}']", namespaces=NS)
            if reference is not None:
                relationship = relationship_by_id.get(reference.get(qn(R, "id")))
                if relationship is not None:
                    headers_to_patch.add(resolve_target("word/document.xml", relationship.get("Target")))
                    continue
            if new_header_name is None:
                new_header_name = unique_name(payloads, "word/headerHandout", ".xml")
                new_header_relationship = new_relationship_id(relationships)
                relationship = etree.SubElement(relationships, qn(REL, "Relationship"))
                relationship.set("Id", new_header_relationship)
                relationship.set("Type", HEADER_REL)
                relationship.set("Target", posixpath.basename(new_header_name))
                override = etree.SubElement(content_types, qn(CT, "Override"))
                override.set("PartName", "/" + new_header_name)
                override.set("ContentType", HEADER_CONTENT_TYPE)
            reference = etree.Element(qn(W, "headerReference"))
            reference.set(qn(W, "type"), header_type)
            reference.set(qn(R, "id"), new_header_relationship)
            section.insert(0, reference)
            headers_to_patch.add(new_header_name)

    for header_name in sorted(headers_to_patch):
        if header_name not in payloads and header_name != new_header_name:
            raise ValueError(f"Header part not found: {header_name}")
        patch_header(payloads, header_name, media_name)
    payloads[rels_name] = serialize(relationships)
    for section in sections:
        reorder_children(section, [
            "headerReference", "footerReference", "footnotePr", "endnotePr", "type", "pgSz",
            "pgMar", "paperSrc", "pgBorders", "lnNumType", "pgNumType", "cols", "formProt",
            "vAlign", "noEndnote", "titlePg", "textDirection", "bidi", "rtlGutter", "docGrid",
            "printerSettings", "sectPrChange",
        ])
    return len(headers_to_patch)


def validate_structure(document):
    module_names = []
    example_count = 0
    practice_count = 0
    current_module = None
    last_example_title = ""
    for paragraph in document.xpath(".//w:body//w:p", namespaces=NS):
        level = heading_level(paragraph)
        text = paragraph_text(paragraph)
        if level == 1:
            module_names.append(text)
            current_module = text
        elif level == 2 and current_module == "经典例题":
            example_count += 1
            last_example_title = text
        elif level == 2 and current_module == "练习巩固":
            practice_count += 1
    if module_names != ["知识要点", "经典例题", "练习巩固"]:
        raise ValueError("DOCX module order is not 知识要点 → 经典例题 → 练习巩固: " + "、".join(module_names))
    if not example_count or not re.fullmatch(r"智者挑战·例题[1-9][0-9]*", last_example_title):
        raise ValueError("The last classic example is not named 智者挑战·例题N")
    if not practice_count:
        raise ValueError("No practice questions found")
    breaks = len(document.xpath(".//w:br[@w:type='page']", namespaces=NS))
    expected_breaks = 2 + (example_count - 1) // 2 + (practice_count - 1) // 2
    if breaks != expected_breaks:
        raise ValueError(f"Unexpected page-break count: {breaks}; expected {expected_breaks}")
    return example_count, practice_count, breaks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_background = Path(__file__).resolve().parent.parent / "assets" / "handout-background.jpg"
    parser.add_argument("input", type=Path, help="Normalized DOCX produced by Pandoc")
    parser.add_argument("output", type=Path)
    parser.add_argument("--background", type=Path, default=default_background,
                        help="JPG/PNG used as a full-page background (default: bundled background)")
    parser.add_argument("--margin-mm", type=float, default=18.0,
                        help="Top/bottom text margin in millimetres (default: 18; left/right: 20)")
    parser.add_argument("--force", action="store_true", help="Replace an existing output file")
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"DOCX not found: {args.input}")
    if not args.background.is_file():
        parser.error(f"Background image not found: {args.background}")
    if not 10 <= args.margin_mm <= 35:
        parser.error("--margin-mm must be between 10 and 35")
    if args.input.resolve() == args.output.resolve():
        parser.error("Input and output must be different files; preserve the normalized intermediate DOCX")
    if args.output.exists() and not args.force:
        parser.error(f"Output already exists: {args.output}; choose another name or use --force")

    with zipfile.ZipFile(args.input, "r") as archive:
        infos = archive.infolist()
        payloads = {info.filename: archive.read(info.filename) for info in infos}
    required = {"word/document.xml", "word/styles.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"}
    if not required.issubset(payloads):
        parser.error("DOCX is missing required document, style, relationship, or content-type parts")

    original_names = set(payloads)
    document = etree.fromstring(payloads["word/document.xml"])
    styles = etree.fromstring(payloads["word/styles.xml"])
    content_types = etree.fromstring(payloads["[Content_Types].xml"])
    example_count, practice_count, breaks = validate_structure(document)
    run_count = style_document(document, styles)
    sections = set_a4_sections(document, args.margin_mm)
    if not sections:
        parser.error("DOCX has no section properties")
    header_count = apply_background(payloads, document, sections, args.background, content_types)
    payloads["word/document.xml"] = serialize(document)
    payloads["word/styles.xml"] = serialize(styles)
    payloads["[Content_Types].xml"] = serialize(content_types)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary_handle = tempfile.NamedTemporaryFile(dir=args.output.parent, suffix=".docx", delete=False)
    temporary_path = Path(temporary_handle.name)
    temporary_handle.close()
    try:
        with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for info in infos:
                archive.writestr(info, payloads[info.filename])
            for name in sorted(set(payloads) - original_names):
                archive.writestr(name, payloads[name])
        with zipfile.ZipFile(temporary_path, "r") as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError(f"Corrupt DOCX member after formatting: {bad}")
            check_document = etree.fromstring(archive.read("word/document.xml"))
            validate_structure(check_document)
        os.replace(temporary_path, args.output)
    finally:
        temporary_path.unlink(missing_ok=True)

    print(f"Body font: Microsoft YaHei 12 pt; Latin font: Times New Roman 12 pt")
    print(f"Classic examples: {example_count}; practices: {practice_count}; page breaks: {breaks}")
    print(f"Full-page background applied to {header_count} header part(s); formatted runs: {run_count}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
