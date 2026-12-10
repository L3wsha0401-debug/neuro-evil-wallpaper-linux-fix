#!/usr/bin/env python3
"""
Linux Day/Night Fix Patcher for Wallpaper Engine Workshop item 3852512843
("Neuro & Evil Wallpaper" by Daikazoku63).

Why this is needed:
  The original scene uses a SceneScript controller object (id=32) and
  `getVideoTexture()` to toggle `day` and `night` layers (which both default
  to `visible: false`). `linux-wallpaperengine` skips unknown controller
  objects and does not run SceneScripts on image/shader properties, leaving
  both layers hidden (black screen).

What this script does:
  1. Reads your locally downloaded Steam Workshop `scene.pkg` (original folder
     is never modified).
  2. Creates a patched sibling folder (`3852512843_linux`) containing only the
     selected video codec (`h264`, `hevc`, or `av1`).
  3. Enables both `day` and `night` layers and drives the original artist's
     right-to-left wipe shader (`neuro_evil_daynight_wipe.frag`) natively on
     the GPU using `linux-wallpaperengine`'s built-in `g_Daytime` and `g_Time`
     uniforms plus conditional user-property bindings.

No copyrighted assets are included in this repository — you must own Wallpaper
Engine and subscribe to Workshop item 3852512843 on Steam.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

WORKSHOP_APP_ID = "431960"
WORKSHOP_ITEM_ID = "3852512843"

CODEC_ASSETS: Dict[str, Tuple[str, str, List[str]]] = {
    "h264": (
        "models/day h264.json",
        "models/night h264.json",
        [
            "models/day h264.json",
            "materials/day h264.json",
            "materials/day h264.tex",
            "models/night h264.json",
            "materials/night h264.json",
            "materials/night h264.tex",
        ],
    ),
    "hevc": (
        "models/day.json",
        "models/night.json",
        [
            "models/day.json",
            "materials/day.json",
            "materials/day.tex",
            "models/night.json",
            "materials/night.json",
            "materials/night.tex",
        ],
    ),
    "av1": (
        "models/day av1.json",
        "models/night av1.json",
        [
            "models/day av1.json",
            "materials/day av1.json",
            "materials/day av1.tex",
            "models/night av1.json",
            "materials/night av1.json",
            "materials/night av1.tex",
        ],
    ),
}

COMMON_EFFECT_ASSETS = [
    "effects/neuro_evil_daynight_wipe/effect.json",
    "materials/effects/neuro_evil_daynight_wipe.json",
    "shaders/effects/neuro_evil_daynight_wipe.vert",
]

PATCHED_FRAG_SHADER = """// Day/night wipe for the "night" layer, sitting on top of the "day" layer.
// Linux port: drives u_cycle natively on the GPU from g_Daytime (clock) or g_Time (cycle),
// preserving the original artist's right-to-left wipe curve.

uniform sampler2D g_Texture0; // {"material":"framebuffer","label":"ui_editor_properties_framebuffer","hidden":true}
uniform float g_Time;
uniform float g_Daytime;
uniform float u_isCycle;   // {"material":"ModeCycle","default":0,"range":[0,1]}
uniform float u_isDay;     // {"material":"ModeDay","default":0,"range":[0,1]}
uniform float u_isNight;   // {"material":"ModeNight","default":0,"range":[0,1]}
uniform float u_sunrise;   // {"material":"Sunrise","default":7,"range":[0,24]}
uniform float u_sunset;    // {"material":"Sunset","default":19,"range":[0,24]}
uniform float u_cyclemin;  // {"material":"CycleMin","default":1,"range":[1,60]}
uniform float u_trans;     // {"material":"Transition","default":4,"range":[1,120]}

varying vec2 v_TexCoord;

float computeCycle() {
\tif (u_isNight > 0.5) {
\t\treturn 1.0; // Always Night
\t}
\tif (u_isDay > 0.5) {
\t\treturn 0.0; // Always Day
\t}
\tif (u_isCycle > 0.5) {
\t\t// Auto Cycle mode: smooth wipe every u_cyclemin minutes
\t\tfloat trans = max(u_trans, 0.5);
\t\tfloat halfPeriod = max(u_cyclemin * 60.0, trans + 1.0);
\t\tfloat t = mod(g_Time, 2.0 * halfPeriod);
\t\tif (t < halfPeriod) {
\t\t\tfloat start = halfPeriod - trans;
\t\t\treturn t < start ? 0.0 : clamp((t - start) / trans, 0.0, 1.0);
\t\t} else {
\t\t\tfloat t2 = t - halfPeriod;
\t\t\tfloat start = halfPeriod - trans;
\t\t\treturn t2 < start ? 1.0 : 1.0 + clamp((t2 - start) / trans, 0.0, 1.0);
\t\t}
\t}

\t// Clock mode: follows real system time (g_Daytime in 0..1 => 0..24h)
\tfloat hour = g_Daytime * 24.0;
\tfloat sunrise = mod(u_sunrise, 24.0);
\tfloat sunset = mod(u_sunset, 24.0);
\tfloat dayLen = mod(sunset - sunrise + 24.0, 24.0);
\tif (dayLen < 0.01) dayLen = 12.0;
\tfloat nightLen = 24.0 - dayLen;
\tfloat sinceSunrise = mod(hour - sunrise + 24.0, 24.0);

\t// 15-minute smooth dawn/dusk wipe window (g_Daytime ticks once per minute)
\tfloat tw = 0.25;
\tif (sinceSunrise < tw) {
\t\treturn 1.0 + clamp(sinceSunrise / tw, 0.0, 1.0); // Sunrise wipe (1 -> 2)
\t} else if (sinceSunrise < dayLen) {
\t\treturn 0.0; // Full Day
\t} else if (sinceSunrise < dayLen + tw && nightLen > tw) {
\t\treturn clamp((sinceSunrise - dayLen) / tw, 0.0, 1.0); // Sunset wipe (0 -> 1)
\t} else {
\t\treturn 1.0; // Full Night
\t}
}

void main() {
\tvec4 color = texSample2D(g_Texture0, v_TexCoord);
\tfloat cycle = computeCycle();
\tfloat toDay = step(1.0, cycle);
\tfloat p = saturate(cycle - toDay);
\tfloat edge = 0.139 - 1.405 * pow(p, 1.39);
\tfloat fade = 1.0 - pow(saturate(1.0 - p / 0.722), 1.71);
\tfloat incoming = fade * smoothstep(edge, edge + 1.266, v_TexCoord.x);
\tcolor.a *= mix(incoming, 1.0 - incoming, toDay);
\tgl_FragColor = color;
}
"""


def find_steam_libraries() -> List[Path]:
    """Discover Steam library roots on Linux (including Flatpak & secondary disks)."""
    home = Path.home()
    candidates = [
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".steam/root",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ]
    libraries: List[Path] = []
    seen = set()

    def add_lib(path: Path) -> None:
        try:
            resolved = path.resolve()
        except OSError:
            return
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            libraries.append(resolved)

    for root in candidates:
        if not root.is_dir():
            continue
        add_lib(root)
        vdf = root / "steamapps/libraryfolders.vdf"
        if vdf.is_file():
            try:
                text = vdf.read_text(encoding="utf-8", errors="ignore")
                for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                    add_lib(Path(match.group(1).replace("\\\\", "/")))
            except OSError:
                pass

    return libraries


def find_workshop_folder() -> Optional[Path]:
    """Locate Steam Workshop folder 431960/3852512843 across all Steam libraries."""
    rel = Path("steamapps/workshop/content") / WORKSHOP_APP_ID / WORKSHOP_ITEM_ID
    for lib in find_steam_libraries():
        candidate = lib / rel
        if (candidate / "scene.pkg").is_file():
            return candidate
    return None


def read_pkg(pkg_path: Path) -> Tuple[bytes, Dict[str, bytes]]:
    """Parse a Wallpaper Engine PKGV archive into (version_bytes, {name: data})."""
    with pkg_path.open("rb") as f:
        vlen = struct.unpack("<I", f.read(4))[0]
        ver = f.read(vlen)
        count = struct.unpack("<I", f.read(4))[0]
        entries = []
        for _ in range(count):
            nlen = struct.unpack("<I", f.read(4))[0]
            name = f.read(nlen).decode("utf-8")
            off, size = struct.unpack("<II", f.read(8))
            entries.append((name, off, size))
        base = f.tell()
        files: Dict[str, bytes] = {}
        for name, off, size in entries:
            f.seek(base + off)
            files[name] = f.read(size)
    return ver, files


def write_pkg(pkg_path: Path, ver: bytes, files: Dict[str, bytes]) -> None:
    """Write a Wallpaper Engine PKGV archive from (version_bytes, {name: data})."""
    items = list(files.items())
    with pkg_path.open("wb") as f:
        f.write(struct.pack("<I", len(ver)))
        f.write(ver)
        f.write(struct.pack("<I", len(items)))
        offset = 0
        for name, data in items:
            nb = name.encode("utf-8")
            f.write(struct.pack("<I", len(nb)))
            f.write(nb)
            f.write(struct.pack("<II", offset, len(data)))
            offset += len(data)
        for _, data in items:
            f.write(data)


def build_project_json(codec: str) -> dict:
    return {
        "contentrating": "Everyone",
        "description": (
            f"Illustrated and animated by Daikazoku63 "
            f"(Linux Day/Night GPU shader fix, codec: {codec.upper()})"
        ),
        "file": "scene.json",
        "general": {
            "properties": {
                "daynightmode": {
                    "index": 0,
                    "order": 100,
                    "text": "Day/Night Mode",
                    "type": "combo",
                    "value": "clock",
                    "options": [
                        {"label": "Clock (Real Time)", "value": "clock"},
                        {"label": "Auto Cycle", "value": "cycle"},
                        {"label": "Always Day", "value": "day"},
                        {"label": "Always Night", "value": "night"},
                    ],
                },
                "sunrisehour": {
                    "index": 1,
                    "order": 101,
                    "text": "Sunrise (hour, 0-24)",
                    "type": "slider",
                    "min": 0,
                    "max": 24,
                    "step": 0.25,
                    "precision": 2,
                    "fraction": True,
                    "value": 7,
                },
                "sunsethour": {
                    "index": 2,
                    "order": 102,
                    "text": "Sunset (hour, 0-24)",
                    "type": "slider",
                    "min": 0,
                    "max": 24,
                    "step": 0.25,
                    "precision": 2,
                    "fraction": True,
                    "value": 19,
                },
                "cycleminutes": {
                    "index": 3,
                    "order": 103,
                    "text": "Minutes per scene (Cycle)",
                    "type": "slider",
                    "min": 1,
                    "max": 60,
                    "step": 1,
                    "fraction": False,
                    "value": 1,
                },
                "transitionseconds": {
                    "index": 4,
                    "order": 104,
                    "text": "Transition (seconds, Cycle)",
                    "type": "slider",
                    "min": 1,
                    "max": 120,
                    "step": 1,
                    "fraction": False,
                    "value": 4,
                },
                "schemecolor": {
                    "order": 0,
                    "text": "ui_browse_properties_scheme_color",
                    "type": "color",
                    "value": "0.40784313725490196 0.20784313725490197 0.3843137254901961",
                },
            }
        },
        "preview": "preview.jpg",
        "ratingsex": "none",
        "ratingviolence": "none",
        "tags": ["Anime"],
        "title": "Neuro & Evil Wallpaper (Linux Fix)",
        "type": "scene",
        "version": 0,
    }


def patch_wallpaper(src_dir: Path, dst_dir: Path, codec: str) -> None:
    pkg_path = src_dir / "scene.pkg"
    if not pkg_path.is_file():
        raise FileNotFoundError(f"scene.pkg not found in {src_dir}")

    print(f"[1/4] Reading {pkg_path} ...")
    ver, orig_files = read_pkg(pkg_path)

    day_model, night_model, codec_files = CODEC_ASSETS[codec]
    required = codec_files + COMMON_EFFECT_ASSETS + ["scene.json"]
    missing = [name for name in required if name not in orig_files]
    if missing:
        raise RuntimeError(
            "Expected assets are missing from scene.pkg (wrong wallpaper or updated structure):\n  "
            + "\n  ".join(missing)
        )

    print(f"[2/4] Patching scene.json and GPU wipe shader (codec={codec}) ...")
    new_files: Dict[str, bytes] = {k: orig_files[k] for k in codec_files + COMMON_EFFECT_ASSETS}
    new_files["shaders/effects/neuro_evil_daynight_wipe.frag"] = PATCHED_FRAG_SHADER.encode("utf-8")

    scene = json.loads(orig_files["scene.json"].decode("utf-8"))
    new_objects = []
    found_day = False
    found_night = False

    for obj in scene.get("objects", []):
        name = obj.get("name")
        if name == "day" or obj.get("id") == 17:
            obj["image"] = day_model
            obj["visible"] = True
            new_objects.append(obj)
            found_day = True
        elif name == "night" or obj.get("id") == 22:
            obj["image"] = night_model
            obj["visible"] = True
            if obj.get("effects") and obj["effects"][0].get("passes"):
                obj["effects"][0]["passes"][0]["constantshadervalues"] = {
                    "ModeCycle": {"user": {"name": "daynightmode", "condition": "cycle"}, "value": 0},
                    "ModeDay": {"user": {"name": "daynightmode", "condition": "day"}, "value": 0},
                    "ModeNight": {"user": {"name": "daynightmode", "condition": "night"}, "value": 0},
                    "Sunrise": {"user": "sunrisehour", "value": 7},
                    "Sunset": {"user": "sunsethour", "value": 19},
                    "CycleMin": {"user": "cycleminutes", "value": 1},
                    "Transition": {"user": "transitionseconds", "value": 4},
                }
            new_objects.append(obj)
            found_night = True

    if not (found_day and found_night):
        raise RuntimeError("Could not locate 'day' and 'night' layers inside scene.json.")

    scene["objects"] = new_objects
    new_files["scene.json"] = json.dumps(scene, indent=2).encode("utf-8")

    print(f"[3/4] Writing patched wallpaper to {dst_dir} ...")
    dst_dir.mkdir(parents=True, exist_ok=True)
    preview_src = src_dir / "preview.jpg"
    if preview_src.is_file():
        shutil.copy2(preview_src, dst_dir / "preview.jpg")

    out_pkg = dst_dir / "scene.pkg"
    write_pkg(out_pkg, ver, new_files)

    with (dst_dir / "project.json").open("w", encoding="utf-8") as f:
        json.dump(build_project_json(codec), f, indent=2)

    size_mb = out_pkg.stat().st_size / (1024 * 1024)
    print(f"[4/4] Done! Wrote {out_pkg} ({size_mb:.1f} MiB)")
    print()
    print("Next steps:")
    print("  - In wpe-manager / GUI: reload and select 'Neuro & Evil Wallpaper (Linux Fix)'.")
    print("  - Or run via CLI:")
    print(f"      linux-wallpaperengine --screen-root <YOUR_OUTPUT> '{dst_dir}'")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Patch Steam Workshop 'Neuro & Evil Wallpaper' (3852512843) for linux-wallpaperengine."
    )
    parser.add_argument(
        "--src",
        type=Path,
        default=None,
        help="Path to the original Steam Workshop folder 3852512843 (auto-detected if omitted).",
    )
    parser.add_argument(
        "--dst",
        type=Path,
        default=None,
        help="Output folder for the patched copy (default: <src>_linux).",
    )
    parser.add_argument(
        "--codec",
        choices=("h264", "hevc", "av1"),
        default="h264",
        help="Video codec layer to keep (default: h264, most compatible).",
    )
    args = parser.parse_args()

    src_dir = args.src or find_workshop_folder()
    if src_dir is None:
        print(
            f"Error: Could not auto-detect Steam Workshop item {WORKSHOP_ITEM_ID}.\n"
            f"Make sure you are subscribed to it in Steam, or pass its path manually:\n"
            f"  python3 {Path(sys.argv[0]).name} --src /path/to/workshop/content/431960/3852512843",
            file=sys.stderr,
        )
        return 1

    src_dir = src_dir.expanduser().resolve()
    dst_dir = (args.dst.expanduser().resolve() if args.dst else src_dir.parent / f"{src_dir.name}_linux")

    if src_dir == dst_dir:
        print("Error: --dst must be different from --src so the original Steam folder stays untouched.", file=sys.stderr)
        return 1

    try:
        patch_wallpaper(src_dir, dst_dir, args.codec)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
