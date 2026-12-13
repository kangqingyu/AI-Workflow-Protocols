#!/usr/bin/env python3
"""
Cross-App iPhone Duo Readiness & Static Audit Scanner
Checks Xcode SDK tier, Apple's 3 app-resizability prerequisites, P0 legacy APIs,
and P1 iPhone Duo vertical-bar / layout risk patterns across an iOS repository.

Usage:
    python3 scan_iphone_duo.py [repo_root] [--include-tests] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    "Pods",
    "Carthage",
    "DerivedData",
    ".build",
    ".swiftpm",
    "node_modules",
    "vendor",
    ".trellis",
    ".agent",
    ".agents",
    ".claude",
    ".codex",
    ".cursor",
    "openspec",
}

SOURCE_EXTS = {".swift", ".m", ".mm", ".h"}

P0_PATTERNS: list[tuple[str, str, str]] = [
    ("uiscreen_main", r"\bUIScreen\.main\b|\[UIScreen\s+mainScreen\]", "Replace UIScreen.main with GeometryReader / view.bounds / displayScale"),
    ("interface_orientation", r"\bUIDevice\.current\.orientation\b|\bstatusBarOrientation\b|\binterfaceOrientation\b", "Inner display ignores orientation locks; branch on size class or container width > height"),
    ("user_interface_idiom", r"\buserInterfaceIdiom\b|\bUI_USER_INTERFACE_IDIOM\b", "Replace idiom checks with horizontalSizeClass / available container size"),
    ("legacy_layout_guides", r"\btopLayoutGuide\b|\bbottomLayoutGuide\b", "Migrate legacy layout guides to safeAreaLayoutGuide / safeAreaInsets"),
    ("symmetric_safe_area_math", r"safeAreaInsets\.(left|right|leading|trailing)\s*\*\s*2", "Safe areas are asymmetric on iPhone Duo (84pt side bar); handle each edge independently"),
    ("hardware_faceid_lidar", r"\bfaceid\b|RoomPlan|supportsSceneReconstruction", "iPhone Duo uses side-button Touch ID (no Face ID) and has no LiDAR; verify fallbacks"),
]

P1_PATTERNS: list[tuple[str, str, str]] = [
    ("hidden_nav_bar", r"\.toolbar\(\s*\.hidden\s*,\s*for:\s*\.navigationBar\s*\)|\.navigationBarHidden\(\s*true\s*\)", "Hidden nav bar often pairs with hand-rolled top bar that cannot join iPhone Duo vertical bars"),
    ("hand_rolled_uikit_bars", r"\bUI(Tool|Navigation|Tab)Bar\s*\(", "Hand-rolled UIKit bars do not participate in iPhone Duo vertical-bar layout"),
    ("legacy_toolbar_placement", r"\.navigationBarLeading\b|\.navigationBarTrailing\b", "Prefer semantic placements (.cancellationAction, .confirmationAction, .primaryAction, .topBarTrailing)"),
    ("regular_size_class_branch", r"horizontalSizeClass\s*==\s*\.regular", "Verify regular-width branch looks intentional on iPhone Duo inner display (not stretched iPad UI)"),
    ("aspect_fill_media", r"\.scaledToFill\(\)|contentMode:\s*\.fill\b|\.scaleAspectFill\b", "Verify full-bleed fill media does not aggressively crop subjects on wider inner display"),
    ("connected_scenes_walk", r"UIApplication\.shared\.connectedScenes|UIApplication\.shared\.windows", "Verify multi-scene correctness when two app instances run side-by-side in Split View"),
    ("popover_or_sheet", r"\.popover\(", "Verify custom popover minHeight fits Outer Landscape (466pt safe height)"),
    ("fixed_width_frame", r"\.frame\(\s*width:\s*(\d{3,})", "Review large fixed widths (>=100pt) for Outer Portrait (382pt safe width) & Split View"),
]


def run_cmd(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=15)
        return out.strip()
    except Exception as exc:
        return f"ERROR: {exc}"


def detect_xcode_env() -> dict[str, Any]:
    xcode_ver = run_cmd(["xcodebuild", "-version"])
    sdks_raw = run_cmd(["xcodebuild", "-showsdks"])
    ios_sdks = [
        line.strip()
        for line in sdks_raw.splitlines()
        if "iphoneos" in line.lower() or "iphonesimulator" in line.lower()
    ]

    tier = "unknown"
    max_sdk = 0.0
    for line in ios_sdks:
        m = re.search(r"iphone(?:os|simulator)(\d+\.\d+)", line)
        if m:
            max_sdk = max(max_sdk, float(m.group(1)))
    if max_sdk >= 27.1:
        tier = f"iOS {max_sdk:.1f} SDK (Target Tier: Full Display + Vertical Bars + ReservedRegion/Arrangements)"
    elif max_sdk >= 27.0:
        tier = f"iOS {max_sdk:.1f} SDK (Mid Tier: Resizes, but upgrade to 27.1+ for full display & vertical bars)"
    elif max_sdk > 0:
        tier = f"iOS {max_sdk:.1f} SDK (Legacy Tier: Letterboxed on inner display — upgrade to Xcode 27.1+)"

    sims_raw = run_cmd(["xcrun", "simctl", "list", "devices", "available"])
    duo_sims = [line.strip() for line in sims_raw.splitlines() if "iphone duo" in line.lower()]

    agent_bin = run_cmd(["xcrun", "--find", "agent"])
    has_xcode_agent_skills = not agent_bin.startswith("ERROR:")

    return {
        "xcode_version": xcode_ver.replace("\n", " | "),
        "ios_sdks": ios_sdks,
        "sdk_tier": tier,
        "duo_simulators": duo_sims,
        "has_xcrun_agent_skills": has_xcode_agent_skills,
    }


def check_project_prerequisites(root: Path) -> list[dict[str, Any]]:
    pbxprojs = [
        p for p in root.rglob("project.pbxproj")
        if not any(part in SKIP_DIRS for part in p.parts)
    ]
    results: list[dict[str, Any]] = []

    for pbx in sorted(pbxprojs):
        text = pbx.read_text(encoding="utf-8", errors="ignore")
        proj_dir = pbx.parent.parent

        # Collect Info.plist files near this project (excluding Pods/Tests)
        plists: list[dict[str, Any]] = []
        plist_paths: list[str] = []
        for pl in proj_dir.rglob("Info.plist"):
            if any(part in SKIP_DIRS for part in pl.parts):
                continue
            if "Tests" in str(pl):
                continue
            try:
                with pl.open("rb") as fh:
                    plists.append(plistlib.load(fh))
                plist_paths.append(str(pl.relative_to(root)))
            except Exception:
                pass

        # 1. Launch screen check
        launch_keys_pbx = [
            k for k in (
                "INFOPLIST_KEY_UILaunchScreen_Generation",
                "INFOPLIST_KEY_UILaunchStoryboardName",
                "INFOPLIST_KEY_UILaunchScreen",
            )
            if re.search(rf"{k}\s*=\s*(?!NO\b)", text)
        ]
        launch_keys_plist = [
            k for pl in plists for k in ("UILaunchScreen", "UILaunchScreens", "UILaunchStoryboardName", "UILaunchStoryboards")
            if k in pl
        ]
        # Modern Xcode swiftui apps with GENERATE_INFOPLIST_FILE = YES often generate UILaunchScreen automatically or via key
        has_launch_screen = bool(launch_keys_pbx or launch_keys_plist)
        generates_infoplist = bool(re.search(r"GENERATE_INFOPLIST_FILE\s*=\s*YES", text))

        # 2. iPad orientations check
        ipad_orient_matches = re.findall(
            r'INFOPLIST_KEY_UISupportedInterfaceOrientations_iPad\s*=\s*"([^"]+)"', text
        )
        all_four = {
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationPortraitUpsideDown",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        }
        ipad_orient_status = "PASS (not explicitly restricted)"
        if ipad_orient_matches:
            declared = set(ipad_orient_matches[0].split())
            missing = sorted(all_four - declared)
            ipad_orient_status = "PASS (all 4 orientations)" if not missing else f"WARN (missing: {', '.join(missing)})"
        else:
            for pl in plists:
                key = "UISupportedInterfaceOrientations~ipad" if "UISupportedInterfaceOrientations~ipad" in pl else "UISupportedInterfaceOrientations"
                if key in pl and isinstance(pl[key], list):
                    missing = sorted(all_four - set(pl[key]))
                    ipad_orient_status = "PASS (all 4 orientations)" if not missing else f"WARN (missing: {', '.join(missing)})"
                    break

        # 3. Full screen opt-out check
        has_requires_fullscreen = bool(
            re.search(r"INFOPLIST_KEY_UIRequiresFullScreen\s*=\s*YES", text)
            or any(pl.get("UIRequiresFullScreen") is True for pl in plists)
        )
        has_ignored_ver = bool(
            re.search(r"UIRequiresFullScreenIgnoredStartingWithVersion", text)
            or any("UIRequiresFullScreenIgnoredStartingWithVersion" in pl for pl in plists)
        )
        if not has_requires_fullscreen:
            fullscreen_status = "PASS (UIRequiresFullScreen absent)"
        elif has_ignored_ver:
            fullscreen_status = "PASS (UIRequiresFullScreenIgnoredStartingWithVersion configured)"
        else:
            fullscreen_status = "WARN (UIRequiresFullScreen=YES is ignored on iOS 27 — review TN3192)"

        deployment_targets = sorted(set(re.findall(r"IPHONEOS_DEPLOYMENT_TARGET\s*=\s*([0-9.]+);", text)))
        device_families = sorted(set(re.findall(r'TARGETED_DEVICE_FAMILY\s*=\s*"?([0-9,]+)"?;', text)))
        scene_manifest = bool(
            re.search(r"INFOPLIST_KEY_UIApplicationSceneManifest_Generation\s*=\s*YES", text)
            or any("UIApplicationSceneManifest" in pl for pl in plists)
        )

        results.append({
            "project": str(pbx.relative_to(root)),
            "plist_files": plist_paths,
            "deployment_targets": deployment_targets,
            "device_families": device_families,
            "scene_manifest": "PASS" if scene_manifest else "WARN (UIApplicationSceneManifest not detected)",
            "launch_screen": (
                "PASS"
                if has_launch_screen
                else ("CHECK BUILT INFO.PLIST (GENERATE_INFOPLIST_FILE=YES; verify UILaunchScreen exists)" if generates_infoplist else "FAIL (no launch screen key — risk ITMS-90870)")
            ),
            "ipad_orientations": ipad_orient_status,
            "full_screen_opt_out": fullscreen_status,
        })

    return results


def scan_toolbar_items(file_path: Path, rel_path: str, lines: list[str]) -> list[dict[str, Any]]:
    """Heuristic check for ToolbarItem blocks missing Label(title, systemImage:)."""
    findings: list[dict[str, Any]] = []
    n = len(lines)
    for idx, line in enumerate(lines):
        if "ToolbarItem(" not in line and "ToolbarItemGroup(" not in line:
            continue
        window = "\n".join(lines[idx : min(n, idx + 14)])
        has_label = "Label(" in window
        has_text_only_btn = bool(re.search(r"Button\(\s*(?:L10n\.|\"|LocalizedStringKey)", window))
        has_icon_only_btn = ("Image(systemName:" in window) and not has_label
        if has_text_only_btn or has_icon_only_btn:
            reason = (
                "Text-only toolbar button cannot join iPhone Duo vertical bar"
                if has_text_only_btn
                else "Icon-only toolbar button lacks title for overflow menu & accessibility"
            )
            findings.append({
                "rule": "toolbar_item_label",
                "file": rel_path,
                "line": idx + 1,
                "snippet": line.strip(),
                "hint": f"{reason}; prefer Button {{ ... }} label: {{ Label(title, systemImage:) }}",
            })
    return findings


def scan_sources(root: Path, include_tests: bool) -> dict[str, list[dict[str, Any]]]:
    p0_hits: list[dict[str, Any]] = []
    p1_hits: list[dict[str, Any]] = []
    files_scanned = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in SOURCE_EXTS:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not include_tests and any("Tests" in part or "UITests" in part for part in path.parts):
            continue

        files_scanned += 1
        rel_path = str(path.relative_to(root))
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        lines = content.splitlines()

        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#Preview"):
                break
            if stripped.startswith("//") or stripped.startswith("*"):
                continue

            for rule_id, pattern, hint in P0_PATTERNS:
                if re.search(pattern, line):
                    p0_hits.append({
                        "rule": rule_id,
                        "file": rel_path,
                        "line": lineno,
                        "snippet": stripped[:140],
                        "hint": hint,
                    })

            for rule_id, pattern, hint in P1_PATTERNS:
                if re.search(pattern, line):
                    p1_hits.append({
                        "rule": rule_id,
                        "file": rel_path,
                        "line": lineno,
                        "snippet": stripped[:140],
                        "hint": hint,
                    })

        if path.suffix == ".swift":
            p1_hits.extend(scan_toolbar_items(path, rel_path, lines))

    return {"files_scanned": files_scanned, "p0": p0_hits, "p1": p1_hits}


def print_markdown(report: dict[str, Any]) -> None:
    env = report["environment"]
    print("# iPhone Duo Static Audit Report\n")
    print("## 1. Environment & SDK Tier")
    print(f"- **Xcode**: {env['xcode_version']}")
    print(f"- **SDK Tier**: {env['sdk_tier']}")
    print(f"- **Xcode Official Agent Skills (`xcrun agent skills export`)**: {'Available' if env['has_xcrun_agent_skills'] else 'Not found'}")
    if env["duo_simulators"]:
        print("- **iPhone Duo Simulators**:")
        for s in env["duo_simulators"]:
            print(f"  - `{s}`")
    else:
        print("- **iPhone Duo Simulators**: None found (install iOS 27.1+ simulator runtime in Xcode)")

    print("\n## 2. Project Prerequisites (Apple App Resizability Gate)")
    if not report["projects"]:
        print("- No `.xcodeproj` found under target directory.")
    for proj in report["projects"]:
        print(f"\n### `{proj['project']}`")
        print(f"- Deployment Target: `{', '.join(proj['deployment_targets']) or 'N/A'}` | Device Family: `{', '.join(proj['device_families']) or 'N/A'}`")
        print(f"- Launch Screen: **{proj['launch_screen']}**")
        print(f"- iPad Orientations: **{proj['ipad_orientations']}**")
        print(f"- Full Screen Opt-Out: **{proj['full_screen_opt_out']}**")
        print(f"- Scene Manifest: **{proj['scene_manifest']}**")

    scan = report["scan"]
    print(f"\n## 3. Source Scan Summary (`{scan['files_scanned']}` files scanned)")
    print(f"- **P0 Legacy/Blocking Hits**: {len(scan['p0'])}")
    print(f"- **P1 Vertical-Bar / Layout Review Hits**: {len(scan['p1'])}")

    if scan["p0"]:
        print("\n### P0 Findings (Must Review / Fix)")
        for item in scan["p0"]:
            print(f"- `[{item['rule']}]` `{item['file']}:{item['line']}` — `{item['snippet']}`")
            print(f"  - Fix: {item['hint']}")

    if scan["p1"]:
        print("\n### P1 Review Candidates (Semantic Review Required)")
        for item in scan["p1"]:
            print(f"- `[{item['rule']}]` `{item['file']}:{item['line']}` — `{item['snippet']}`")
            print(f"  - Note: {item['hint']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan an iOS repository for iPhone Duo readiness.")
    parser.add_argument("repo", nargs="?", default=".", help="Path to the iOS repository root")
    parser.add_argument("--include-tests", action="store_true", help="Include test targets in source scan")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    root = Path(args.repo).resolve()
    if not root.exists():
        print(f"Error: path does not exist: {root}", file=sys.stderr)
        return 1

    report = {
        "root": str(root),
        "environment": detect_xcode_env(),
        "projects": check_project_prerequisites(root),
        "scan": scan_sources(root, include_tests=args.include_tests),
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_markdown(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
