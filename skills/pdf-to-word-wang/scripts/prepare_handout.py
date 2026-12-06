#!/usr/bin/env python3
"""Validate fixed-structure handout Markdown and insert deterministic page breaks."""

import argparse
import re
from pathlib import Path

PAGE_BREAK = '```{=openxml}\n<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n```'
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE_RE = re.compile(r"^[ \t]*(```+|~~~+)")
NUMBER_TEXT = r"0-9０-９零〇一二三四五六七八九十百千两"
EXAMPLE_RE = re.compile(rf"例题\s*([{NUMBER_TEXT}]+)")
CHALLENGE_RE = re.compile(rf"智者挑战\s*[·•・]?\s*例题\s*([{NUMBER_TEXT}]+)")
PRACTICE_RE = re.compile(rf"练习\s*([{NUMBER_TEXT}]+)")
DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
UNITS = {"十": 10, "百": 100, "千": 1000}


def parse_number(value):
    value = value.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    if value.isdigit():
        return int(value)
    total = 0
    number = 0
    for char in value:
        if char in DIGITS:
            number = DIGITS[char]
        elif char in UNITS:
            total += (number or 1) * UNITS[char]
            number = 0
        else:
            raise ValueError(f"Unsupported question number: {value}")
    result = total + number
    if result < 1:
        raise ValueError(f"Question numbers must be positive: {value}")
    return result


def chinese_number(number):
    if not 1 <= number <= 99:
        return str(number)
    digits = "零一二三四五六七八九"
    if number < 10:
        return digits[number]
    tens, ones = divmod(number, 10)
    prefix = "十" if tens == 1 else digits[tens] + "十"
    return prefix + (digits[ones] if ones else "")


def find_headings(lines):
    headings = []
    fence = None
    for index, line in enumerate(lines):
        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)[0] * 3
            if fence is None:
                fence = marker
            elif fence_match.group(1).startswith(fence):
                fence = None
            continue
        if fence is not None:
            continue
        match = HEADING_RE.match(line)
        if match:
            headings.append((index, len(match.group(1)), match.group(2).strip()))
    return headings


def non_empty(lines):
    return any(line.strip() for line in lines)


def parse_items(lines, headings, start, end, kind):
    items = [item for item in headings if start < item[0] < end and item[1] == 2]
    if not items:
        raise ValueError(f"{kind}模块必须至少包含一道题，并使用二级标题")
    first_heading = items[0][0]
    if non_empty(lines[start + 1:first_heading]):
        raise ValueError(f"{kind}模块的一级标题后不能直接放置正文，请先写题目二级标题")
    parsed = []
    for position, item in enumerate(items):
        line_index, _, title = item
        item_end = items[position + 1][0] if position + 1 < len(items) else end
        if not non_empty(lines[line_index + 1:item_end]):
            raise ValueError(f"题目“{title}”没有正文")
        parsed.append({"index": line_index, "title": title, "end": item_end})
    return parsed


def validate_and_renumber(items, kind):
    replacements = {}
    for position, item in enumerate(items):
        expected = position + 1
        title = item["title"]
        if kind == "经典例题":
            is_last = position == len(items) - 1
            challenge = CHALLENGE_RE.fullmatch(title)
            if is_last:
                if not challenge:
                    raise ValueError("经典例题的最后一道题必须命名为“智者挑战·例题N”")
                number = parse_number(challenge.group(1))
                normalized = f"## 智者挑战·例题{number}"
            else:
                if challenge or "智者挑战" in title:
                    raise ValueError("只有经典例题的最后一道题可以使用“智者挑战”")
                match = EXAMPLE_RE.fullmatch(title)
                if not match:
                    raise ValueError(f"无法识别例题标题“{title}”，应写成“例题一”或“例题1”")
                number = parse_number(match.group(1))
                normalized = f"## 例题{chinese_number(number)}"
        else:
            match = PRACTICE_RE.fullmatch(title)
            if not match:
                raise ValueError(f"无法识别练习标题“{title}”，应写成“练习一”或“练习1”")
            number = parse_number(match.group(1))
            normalized = f"## 练习{chinese_number(number)}"
        if number != expected:
            raise ValueError(f"{kind}题号不连续：第 {expected} 道题写成了 {number}")
        replacements[item["index"]] = normalized
    return replacements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Reviewed Markdown arranged into the three handout modules")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="Replace an existing output file")
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Markdown not found: {args.input}")
    if args.output.exists() and not args.force:
        parser.error(f"Output already exists: {args.output}; choose another name or use --force")
    if args.input.resolve() == args.output.resolve():
        parser.error("Input and output must be different files")

    text = args.input.read_text(encoding="utf-8")
    if 'w:type="page"' in text or "\\newpage" in text:
        parser.error("Remove existing manual page breaks before preparing the handout")
    if "data:image" in text:
        parser.error("Residual data:image URI found; localize images before preparing the handout")
    odd_math = [number for number, line in enumerate(text.splitlines(), 1)
                if len(re.findall(r"(?<!\\)\$", line)) % 2]
    if odd_math:
        parser.error("Lines with an odd number of unescaped dollar signs: " + ", ".join(map(str, odd_math[:20])))

    lines = text.splitlines()
    headings = find_headings(lines)
    top = [item for item in headings if item[1] == 1]
    expected_titles = ["知识要点", "经典例题", "练习巩固"]
    if [item[2] for item in top] != expected_titles:
        found = "、".join(item[2] for item in top) or "（无）"
        parser.error(f"一级标题必须且只能依次为“知识要点、经典例题、练习巩固”；当前为：{found}")
    if non_empty(lines[:top[0][0]]):
        parser.error("知识要点之前不要放置标题或正文")

    boundaries = [top[0][0], top[1][0], top[2][0], len(lines)]
    if not non_empty(lines[boundaries[0] + 1:boundaries[1]]):
        parser.error("知识要点模块不能为空")
    knowledge_subheads = [item for item in headings if boundaries[0] < item[0] < boundaries[1] and item[1] == 2]
    if knowledge_subheads:
        parser.error("知识要点请使用条目或加粗小标题，不要使用二级题目编号标题")

    examples = parse_items(lines, headings, boundaries[1], boundaries[2], "经典例题")
    practices = parse_items(lines, headings, boundaries[2], boundaries[3], "练习巩固")
    replacements = {top[index][0]: f"# {title}" for index, title in enumerate(expected_titles)}
    replacements.update(validate_and_renumber(examples, "经典例题"))
    replacements.update(validate_and_renumber(practices, "练习巩固"))

    break_before = {top[1][0], top[2][0]}
    break_before.update(item["index"] for position, item in enumerate(examples) if position >= 2 and position % 2 == 0)
    break_before.update(item["index"] for position, item in enumerate(practices) if position >= 2 and position % 2 == 0)
    output_lines = []
    for index, line in enumerate(lines):
        if index in break_before:
            output_lines.extend(["", PAGE_BREAK, ""])
        output_lines.append(replacements.get(index, line))
    output = "\n".join(output_lines)
    output = re.sub(r"[ \t]+$", "", output, flags=re.MULTILINE)
    output = re.sub(r"\n{4,}", "\n\n\n", output).strip() + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    print(f"知识要点：1 页目标（仍须渲染检查是否溢出）")
    print(f"经典例题：{len(examples)} 道；练习巩固：{len(practices)} 道")
    print(f"已插入分页符：{len(break_before)} 个（例题、练习均每页最多 2 道）")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
