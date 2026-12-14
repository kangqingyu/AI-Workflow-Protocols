#!/usr/bin/env python3
"""
Cross-App iOS / iPadOS / iPhone Duo Simulator Screenshot Capture Tool.

Features:
- Auto-resolves simulator UDIDs by device name (prefers already-booted & latest iOS runtime).
- Optional xcodebuild + simctl install (preserves entitlements for CloudKit/App Groups).
- Overrides status bar to Apple App Store standard (9:41, 100% battery, full Wi-Fi/cellular).
- Launches app in each configured locale (-AppleLanguages / -AppleLocale + custom extraLaunchArgs).
- Automatically passes --display=1 (iPhone Duo outer 1398x2034) and --display=3 (inner 2007x2853).
- Guards against capturing an all-black inner display when iPhone Duo is still folded closed.

Usage:
    python3 capture_simulators.py --config screenshots-release.json --mode interactive
    python3 capture_simulators.py --config screenshots-release.json --mode auto --shot 01_library
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat


def run_cmd(cmd: list[str], check: bool = True, capture: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=check,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def find_simulator_udid(device_name: str) -> tuple[str, str]:
    """Return (udid, runtime_id) for the best matching available simulator."""
    res = run_cmd(["xcrun", "simctl", "list", "devices", "available", "-j"])
    data = json.loads(res.stdout)
    candidates: list[tuple[int, str, str]] = []

    for runtime, devices in data.get("devices", {}).items():
        if "iOS" not in runtime:
            continue
        for dev in devices:
            if not dev.get("isAvailable", True):
                continue
            if dev.get("name", "").lower() == device_name.lower():
                is_booted = 1 if dev.get("state") == "Booted" else 0
                candidates.append((is_booted, runtime, dev["udid"]))

    if not candidates:
        raise RuntimeError(
            f"Simulator '{device_name}' not found among available iOS simulators. "
            f"Run `xcrun simctl list devices available` to inspect installed runtimes."
        )

    # Prefer booted first, then highest iOS runtime string (e.g. iOS-27-2 > iOS-26-x)
    candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
    _, runtime, udid = candidates[0]
    return udid, runtime


def boot_and_prepare_simulator(udid: str, open_gui: bool) -> None:
    run_cmd(["xcrun", "simctl", "boot", udid], check=False)
    # Wait briefly for simulator services; tolerate occasional non-fatal migration warnings
    run_cmd(["xcrun", "simctl", "bootstatus", udid, "-b"], check=False)
    if open_gui:
        run_cmd(["open", "-a", "Simulator", "--args", "-CurrentDeviceUDID", udid], check=False)
        time.sleep(1.5)

    # Clean Apple marketing status bar (9:41, full Wi-Fi/cellular, 100% charged)
    run_cmd(
        [
            "xcrun",
            "simctl",
            "status_bar",
            udid,
            "override",
            "--time",
            "9:41",
            "--batteryState",
            "charged",
            "--batteryLevel",
            "100",
            "--wifiBars",
            "3",
            "--cellularMode",
            "active",
            "--cellularBars",
            "4",
        ],
        check=False,
    )


def build_and_install_app(
    config: dict[str, Any],
    repo_root: Path,
    udid: str,
    derived_data: Path,
) -> None:
    workspace = config.get("workspace")
    project = config.get("project")
    scheme = config.get("scheme")
    if not scheme or (not workspace and not project):
        raise RuntimeError("Config must specify 'scheme' and ('workspace' or 'project') when using --build.")

    cmd = ["xcodebuild"]
    if workspace:
        cmd += ["-workspace", str((repo_root / workspace).resolve())]
    else:
        cmd += ["-project", str((repo_root / project).resolve())]
    cmd += [
        "-scheme",
        scheme,
        "-destination",
        f"platform=iOS Simulator,id={udid}",
        "-derivedDataPath",
        str(derived_data),
        "build",
    ]
    print(f"[build] Building scheme '{scheme}' for simulator {udid} (keeping entitlements)...")
    res = run_cmd(cmd, check=False, capture=True)
    if res.returncode != 0:
        print(res.stdout[-3000:], file=sys.stderr)
        print(res.stderr[-3000:], file=sys.stderr)
        raise RuntimeError(f"xcodebuild failed with exit code {res.returncode}")

    products_dir = derived_data / "Build" / "Products" / "Debug-iphonesimulator"
    app_bundles = list(products_dir.glob("*.app"))
    if not app_bundles:
        raise RuntimeError(f"No .app bundle found under {products_dir}")
    # Prefer app name match if multiple exist
    app_name = config.get("appName", "")
    app_path = next((p for p in app_bundles if p.stem == app_name), app_bundles[0])
    print(f"[install] Installing {app_path.name} -> {udid}...")
    run_cmd(["xcrun", "simctl", "install", udid, str(app_path)], check=True)


def launch_app_for_locale(
    udid: str,
    bundle_id: str,
    locale_cfg: dict[str, Any],
    wait_sec: float,
) -> None:
    run_cmd(["xcrun", "simctl", "terminate", udid, bundle_id], check=False)
    time.sleep(0.5)
    cmd = [
        "xcrun",
        "simctl",
        "launch",
        udid,
        bundle_id,
        "-AppleLanguages",
        locale_cfg["appleLanguages"],
        "-AppleLocale",
        locale_cfg["appleLocale"],
    ]
    for arg in locale_cfg.get("extraLaunchArgs", []):
        cmd.append(str(arg))
    run_cmd(cmd, check=True)
    time.sleep(wait_sec)


def is_nearly_black_image(img_path: Path) -> bool:
    """Detect folded-off iPhone Duo inner screen (solid black frame)."""
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        stat = ImageStat.Stat(rgb)
        max_channel = max(stat.extrema[0][1], stat.extrema[1][1], stat.extrema[2][1])
        mean_luma = sum(stat.mean) / 3.0
        return max_channel <= 5 and mean_luma < 1.0


def is_blank_launch_screen(img_path: Path) -> bool:
    """Detect uniform solid white/black launch screen (ignoring status bar edges)."""
    with Image.open(img_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        # Crop central 65% content region to ignore top/right status bar glyphs
        crop = rgb.crop((int(w * 0.12), int(h * 0.15), int(w * 0.78), int(h * 0.85)))
        stat = ImageStat.Stat(crop)
        max_stddev = max(stat.stddev)
        return max_stddev < 2.0


def capture_png(udid: str, out_path: Path, display: int | None) -> tuple[int, int]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["xcrun", "simctl", "io", udid, "screenshot"]
    if display is not None:
        cmd.append(f"--display={display}")
    cmd.append(str(out_path))
    run_cmd(cmd, check=True)
    with Image.open(out_path) as im:
        return im.size


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture raw App Store screenshots from iOS simulators.")
    parser.add_argument("--config", required=True, help="Path to app screenshots-release.json")
    parser.add_argument("--repo-root", default=".", help="Repository root for resolving workspace/outputDir")
    parser.add_argument("--mode", choices=["auto", "interactive"], default="auto", help="Capture workflow mode")
    parser.add_argument("--locales", default="", help="Comma-separated locale subset (e.g. zh-Hans,en-US)")
    parser.add_argument("--slots", default="", help="Comma-separated slot subset (e.g. iphone-duo-outer,iphone-69)")
    parser.add_argument("--shot", default="", help="In auto mode, shot id to capture (defaults to first shot)")
    parser.add_argument("--wait-sec", type=float, default=4.0, help="Seconds to wait after app launch")
    parser.add_argument("--build", action="store_true", help="Build and install app onto each target simulator")
    parser.add_argument("--derived-data", default="", help="Optional DerivedData path for --build")
    parser.add_argument("--clear-status-bar", action="store_true", help="Clear status bar override after finishing")
    args = parser.parse_args()

    config_path = Path(args.config).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    repo_root = Path(args.repo_root).resolve()
    output_dir = (repo_root / config.get("outputDir", "artifacts/appstore-screenshots")).resolve()
    raw_root = output_dir / "raw"
    derived_data = (
        Path(args.derived_data).resolve()
        if args.derived_data
        else output_dir / ".derived-data"
    )

    bundle_id = config["bundleId"]
    selected_locales = [x.strip() for x in args.locales.split(",") if x.strip()] or list(config["locales"].keys())
    selected_slots = [x.strip() for x in args.slots.split(",") if x.strip()] or [
        k for k, v in config["slots"].items() if v.get("enabled", True)
    ]

    shots = config.get("shots", [{"id": "01_home", "note": "Home screen"}])
    if args.mode == "auto":
        if args.shot:
            shots = [s for s in shots if s["id"] == args.shot] or [{"id": args.shot, "note": args.shot}]
        else:
            shots = [shots[0]]

    built_udids: set[str] = set()
    captured: list[dict[str, Any]] = []

    for slot_key in selected_slots:
        slot = config["slots"][slot_key]
        sim_name = slot["simulator"]
        display = slot.get("display")
        udid, runtime = find_simulator_udid(sim_name)
        print(f"\n=== Slot: {slot_key} | Simulator: {sim_name} ({udid}) [{runtime}] ===")

        boot_and_prepare_simulator(udid, open_gui=(args.mode == "interactive"))

        if args.build and udid not in built_udids:
            build_and_install_app(config, repo_root, udid, derived_data)
            built_udids.add(udid)

        for locale in selected_locales:
            if locale not in config["locales"]:
                print(f"[warn] Locale '{locale}' not in config; skipping.", file=sys.stderr)
                continue
            locale_cfg = config["locales"][locale]
            print(f"  -> Launching {bundle_id} in locale '{locale}'...")
            launch_app_for_locale(udid, bundle_id, locale_cfg, wait_sec=args.wait_sec)

            for shot in shots:
                shot_id = shot["id"]
                note = shot.get("note", "")
                out_path = raw_root / locale / slot_key / f"{shot_id}.png"

                if args.mode == "interactive":
                    while True:
                        hint = ""
                        if display == 3:
                            hint = " [请确认 iPhone Duo 模拟器已展开至内屏]"
                        elif display == 1:
                            hint = " [请确认 iPhone Duo 模拟器处于外屏折叠态]"
                        ans = input(f"     [{locale} | {slot_key}] {shot_id} ({note}){hint} -> 回车截屏 / s跳过 / q退出: ").strip().lower()
                        if ans == "q":
                            return 0
                        if ans == "s":
                            break
                        w, h = capture_png(udid, out_path, display)
                        if display == 3 and is_nearly_black_image(out_path):
                            out_path.unlink(missing_ok=True)
                            print("     [warn] 检测到内屏截图为全黑！请在 Simulator 界面点击展开 iPhone Duo 后重试。")
                            continue
                        print(f"     [ok] Saved {out_path} ({w}x{h})")
                        captured.append({"slot": slot_key, "locale": locale, "shot": shot_id, "path": str(out_path), "size": [w, h]})
                        break
                else:
                    w, h = capture_png(udid, out_path, display)
                    # Retry up to 4 times (+2.5s each) if cold launch is still on uniform white launch screen
                    for attempt in range(4):
                        if display == 3 and is_nearly_black_image(out_path):
                            break
                        if not is_blank_launch_screen(out_path):
                            break
                        print(f"     [wait] Launch screen still visible (retry {attempt + 1}/4)...")
                        time.sleep(2.5)
                        w, h = capture_png(udid, out_path, display)

                    if display == 3 and is_nearly_black_image(out_path):
                        out_path.unlink(missing_ok=True)
                        print(
                            f"     [warn] Inner display (--display=3) is black because iPhone Duo is currently folded closed. "
                            f"Unfold the simulator in Device Hub / Simulator UI, or run --mode interactive.",
                            file=sys.stderr,
                        )
                        continue
                    print(f"     [ok] Saved {out_path} ({w}x{h})")
                    captured.append({"slot": slot_key, "locale": locale, "shot": shot_id, "path": str(out_path), "size": [w, h]})

        if args.clear_status_bar:
            run_cmd(["xcrun", "simctl", "status_bar", udid, "clear"], check=False)

    print(f"\nCaptured {len(captured)} raw screenshot(s) under {raw_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
