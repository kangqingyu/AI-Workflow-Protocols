#!/usr/bin/env python3
"""检查自媒体视频素材包并输出确定性的 JSON 结果。"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any


VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".wmv", ".flv"
}
IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".heif", ".tif", ".tiff"
}
MARKDOWN_EXTENSIONS = {".md", ".markdown"}

EXCLUDED_DIRECTORY_TOKENS = {
    "草稿", "原始", "源文件", "raw", "draft", "source", "original", "backup", "archive"
}
FINAL_VIDEO_TOKENS = {"最终", "成片", "发布", "final", "export", "master"}
COVER_TOKENS = {"封面", "cover", "thumbnail", "poster"}
HORIZONTAL_TOKENS = {"横屏", "横版", "horizontal", "landscape", "16x9", "16-9"}
VERTICAL_TOKENS = {"竖屏", "竖版", "vertical", "portrait", "9x16", "9-16", "3x4", "3-4"}

SECTION_ALIASES = {
    "标题": "title",
    "题目": "title",
    "主题": "title",
    "title": "title",
    "简介": "introduction",
    "介绍": "introduction",
    "描述": "introduction",
    "文案": "introduction",
    "introduction": "introduction",
    "description": "introduction",
    "关键词": "keywords",
    "关键字": "keywords",
    "标签": "keywords",
    "话题": "keywords",
    "keywords": "keywords",
    "tags": "keywords",
}


def normalize(value: str) -> str:
    return re.sub(r"[\s_\-—:：/\\]+", "", value).casefold()


def has_token(value: str, tokens: set[str]) -> bool:
    normalized = normalize(value)
    return any(normalize(token) in normalized for token in tokens)


def excluded_reason(path: Path, root: Path) -> str | None:
    for part in path.relative_to(root).parts[:-1]:
        if has_token(part, EXCLUDED_DIRECTORY_TOKENS):
            return f"已排除目录：{part}"
    return None


def png_size(data: bytes) -> tuple[int, int] | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    return None


def gif_size(data: bytes) -> tuple[int, int] | None:
    if data[:6] in {b"GIF87a", b"GIF89a"} and len(data) >= 10:
        return struct.unpack("<HH", data[6:10])
    return None


def jpeg_size(path: Path) -> tuple[int, int] | None:
    with path.open("rb") as handle:
        if handle.read(2) != b"\xff\xd8":
            return None
        while True:
            byte = handle.read(1)
            if not byte:
                return None
            if byte != b"\xff":
                continue
            marker = handle.read(1)
            while marker == b"\xff":
                marker = handle.read(1)
            if not marker or marker in {b"\xd8", b"\xd9"}:
                continue
            length_bytes = handle.read(2)
            if len(length_bytes) != 2:
                return None
            length = struct.unpack(">H", length_bytes)[0]
            if marker[0] in {
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            }:
                payload = handle.read(5)
                if len(payload) != 5:
                    return None
                height, width = struct.unpack(">HH", payload[1:5])
                return width, height
            handle.seek(max(length - 2, 0), 1)


def sips_size(path: Path) -> tuple[int, int] | None:
    try:
        result = subprocess.run(
            ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    width = re.search(r"pixelWidth:\s*(\d+)", result.stdout)
    height = re.search(r"pixelHeight:\s*(\d+)", result.stdout)
    if width and height:
        return int(width.group(1)), int(height.group(1))
    return None


def image_size(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()[:32]
        size = png_size(data) or gif_size(data)
        if size:
            return size
        if path.suffix.casefold() in {".jpg", ".jpeg"}:
            return jpeg_size(path)
    except (OSError, ValueError, struct.error):
        return None
    return sips_size(path)


def orientation(width: int | None, height: int | None) -> str:
    if not width or not height:
        return "unknown"
    ratio = width / height
    if 0.95 <= ratio <= 1.05:
        return "square"
    return "horizontal" if ratio > 1 else "vertical"


def relative(path: Path, root: Path) -> str:
    return str(path.relative_to(root))


def video_score(path: Path, root: Path) -> int:
    score = 30 if path.parent == root else 0
    if has_token(path.stem, FINAL_VIDEO_TOKENS):
        score += 50
    if normalize(root.name) in normalize(path.stem):
        score += 15
    return score


def cover_score(path: Path, root: Path, image_orientation: str) -> int:
    score = 30 if path.parent == root else 0
    if has_token(path.stem, COVER_TOKENS):
        score += 40
    if image_orientation == "horizontal" and has_token(path.stem, HORIZONTAL_TOKENS):
        score += 30
    if image_orientation == "vertical" and has_token(path.stem, VERTICAL_TOKENS):
        score += 30
    return score


def metadata_score(path: Path, root: Path) -> int:
    score = 30 if path.parent == root else 0
    name = normalize(path.stem)
    if name in {"标题", "title", "metadata", "发布信息", "文案"}:
        score += 60
    return score


def choose(
    candidates: list[dict[str, Any]],
    minimum_score: int = 0,
    *,
    top_level_only: bool = False,
) -> str | None:
    eligible = [
        item for item in candidates
        if not item.get("excluded_reason")
        and (not top_level_only or item["is_top_level"])
    ]
    if not eligible:
        return None
    ranked = sorted(eligible, key=lambda item: (-item["score"], item["path"]))
    if len(ranked) == 1:
        return ranked[0]["absolute_path"]
    if ranked[0]["score"] >= minimum_score and ranked[0]["score"] - ranked[1]["score"] >= 25:
        return ranked[0]["absolute_path"]
    return None


def parse_markdown(path: Path | None) -> dict[str, Any]:
    result: dict[str, Any] = {"title": "", "introduction": "", "keywords": []}
    if path is None:
        return result
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8", errors="replace")

    sections: dict[str, list[str]] = {key: [] for key in result}
    current: str | None = None
    for line in text.splitlines():
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            key = SECTION_ALIASES.get(normalize(heading.group(1)))
            current = key
            continue
        if current:
            sections[current].append(line)

    result["title"] = "\n".join(sections["title"]).strip()
    result["introduction"] = "\n".join(sections["introduction"]).strip()
    keyword_text = "\n".join(sections["keywords"])
    keywords: list[str] = []
    for value in re.split(r"[,，、;；\n]+", keyword_text):
        cleaned = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)、]\s*)", "", value).strip()
        cleaned = cleaned.lstrip("#").strip()
        if cleaned and cleaned not in keywords:
            keywords.append(cleaned)
    result["keywords"] = keywords
    return result


def inspect(root: Path) -> dict[str, Any]:
    files = sorted(
        (path for path in root.rglob("*") if path.is_file() and not path.name.startswith(".")),
        key=lambda path: str(path).casefold(),
    )

    videos: list[dict[str, Any]] = []
    images: list[dict[str, Any]] = []
    markdown: list[dict[str, Any]] = []

    for path in files:
        suffix = path.suffix.casefold()
        reason = excluded_reason(path, root)
        base = {
            "path": relative(path, root),
            "absolute_path": str(path.resolve()),
            "size_bytes": path.stat().st_size,
            "is_top_level": path.parent == root,
            "excluded_reason": reason,
        }
        if suffix in VIDEO_EXTENSIONS:
            videos.append({**base, "score": video_score(path, root)})
        elif suffix in IMAGE_EXTENSIONS:
            dimensions = image_size(path)
            width, height = dimensions if dimensions else (None, None)
            image_orientation = orientation(width, height)
            images.append({
                **base,
                "width": width,
                "height": height,
                "orientation": image_orientation,
                "score": cover_score(path, root, image_orientation),
            })
        elif suffix in MARKDOWN_EXTENSIONS:
            markdown.append({**base, "score": metadata_score(path, root)})

    horizontal = [item for item in images if item["orientation"] == "horizontal"]
    vertical = [item for item in images if item["orientation"] == "vertical"]
    selected_video = choose(videos, minimum_score=30, top_level_only=True)
    selected_horizontal = choose(horizontal, minimum_score=40, top_level_only=True)
    selected_vertical = choose(vertical, minimum_score=40, top_level_only=True)
    selected_metadata = choose(markdown, minimum_score=30)
    metadata_path = Path(selected_metadata) if selected_metadata else None
    metadata = parse_markdown(metadata_path)

    needs_input: list[str] = []
    warnings: list[str] = []
    if not selected_video:
        needs_input.append("顶层最终成片缺失或无法明确选择，请从 candidates.video 中选择")
    if horizontal and not selected_horizontal:
        needs_input.append("顶层横屏封面缺失或无法明确选择，请从 candidates.horizontal_cover 中选择")
    if vertical and not selected_vertical:
        needs_input.append("顶层竖屏封面缺失或无法明确选择，请从 candidates.vertical_cover 中选择")
    if markdown and not selected_metadata:
        needs_input.append("请从 candidates.metadata 中选择元数据 Markdown 文件")
    if not horizontal:
        warnings.append("未找到横屏封面")
    if not vertical:
        warnings.append("未找到竖屏封面")
    if not selected_metadata:
        warnings.append("未选择元数据 Markdown 文件")
    else:
        for key in ("title", "introduction", "keywords"):
            if not metadata[key]:
                warnings.append(f"元数据章节为空：{key}")

    def public_candidates(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {key: value for key, value in item.items() if key != "absolute_path"}
            for item in sorted(values, key=lambda item: (-item["score"], item["path"]))
        ]

    return {
        "bundle_path": str(root.resolve()),
        "status": "needs_input" if needs_input else "ok",
        "selected": {
            "video": selected_video,
            "horizontal_cover": selected_horizontal,
            "vertical_cover": selected_vertical,
            "metadata_file": selected_metadata,
        },
        "metadata": metadata,
        "needs_input": needs_input,
        "warnings": warnings,
        "candidates": {
            "video": public_candidates(videos),
            "horizontal_cover": public_candidates(horizontal),
            "vertical_cover": public_candidates(vertical),
            "metadata": public_candidates(markdown),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="需要检查的素材包文件夹")
    parser.add_argument("--pretty", action="store_true", help="格式化输出 JSON")
    args = parser.parse_args()

    root = Path(args.folder).expanduser()
    if not root.exists() or not root.is_dir():
        json.dump(
            {"status": "error", "error": f"路径不是文件夹：{root}"},
            sys.stdout,
            ensure_ascii=False,
            indent=2 if args.pretty else None,
        )
        sys.stdout.write("\n")
        return 2

    result = inspect(root.resolve())
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
