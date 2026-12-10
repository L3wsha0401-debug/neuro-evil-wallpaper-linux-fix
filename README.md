# Neuro & Evil Wallpaper — `linux-wallpaperengine` Day/Night Fix

A zero-dependency Python patcher that fixes the black screen on the **"Neuro & Evil Wallpaper"** Steam Workshop item (`3852512843`, illustrated & animated by **Daikazoku63**) when running under [`linux-wallpaperengine`](https://github.com/Almamu/linux-wallpaperengine) on Linux (Wayland / X11).

> **Note on Assets:** This repository contains **only** the patcher script and shader code. No artwork, textures, or video files are redistributed. You must own Wallpaper Engine and subscribe to Workshop item `3852512843` on Steam.

---

## Why is it a black screen on Linux?

In the original `scene.pkg`, both 4K video layers (`day` and `night`) start with `"visible": false`, and a separate `Day/Night Controller` object (`id: 32`) runs a SceneScript using `getVideoTexture()` to enable them and drive the wipe transition.

`linux-wallpaperengine` currently skips that controller object (`Unknown object type: 32`) and does not execute SceneScripts on shader constants or layer visibility — so both layers stay hidden forever.

## How this fix works

1. Reads your locally downloaded `scene.pkg` (the original Steam Workshop folder is **never modified**).
2. Creates a patched copy next to it (`3852512843_linux`), keeping only one video codec (`h264` by default, or `hevc` / `av1`) to cut size from ~530 MiB down to ~200 MiB.
3. Enables both `day` and `night` layers so they decode synchronously with hardware acceleration (VA-API / NVDEC).
4. Moves the entire Day/Night state machine **into the original GPU fragment shader (`neuro_evil_daynight_wipe.frag`)**, using `linux-wallpaperengine`'s built-in `g_Daytime` and `g_Time` uniforms — preserving the artist's exact right-to-left wipe curve!
5. Binds all user properties cleanly so they work in GUIs like `wpe-manager` and via `--set-property`:
   - **Day/Night Mode:** `Clock (Real Time)` (default), `Auto Cycle`, `Always Day`, `Always Night`
   - **Sunrise / Sunset hour** (`0–24`, default `7` / `19`)
   - **Minutes per scene** & **Transition seconds** (for `Auto Cycle` mode)

---

## Usage

Make sure you have Python 3 and Wallpaper Engine Workshop item `3852512843` downloaded via Steam.

```bash
git clone https://github.com/L3wsha0401-debug/neuro-evil-wallpaper-linux-fix.git
cd neuro-evil-wallpaper-linux-fix
python3 patch_wallpaper.py
```

The script automatically searches all Steam libraries (including Flatpak Steam and secondary drives from `libraryfolders.vdf`) and creates `3852512843_linux` right next to `3852512843`.

### Optional flags

```bash
# Use HEVC or AV1 instead of H.264 (smaller file if your GPU supports it):
python3 patch_wallpaper.py --codec av1

# Specify a custom Steam Workshop path manually:
python3 patch_wallpaper.py --src /path/to/steamapps/workshop/content/431960/3852512843
```

### Running the patched wallpaper

- **GUI (`wpe-manager` / `wallpaperengine-gui`):** Refresh your library and pick **`Neuro & Evil Wallpaper (Linux Fix)`**.
- **CLI:**
  ```bash
  linux-wallpaperengine --screen-root HDMI-A-1 /path/to/431960/3852512843_linux

  # Force a mode or custom hours via CLI:
  linux-wallpaperengine --screen-root HDMI-A-1 --set-property daynightmode=cycle --set-property cycleminutes=5 /path/to/431960/3852512843_linux
  ```
  *(On **Niri**, add `--layer background` and `layer-rule { match namespace="^linux-wallpaperengine$"; place-within-backdrop true; }` so the wallpaper behaves cleanly in Overview).*

---

## Credits

- Original artwork & animation: **Daikazoku63** (Steam Workshop ID `3852512843`).
- Linux backend: [`Almamu/linux-wallpaperengine`](https://github.com/Almamu/linux-wallpaperengine).
- Patcher & GLSL clock/cycle adaptation: MIT License.
