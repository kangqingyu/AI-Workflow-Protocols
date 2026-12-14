#!/usr/bin/env python3
"""
Cross-App App Store Connect Screenshot Preflight Validator & Dual-Mode Uploader.

Dual Mode:
1. Always runs local Pillow gate (exact official dimensions, zero alpha channel, 1..10 count,
   no duplicate pixel hashes) + `asc screenshots validate` on every deviceType x locale directory.
2. Checks `asc auth status`:
   - If authenticated AND appId + version are provided:
       * Default: runs safe `--dry-run` preview (zero remote mutations).
       * With `--execute`: uploads via `asc screenshots upload` (using `--skip-existing` or
         `--replace --confirm`).
   - If NOT authenticated (or `--local-only` passed):
       * Gracefully degrades and emits a complete drag-and-drop checklist with exact folder paths.

Usage:
    python3 validate_and_upload.py --config screenshots-release.json --repo-root .
    python3 validate_and_upload.py --config screenshots-release.json --repo-root . --execute --replace --confirm
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg"}

# Verified against `asc 7.18.0` (`asc screenshots sizes --all`)
OFFICIAL_DIMENSIONS: dict[str, set[tuple[int, int]]] = {
    "IPHONE_DUO": {(1398, 2034), (2034, 1398), (2007, 2853), (2853, 2007)},
    "IPHONE_69": {(1260, 2736), (1290, 2796), (1320, 2868), (2736, 1260), (2796, 1290), (2868, 1320)},
    "IPHONE_67": {(1260, 2736), (1290, 2796), (1320, 2868), (2736, 1260), (2796, 1290), (2868, 1320)},
    "IPHONE_65": {(1242, 2688), (1284, 2778), (2688, 1242), (2778, 1284)},
    "IPHONE_61": {(1179, 2556), (1206, 2622), (2556, 1179), (2622, 1206)},
    "IPAD_PRO_3GEN_129": {(2048, 2732), (2064, 2752), (2732, 2048), (2752, 2064)},
    "IPAD_PRO_3GEN_11": {
        (1488, 2266), (1640, 2360), (1668, 2388), (1668, 2420),
        (2266, 1488), (2360, 1640), (2388, 1668), (2420, 1668),
    },
}


def run_asc(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["DO_NOT_TRACK"] = "1"
    return subprocess.run(
        ["asc", *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )


def local_validate_dir(directory: Path, device_type: str) -> tuple[bool, list[str], list[dict[str, Any]]]:
    errors: list[str] = []
    files_info: list[dict[str, Any]] = []
    allowed = OFFICIAL_DIMENSIONS.get(device_type)

    images = sorted(
        p for p in directory.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXTS
    )
    if not images:
        return False, ["Directory contains no PNG/JPEG images"], []
    if len(images) > 10:
        errors.append(f"Too many screenshots ({len(images)} > 10 limit per set)")

    seen_hashes: dict[str, str] = {}
    for img_path in images:
        try:
            with Image.open(img_path) as im:
                w, h = im.size
                mode = im.mode
                has_alpha = "A" in mode or (mode == "P" and "transparency" in im.info)
                pixel_hash = hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()
        except Exception as exc:
            errors.append(f"{img_path.name}: unreadable image ({exc})")
            continue

        if has_alpha:
            errors.append(f"{img_path.name}: contains alpha/transparency (mode={mode}); App Store Connect requires opaque RGB")
        if allowed and (w, h) not in allowed:
            errors.append(f"{img_path.name}: invalid size {w}x{h} for {device_type}")
        if pixel_hash in seen_hashes:
            errors.append(f"{img_path.name}: duplicate pixel content matching {seen_hashes[pixel_hash]}")
        else:
            seen_hashes[pixel_hash] = img_path.name

        files_info.append({"file": img_path.name, "size": f"{w}x{h}", "mode": mode})

    return len(errors) == 0, errors, files_info


def asc_validate_dir(directory: Path, device_type: str) -> tuple[bool, str]:
    if not shutil.which("asc"):
        return True, "asc CLI not installed; skipped asc validate (local Pillow checks passed)"
    res = run_asc(["screenshots", "validate", "--path", str(directory), "--device-type", device_type, "--output", "json"])
    if res.returncode == 0:
        return True, "asc validate PASS"
    detail = (res.stderr or res.stdout).strip()
    return False, f"asc validate FAIL: {detail}"


def check_asc_auth() -> tuple[bool, str]:
    if not shutil.which("asc"):
        return False, "asc CLI not found in PATH (install via `brew install asc`)"
    res = run_asc(["auth", "status", "--output", "json"])
    if res.returncode != 0:
        return False, (res.stderr or res.stdout).strip() or "Not authenticated"
    try:
        payload = json.loads(res.stdout)
        creds = payload.get("credentials") or []
        env_ok = bool(payload.get("environmentCredentialsComplete"))
        if creds or env_ok:
            label = creds[0].get("name") if creds and isinstance(creds[0], dict) else "env"
            return True, f"Authenticated ({label})"
        return False, "No ASC API Key credentials in Keychain or environment"
    except Exception:
        out = res.stdout.strip()
        if "not authenticated" in out.lower() or "no credentials" in out.lower():
            return False, out
        return False, out or "Unable to parse asc auth status"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and upload App Store screenshots.")
    parser.add_argument("--config", required=True, help="Path to screenshots-release.json")
    parser.add_argument("--repo-root", default=".", help="Repository root for resolving outputDir")
    parser.add_argument("--upload-dir", default="", help="Override upload root directory (default: <outputDir>/upload)")
    parser.add_argument("--app-id", default="", help="Override numeric App Store Connect App ID")
    parser.add_argument("--version", default="", help="Override App Store version string (e.g. 1.0.2)")
    parser.add_argument("--device-types", default="", help="Comma-separated deviceType subset (e.g. IPHONE_DUO,IPHONE_69)")
    parser.add_argument("--locales", default="", help="Comma-separated locale subset (e.g. zh-Hans,en-US)")
    parser.add_argument("--local-only", action="store_true", help="Skip ASC upload and only validate + print drag-and-drop guide")
    parser.add_argument("--execute", action="store_true", help="Actually execute upload (default is --dry-run preview)")
    parser.add_argument("--replace", action="store_true", help="Use --replace to sync remote set with local files")
    parser.add_argument("--confirm", action="store_true", help="Confirm deletions when using --execute --replace")
    parser.add_argument("--skip-existing", action="store_true", help="Skip files matching existing remote MD5 checksum")
    parser.add_argument("--no-wait", action="store_true", help="Pass --no-wait to asc upload for large multi-locale batches")
    args = parser.parse_args()

    config = json.loads(Path(args.config).resolve().read_text(encoding="utf-8"))
    repo_root = Path(args.repo_root).resolve()
    output_dir = (repo_root / config.get("outputDir", "artifacts/appstore-screenshots")).resolve()
    upload_root = Path(args.upload_dir).resolve() if args.upload_dir else (output_dir / "upload")

    if not upload_root.exists():
        print(f"[error] Upload directory does not exist: {upload_root}", file=sys.stderr)
        print("Run frame_and_normalize.py first to populate the upload directory.", file=sys.stderr)
        return 1

    filter_dts = {x.strip() for x in args.device_types.split(",") if x.strip()}
    filter_locales = {x.strip() for x in args.locales.split(",") if x.strip()}

    targets: list[tuple[str, str, Path]] = []
    for dt_dir in sorted(p for p in upload_root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        dt = dt_dir.name
        if filter_dts and dt not in filter_dts:
            continue
        for loc_dir in sorted(p for p in dt_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
            loc = loc_dir.name
            if filter_locales and loc not in filter_locales:
                continue
            targets.append((dt, loc, loc_dir))

    if not targets:
        print(f"[error] No <deviceType>/<locale> folders found under {upload_root}", file=sys.stderr)
        return 1

    print(f"# App Store Screenshot Preflight Validation ({len(targets)} set(s))\n")
    all_valid = True
    summary_rows: list[dict[str, Any]] = []

    for dt, loc, loc_dir in targets:
        ok_local, errs, files_info = local_validate_dir(loc_dir, dt)
        ok_asc, asc_msg = asc_validate_dir(loc_dir, dt) if ok_local else (False, "skipped due to local errors")
        passed = ok_local and ok_asc
        if not passed:
            all_valid = False

        status = "PASS" if passed else "FAIL"
        sizes = sorted({f["size"] for f in files_info})
        print(f"- [{status}] `{dt}` / `{loc}` — {len(files_info)} file(s), sizes={sizes} ({asc_msg})")
        for e in errs:
            print(f"    - ERROR: {e}")
        summary_rows.append({
            "deviceType": dt,
            "locale": loc,
            "path": str(loc_dir),
            "count": len(files_info),
            "sizes": sizes,
            "passed": passed,
        })

    if not all_valid:
        print("\n[abort] Preflight validation failed. Fix the errors above before uploading.", file=sys.stderr)
        return 1

    print("\nAll screenshot sets passed local + asc preflight validation.")

    app_store_cfg = config.get("appStore", {})
    app_id = args.app_id or os.environ.get("ASC_APP_ID", "") or str(app_store_cfg.get("appId", "")).strip()
    version = args.version or str(app_store_cfg.get("version", "")).strip()
    platform = str(app_store_cfg.get("platform", "IOS")).strip() or "IOS"

    auth_ok, auth_msg = (False, "--local-only requested") if args.local_only else check_asc_auth()

    if args.local_only or not auth_ok or not app_id or not version:
        print("\n## Drag-and-Drop Fallback Ready (No Remote Upload Performed)")
        reasons = []
        if args.local_only:
            reasons.append("`--local-only` specified")
        elif not auth_ok:
            reasons.append(f"ASC API Key not configured ({auth_msg})")
        if not app_id:
            reasons.append("`appStore.appId` is empty")
        if not version:
            reasons.append("`appStore.version` is empty")
        print(f"- Reason: {'; '.join(reasons)}")
        print(f"- Validated upload root: `{upload_root}`")
        print("- Drag each folder's images directly into the matching App Store Connect slot:")
        for row in summary_rows:
            print(f"  - `{row['deviceType']}` / `{row['locale']}` ({row['count']} files) -> `{row['path']}`")
        print("\nTo enable 1-command API upload next time:")
        print("  1. Generate an App Store Connect API Key (.p8) and run `asc auth login ...`")
        print("  2. Fill `appStore.appId` and `appStore.version` in your config JSON")
        print("  3. Re-run this script (defaults to `--dry-run`; pass `--execute --replace --confirm` to push)")
        return 0

    if args.execute and args.replace and not args.confirm:
        print(
            "\n[safety] Refusing `--execute --replace` without `--confirm`. "
            "Run dry-run first, then pass `--execute --replace --confirm`.",
            file=sys.stderr,
        )
        return 2

    mode_label = "EXECUTE UPLOAD" if args.execute else "DRY-RUN PREVIEW"
    print(f"\n## App Store Connect {mode_label} (`app={app_id}`, `version={version}`, `platform={platform}`)")

    failures = 0
    for dt, loc, loc_dir in targets:
        cmd = [
            "screenshots",
            "upload",
            "--app",
            app_id,
            "--version",
            version,
            "--platform",
            platform,
            "--locale",
            loc,
            "--path",
            str(loc_dir),
            "--device-type",
            dt,
            "--output",
            "json",
        ]
        if args.replace:
            cmd.append("--replace")
        if args.skip_existing:
            cmd.append("--skip-existing")
        if args.no_wait:
            cmd.append("--no-wait")
        if args.execute:
            if args.replace and args.confirm:
                cmd.append("--confirm")
        else:
            cmd.append("--dry-run")

        print(f"-> asc {' '.join(cmd)}")
        res = run_asc(cmd)
        if res.returncode == 0:
            print(f"   [ok] {dt}/{loc} succeeded.")
            if res.stdout.strip():
                print(f"   {res.stdout.strip()[:400]}")
        else:
            failures += 1
            print(f"   [FAIL] {dt}/{loc} failed (exit={res.returncode}):", file=sys.stderr)
            print(f"   {(res.stderr or res.stdout).strip()[:800]}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
