#!/usr/bin/env python3
"""
Cross-App Pure Device Framing, Multi-Style Studio Backdrop & App Store Connect Normalizer.

Architecture:
1. Renders a pixel-accurate transparent RGBA hardware bezel using Koubou 0.21.0's official
   Apple device frames (iPhone Duo outer/inner in Night Sky / Star White, iPhone 6.9",
   iPad Pro 13") — cached once per raw screenshot so multi-style rendering is blazing fast.
   Falls back cleanly to a zero-dependency Pillow vector bezel if Koubou isn't installed.
2. Composites the official hardware frame onto a clean, text-free studio backdrop preset
   (smooth linear gradient + subtle ambient radial glow + realistic soft drop shadow)
   at exact App Store Connect official pixel dimensions (auto-detects portrait & landscape).
3. Guarantees every output PNG/JPEG is opaque RGB (zero Alpha channel) and writes both:
   - `<outputDir>/framed/<backdrop>/<locale>/<slot>/<shot_id>.png`
   - `<outputDir>/upload/<deviceType>/<locale>/<prefix_shot_id>.png`

Usage:
    python3 frame_and_normalize.py --config screenshots-release.json --repo-root . --backdrop midnight-aura
    python3 frame_and_normalize.py --config screenshots-release.json --repo-root . --compare-backdrops midnight-aura,studio-light,warm-paper
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

IMAGE_EXTS = {".png", ".jpg", ".jpeg"}

# Exact Koubou 0.21.0 frame names verified via `kou list-frames`
KOUBOU_FRAME_MAP: dict[tuple[str, str, str], str] = {
    # iPhone Duo Outer
    ("iphone-duo-outer", "night-sky", "portrait"): "iPhone Duo - Night Sky - Outer Closed Portrait",
    ("iphone-duo-outer", "night-sky", "landscape"): "iPhone Duo - Night Sky - Outer Closed Landscape",
    ("iphone-duo-outer", "star-white", "portrait"): "iPhone Duo - Star White - Outer Closed Portrait",
    ("iphone-duo-outer", "star-white", "landscape"): "iPhone Duo - Star White - Outer Closed Landscape",
    # iPhone Duo Inner
    ("iphone-duo-inner", "night-sky", "portrait"): "iPhone Duo - Night Sky - Inner Open Portrait",
    ("iphone-duo-inner", "night-sky", "landscape"): "iPhone Duo - Night Sky - Inner Open Landscape",
    ("iphone-duo-inner", "star-white", "portrait"): "iPhone Duo - Star White - Inner Open Portrait",
    ("iphone-duo-inner", "star-white", "landscape"): "iPhone Duo - Star White - Inner Open Landscape",
    # iPhone 6.9" (17 Pro Max / 18 Pro Max 1320x2868 class)
    ("iphone-17-pro-max", "silver", "portrait"): "iPhone 17 Pro Max - Silver - Portrait",
    ("iphone-17-pro-max", "silver", "landscape"): "iPhone 17 Pro Max - Silver - Landscape",
    ("iphone-17-pro-max", "deep-blue", "portrait"): "iPhone 17 Pro Max - Deep Blue - Portrait",
    ("iphone-17-pro-max", "deep-blue", "landscape"): "iPhone 17 Pro Max - Deep Blue - Landscape",
    ("iphone-17-pro-max", "cosmic-orange", "portrait"): "iPhone 17 Pro Max - Cosmic Orange - Portrait",
    ("iphone-17-pro-max", "cosmic-orange", "landscape"): "iPhone 17 Pro Max - Cosmic Orange - Landscape",
    # iPad Pro 13"
    ("ipad-pro-13", "silver", "portrait"): "iPad Pro 13 - M4 - Silver - Portrait",
    ("ipad-pro-13", "silver", "landscape"): "iPad Pro 13 - M4 - Silver - Landscape",
    ("ipad-pro-13", "space-gray", "portrait"): "iPad Pro 13 - M4 - Space Gray - Portrait",
    ("ipad-pro-13", "space-gray", "landscape"): "iPad Pro 13 - M4 - Space Gray - Landscape",
    # iPhone 6.3" (optional)
    ("iphone-17-pro", "silver", "portrait"): "iPhone 17 Pro - Silver - Portrait",
    ("iphone-17-pro", "silver", "landscape"): "iPhone 17 Pro - Silver - Landscape",
    ("iphone-17-pro", "deep-blue", "portrait"): "iPhone 17 Pro - Deep Blue - Portrait",
    ("iphone-17-pro", "deep-blue", "landscape"): "iPhone 17 Pro - Deep Blue - Landscape",
    ("iphone-17-pro", "cosmic-orange", "portrait"): "iPhone 17 Pro - Cosmic Orange - Portrait",
    ("iphone-17-pro", "cosmic-orange", "landscape"): "iPhone 17 Pro - Cosmic Orange - Landscape",
    # iPad Pro 11" (optional)
    ("ipad-pro-11", "silver", "portrait"): "iPad Pro 11 - M4 - Silver - Portrait",
    ("ipad-pro-11", "silver", "landscape"): "iPad Pro 11 - M4 - Silver - Landscape",
    ("ipad-pro-11", "space-gray", "portrait"): "iPad Pro 11 - M4 - Space Gray - Portrait",
    ("ipad-pro-11", "space-gray", "landscape"): "iPad Pro 11 - M4 - Space Gray - Landscape",
}

# Pure aesthetic studio backdrop presets (zero marketing text)
BACKDROP_PRESETS: dict[str, dict[str, Any]] = {
    "midnight-aura": {
        "top_rgb": (10, 15, 30),
        "bottom_rgb": (18, 28, 52),
        "glow_rgb": (56, 98, 188),
        "glow_strength": 0.28,
        "scale": 0.87,
        "shadow_alpha": 150,
    },
    "studio-light": {
        "top_rgb": (248, 249, 251),
        "bottom_rgb": (229, 232, 238),
        "glow_rgb": (255, 255, 255),
        "glow_strength": 0.45,
        "scale": 0.87,
        "shadow_alpha": 82,
    },
    "warm-paper": {
        "top_rgb": (252, 248, 241),
        "bottom_rgb": (236, 227, 212),
        "glow_rgb": (255, 246, 228),
        "glow_strength": 0.40,
        "scale": 0.87,
        "shadow_alpha": 78,
    },
    "aurora-indigo": {
        "top_rgb": (14, 18, 42),
        "bottom_rgb": (12, 42, 58),
        "glow_rgb": (104, 82, 212),
        "glow_strength": 0.30,
        "scale": 0.87,
        "shadow_alpha": 155,
    },
    "obsidian": {
        "top_rgb": (11, 13, 18),
        "bottom_rgb": (11, 13, 18),
        "glow_rgb": (30, 38, 55),
        "glow_strength": 0.14,
        "scale": 0.89,
        "shadow_alpha": 140,
    },
    "pure-white": {
        "top_rgb": (255, 255, 255),
        "bottom_rgb": (255, 255, 255),
        "glow_rgb": (255, 255, 255),
        "glow_strength": 0.0,
        "scale": 0.89,
        "shadow_alpha": 72,
    },
    "none": {
        "top_rgb": (255, 255, 255),
        "bottom_rgb": (255, 255, 255),
        "glow_rgb": (255, 255, 255),
        "glow_strength": 0.0,
        "scale": 0.985,
        "shadow_alpha": 0,
    },
}


def parse_hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_color}")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def resolve_backdrop(name: str, scale_override: float | None = None) -> dict[str, Any]:
    if name.startswith("solid:"):
        rgb = parse_hex_rgb(name.split(":", 1)[1])
        luma = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        return {
            "top_rgb": rgb,
            "bottom_rgb": rgb,
            "glow_rgb": rgb,
            "glow_strength": 0.0,
            "scale": scale_override if scale_override is not None else 0.89,
            "shadow_alpha": 78 if luma > 128 else 145,
        }
    if name not in BACKDROP_PRESETS:
        valid = ", ".join(sorted(BACKDROP_PRESETS.keys()))
        raise ValueError(f"Unknown backdrop '{name}'. Choose one of: {valid}, or solid:#RRGGBB")
    preset = dict(BACKDROP_PRESETS[name])
    if scale_override is not None:
        preset["scale"] = scale_override
    return preset


def find_koubou_python() -> Path | None:
    """Locate the Python interpreter that has koubou 0.21.0 installed."""
    candidates: list[Path] = [
        Path.home() / ".local" / "share" / "koubou-venv" / "bin" / "python",
    ]
    kou_bin = shutil.which("kou")
    if kou_bin:
        resolved_kou = Path(kou_bin).resolve()
        candidates.insert(0, resolved_kou.parent / "python")
        candidates.insert(1, resolved_kou.parent / "python3")
    candidates.append(Path(sys.executable))

    seen: set[Path] = set()
    for py in candidates:
        if not py.exists() or py in seen:
            continue
        seen.add(py)
        res = subprocess.run(
            [str(py), "-c", "import koubou; from koubou.frame_manager import resolve_frames_path; assert resolve_frames_path()"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if res.returncode == 0:
            return py
    return None


def render_koubou_transparent_bezel(
    koubou_python: Path,
    raw_path: Path,
    frame_name: str,
    dest_rgba_png: Path,
) -> bool:
    """Render official Apple titanium hardware frame around raw_path with transparent alpha background."""
    helper_code = """
import sys
from koubou.generator import ScreenshotGenerator
raw_path, frame_name, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
gen = ScreenshotGenerator()
img = gen._prerender_framed_asset(raw_path, frame_name)
img.save(out_path, "PNG")
"""
    res = subprocess.run(
        [str(koubou_python), "-c", helper_code, str(raw_path.resolve()), frame_name, str(dest_rgba_png)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if res.returncode != 0 or not dest_rgba_png.exists():
        print(f"    [warn] Koubou bezel render failed for '{frame_name}': {(res.stderr or res.stdout).strip()[:300]}", file=sys.stderr)
        return False
    return True


def render_pillow_transparent_bezel(raw_path: Path, frame_color: str) -> Image.Image:
    """Zero-dependency vector device bezel returning transparent RGBA."""
    is_light = any(k in frame_color.lower() for k in ("white", "silver", "star", "gold"))
    bezel_rgb = (232, 235, 240, 255) if is_light else (24, 27, 34, 255)
    rim_rgb = (255, 255, 255, 210) if is_light else (92, 100, 118, 190)

    with Image.open(raw_path) as src:
        screen = src.convert("RGBA")

    sw, sh = screen.size
    bezel = max(24, int(min(sw, sh) * 0.032))
    fw, fh = sw + 2 * bezel, sh + 2 * bezel
    outer_r = max(48, int(min(sw, sh) * 0.095))
    inner_r = max(28, outer_r - bezel)

    shell = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(shell)
    draw.rounded_rectangle([0, 0, fw - 1, fh - 1], radius=outer_r, fill=bezel_rgb, outline=rim_rgb, width=4)

    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw - 1, sh - 1], radius=inner_r, fill=255)
    shell.paste(screen, (bezel, bezel), mask)
    return shell


def make_studio_backdrop(size: tuple[int, int], preset: dict[str, Any]) -> Image.Image:
    """Generate a smooth diagonal linear gradient + subtle radial studio spotlight at target size."""
    tw, th = size
    # Render at 1/4 resolution for instant smooth gradients, then upscale with BICUBIC
    gw = max(64, tw // 4)
    gh = max(64, th // 4)

    tr, tg, tb = preset["top_rgb"]
    br, bg, bb = preset["bottom_rgb"]
    gr, gg, gb = preset["glow_rgb"]
    glow_strength = float(preset["glow_strength"])

    grad = Image.new("RGB", (gw, gh))
    px = grad.load()
    cx = gw * 0.50
    cy = gh * 0.34
    max_r = math.hypot(gw * 0.72, gh * 0.62)

    for y in range(gh):
        yf = y / max(1, gh - 1)
        for x in range(gw):
            xf = x / max(1, gw - 1)
            t = 0.25 * xf + 0.75 * yf
            r = tr + (br - tr) * t
            g = tg + (bg - tg) * t
            b = tb + (bb - tb) * t

            if glow_strength > 0.0:
                d = math.hypot(x - cx, y - cy) / max_r
                if d < 1.0:
                    w = ((1.0 - d) ** 2.2) * glow_strength
                    r = r + (gr - r) * w
                    g = g + (gg - g) * w
                    b = b + (gb - b) * w

            px[x, y] = (
                max(0, min(255, int(round(r)))),
                max(0, min(255, int(round(g)))),
                max(0, min(255, int(round(b)))),
            )

    return grad.resize((tw, th), Image.Resampling.BICUBIC)


def composite_framed_on_backdrop(
    bezel_rgba: Image.Image,
    out_size: tuple[int, int],
    preset: dict[str, Any],
    dest_path: Path,
    output_format: str = "png",
    jpeg_quality: int = 95,
) -> None:
    """Composite transparent RGBA framed hardware onto exact App Store Connect studio canvas (opaque RGB)."""
    tw, th = out_size
    scale = float(preset["scale"])
    shadow_alpha = int(preset["shadow_alpha"])

    # Trim any transparent outer padding on the bezel asset so visual scale is exact & centered
    bbox = bezel_rgba.getbbox()
    if bbox:
        bezel_rgba = bezel_rgba.crop(bbox)

    max_w = int(round(tw * scale))
    max_h = int(round(th * scale))
    ratio = min(max_w / bezel_rgba.width, max_h / bezel_rgba.height)
    nw = max(1, int(round(bezel_rgba.width * ratio)))
    nh = max(1, int(round(bezel_rgba.height * ratio)))
    framed_resized = bezel_rgba.resize((nw, nh), Image.Resampling.LANCZOS)

    x0 = (tw - nw) // 2
    y0 = (th - nh) // 2

    canvas = make_studio_backdrop(out_size, preset).convert("RGBA")

    # Soft diffused studio drop shadow derived directly from the bezel silhouette
    if shadow_alpha > 0:
        alpha_mask = framed_resized.split()[3]
        shadow_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        shadow_sil = Image.new("RGBA", (nw, nh), (0, 0, 0, shadow_alpha))
        y_shift = max(12, int(th * 0.012))
        blur_r = max(24, int(min(tw, th) * 0.024))
        shadow_layer.paste(shadow_sil, (x0, min(th - nh, y0 + y_shift)), alpha_mask)
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=blur_r))
        canvas = Image.alpha_composite(canvas, shadow_layer)

    fg_layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    fg_layer.paste(framed_resized, (x0, y0), framed_resized)
    final_rgb = Image.alpha_composite(canvas, fg_layer).convert("RGB")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if output_format.lower() in ("jpg", "jpeg"):
        final_rgb.save(dest_path, format="JPEG", quality=jpeg_quality, subsampling=0)
    else:
        final_rgb.save(dest_path, format="PNG", optimize=True)


def orientation_of(img_path: Path) -> str:
    with Image.open(img_path) as im:
        w, h = im.size
    return "landscape" if w > h else "portrait"


def target_dimensions(slot_cfg: dict[str, Any], orientation: str) -> tuple[int, int]:
    tw, th = slot_cfg["targetSize"]
    if orientation == "landscape" and tw < th:
        return th, tw
    if orientation == "portrait" and tw > th:
        return th, tw
    return tw, th


def parse_kv_overrides(raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for pair in raw.split(","):
        pair = pair.strip()
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def sanitize_style_dirname(backdrop_name: str) -> str:
    return backdrop_name.replace(":", "_").replace("#", "")


def main() -> int:
    parser = argparse.ArgumentParser(description="Frame raw screenshots into official Apple device bezels with multi-style studio backdrops.")
    parser.add_argument("--config", required=True, help="Path to screenshots-release.json")
    parser.add_argument("--repo-root", default=".", help="Repository root for resolving outputDir")
    parser.add_argument("--backdrop", default="", help="Backdrop preset (midnight-aura, studio-light, warm-paper, aurora-indigo, obsidian, pure-white, solid:#RRGGBB, none)")
    parser.add_argument("--compare-backdrops", default="", help="Comma-separated list of backdrops to render side-by-side (first populates upload/ unless --no-upload-sync)")
    parser.add_argument("--scale", type=float, default=None, help="Override device scale factor on canvas (e.g. 0.84 - 0.98)")
    parser.add_argument("--frame-color-override", default="", help="Comma-separated slot=color overrides (e.g. iphone-duo-outer=star-white,iphone-duo-inner=star-white)")
    parser.add_argument("--locales", default="", help="Comma-separated locale subset")
    parser.add_argument("--slots", default="", help="Comma-separated slot subset")
    parser.add_argument("--clean-upload", action="store_true", help="Clean existing upload/ files for processed deviceTypes before copying")
    parser.add_argument("--no-upload-sync", action="store_true", help="Only write framed/<style>/ without updating upload/")
    args = parser.parse_args()

    config = json.loads(Path(args.config).resolve().read_text(encoding="utf-8"))
    repo_root = Path(args.repo_root).resolve()
    output_dir = (repo_root / config.get("outputDir", "artifacts/appstore-screenshots")).resolve()
    raw_root = output_dir / "raw"
    framed_root = output_dir / "framed"
    upload_root = output_dir / "upload"

    if not raw_root.exists():
        print(f"[error] Raw screenshots directory not found: {raw_root}", file=sys.stderr)
        print("Capture raw screenshots first via capture_simulators.py or place PNGs under raw/<locale>/<slot>/.", file=sys.stderr)
        return 1

    default_style = config.get("defaultStyle", {})
    default_backdrop = default_style.get("backdrop", "midnight-aura")
    output_format = default_style.get("outputFormat", "png").lower()
    jpeg_quality = int(default_style.get("jpegQuality", 95))
    ext = ".jpg" if output_format in ("jpg", "jpeg") else ".png"

    if args.compare_backdrops:
        backdrops = [b.strip() for b in args.compare_backdrops.split(",") if b.strip()]
    else:
        backdrops = [args.backdrop.strip() or default_backdrop]

    color_overrides = parse_kv_overrides(args.frame_color_override)
    filter_locales = {x.strip() for x in args.locales.split(",") if x.strip()}
    filter_slots = {x.strip() for x in args.slots.split(",") if x.strip()}

    koubou_python = find_koubou_python()
    if koubou_python:
        print(f"[engine] Using Koubou 0.21.0 official Apple device frames ({koubou_python})")
    else:
        print("[warn] Koubou 0.21.0 frames not found — using built-in Pillow vector bezel renderer.", file=sys.stderr)

    primary_backdrop = backdrops[0]
    cleaned_upload_dirs: set[Path] = set()
    total_rendered = 0

    # Cache transparent hardware bezel renders across multiple backdrop comparisons
    with tempfile.TemporaryDirectory(prefix="appstore-bezel-cache-") as cache_tmp:
        cache_dir = Path(cache_tmp)
        bezel_cache: dict[tuple[Path, str, str], tuple[Path | None, str]] = {}

        for backdrop_name in backdrops:
            preset = resolve_backdrop(backdrop_name, scale_override=args.scale)
            style_dir_name = sanitize_style_dirname(backdrop_name)
            sync_to_upload = (not args.no_upload_sync) and (backdrop_name == primary_backdrop)
            print(f"\n=== Style: {backdrop_name} (scale={preset['scale']}, sync_upload={sync_to_upload}) ===")

            for locale_dir in sorted(p for p in raw_root.iterdir() if p.is_dir() and not p.name.startswith(".")):
                locale = locale_dir.name
                if filter_locales and locale not in filter_locales:
                    continue

                for slot_dir in sorted(p for p in locale_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
                    slot_key = slot_dir.name
                    if filter_slots and slot_key not in filter_slots:
                        continue
                    if slot_key not in config.get("slots", {}):
                        print(f"  [skip] Unknown slot '{slot_key}' (not defined in config.slots)")
                        continue

                    slot_cfg = config["slots"][slot_key]
                    if not slot_cfg.get("enabled", True):
                        continue

                    frame_device = slot_cfg["frameDevice"]
                    frame_color = color_overrides.get(slot_key, slot_cfg["frameColor"])
                    device_type = slot_cfg["deviceType"]
                    prefix = slot_cfg.get("filenamePrefix", "").strip()

                    raw_images = sorted(
                        p for p in slot_dir.iterdir()
                        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
                    )
                    if not raw_images:
                        continue

                    upload_target_dir = upload_root / device_type / locale
                    if sync_to_upload and args.clean_upload and upload_target_dir not in cleaned_upload_dirs:
                        if upload_target_dir.exists():
                            shutil.rmtree(upload_target_dir)
                        cleaned_upload_dirs.add(upload_target_dir)

                    for raw_img in raw_images:
                        orient = orientation_of(raw_img)
                        out_size = target_dimensions(slot_cfg, orient)
                        framed_dest = framed_root / style_dir_name / locale / slot_key / f"{raw_img.stem}{ext}"
                        koubou_frame = KOUBOU_FRAME_MAP.get((frame_device, frame_color, orient))

                        cache_key = (raw_img, frame_device, frame_color)
                        if cache_key not in bezel_cache:
                            cached_png = cache_dir / f"{len(bezel_cache):04d}_{raw_img.stem}.png"
                            if koubou_python and koubou_frame and render_koubou_transparent_bezel(
                                koubou_python, raw_img, koubou_frame, cached_png
                            ):
                                bezel_cache[cache_key] = (cached_png, "koubou")
                            else:
                                bezel_cache[cache_key] = (None, "pillow-fallback")

                        cached_bezel_path, engine = bezel_cache[cache_key]
                        if cached_bezel_path is not None:
                            with Image.open(cached_bezel_path) as bz:
                                bezel_rgba = bz.convert("RGBA")
                        else:
                            bezel_rgba = render_pillow_transparent_bezel(raw_img, frame_color)

                        composite_framed_on_backdrop(
                            bezel_rgba=bezel_rgba,
                            out_size=out_size,
                            preset=preset,
                            dest_path=framed_dest,
                            output_format=output_format,
                            jpeg_quality=jpeg_quality,
                        )

                        print(f"  [ok] {locale}/{slot_key}/{raw_img.name} -> {out_size[0]}x{out_size[1]} RGB ({engine}, {frame_color})")
                        total_rendered += 1

                        if sync_to_upload:
                            upload_target_dir.mkdir(parents=True, exist_ok=True)
                            upload_name = f"{prefix}_{raw_img.stem}{ext}" if prefix else f"{raw_img.stem}{ext}"
                            shutil.copy2(framed_dest, upload_target_dir / upload_name)

    print(f"\nDone: rendered {total_rendered} framed screenshot(s).")
    print(f"  - Styled outputs : {framed_root}")
    if not args.no_upload_sync:
        print(f"  - Upload ready   : {upload_root} (synced from style '{primary_backdrop}')")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
