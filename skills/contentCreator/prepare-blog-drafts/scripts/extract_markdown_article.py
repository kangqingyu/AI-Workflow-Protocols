#!/usr/bin/env python3
"""提取 Markdown 文章的第一个一级标题和正文。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


class ChineseArgumentParser(argparse.ArgumentParser):
    def format_help(self) -> str:
        return super().format_help().replace("usage:", "用法：", 1)


def strip_frontmatter(text: str) -> str:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "".join(lines[index + 1 :]).lstrip("\n")
    return text


def extract(path: Path) -> dict[str, str | bool]:
    source = path.read_text(encoding="utf-8-sig")
    content = strip_frontmatter(source)
    match = re.search(r"(?m)^#\s+(.+?)\s*$", content)

    if match:
        title = match.group(1).strip()
        body = (content[: match.start()] + content[match.end() :]).lstrip("\r\n")
        used_filename = False
    else:
        title = path.stem
        body = content
        used_filename = True

    return {
        "title": title,
        "body": body.rstrip() + "\n",
        "full": content.rstrip() + "\n",
        "used_filename_as_title": used_filename,
    }


def main() -> None:
    parser = ChineseArgumentParser(
        description="提取 Markdown 文章的标题和正文",
        usage="%(prog)s [-h] [--field {title,body,full}] 文件路径",
        add_help=False,
    )
    parser._positionals.title = "位置参数"
    parser._optionals.title = "可选参数"
    parser.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")
    parser.add_argument("path", type=Path, metavar="文件路径", help="Markdown 文件路径")
    parser.add_argument(
        "--field",
        choices=("title", "body", "full"),
        help="仅输出指定字段：标题、正文或完整内容",
    )
    args = parser.parse_args()

    result = extract(args.path.expanduser().resolve())
    if args.field:
        print(result[args.field], end="")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
