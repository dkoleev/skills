---
name: pixel-art-forge
description: Generate production-ready pixel-art sprites, modular UI, tiles, and PixiJS v8 animated spritesheets matched to a reference asset pack's palette, outline, and shading. Use when creating new pixel-art assets, restyling placeholders to match a reference pack, or building spritesheet atlases.
---

# Pixel Art Forge

Produce crisp, palette-locked, game-ready pixel art and PixiJS v8 spritesheets matched to a reference art pack. Works across Antigravity, Codex, Claude Code, and other coding-agent harnesses.

## 1. Extract Style From References

Run `scripts/pixel_forge.py analyze` on 2-5 representative PNGs from the reference pack (tiles, props, characters, UI) and visually inspect at least 2 of those PNGs directly.

```sh
python "<skill-dir>/scripts/pixel_forge.py" analyze <ref1.png> <ref2.png> --out style.json --swatch palette.png --max-colors 32
```

Record in your working notes (and verify against the images):
- **Palette & value ramp**: dominant darks, midtones, highlights, and accent colors in `style.json`.
- **Outline rule**: dark ink color (`#160e0f`, `#0f090e`, etc.) vs colored selout, and pixel weight (usually 1px).
- **Grid & scale**: base tile size (e.g., `32x32`), pixel density, and lighting direction.

## 2. Define the Asset Blueprint

Before generating anything, specify exact pixel geometry:
- **Canvas size (`W x H`)**: exact 1x pixel dimensions (never generate at arbitrary size and hope it fits).
- **Modular layer split**: for interactive machines/UI (cabinets, buttons, frames), separate static frame, transparent cutouts (e.g. reel windows), and animated/interactive states (`idle`, `pressed`, `hover`) into distinct assets.
- **Anchor & animation frames**: frame count, frame dimensions, and PixiJS anchor (`0.5, 1.0` for grounded props/actors, `0.5, 0.5` for icons/buttons).

## 3. Generate Raw Concept (Cross-Harness)

Use the best available image-generation path in your current harness; consult [`references/style-and-qa.md`](references/style-and-qa.md) for prompt templates.

1. **Antigravity**: invoke the `image-generator` subagent, passing the reference PNGs directly as style references, the exact hex palette from `style.json`, an orthographic flat front view, and a solid unlit chroma-key background (`#FF00FF` or another color absent from `style.json`).
2. **Codex / Claude Code / MCP**: call the host harness's native image generation tool or configured image MCP server with the same style constraints, reference descriptions/images, and chroma-key background.
3. **Offline / deterministic fallback**: when no image generator is available, build or refine a clean 1x pixel raster via Python (`Pillow`/`numpy`) or use a user-supplied concept PNG.

## 4. Process Into Production Pixel Art

Convert the raw high-res concept into crisp, grid-aligned 1x pixel art with binary alpha (`0` or `255`) and zero mixels:

```sh
python "<skill-dir>/scripts/pixel_forge.py" process raw.png --out asset.png --width <W> --height <H> --bg auto --palette style.json --despeckle
```

Key flags:
- `--bg auto|magenta|transparent|<hex>`: border flood-fill background removal (preserves matching interior pixels).
- `--mode mode|nearest|area`: `mode` (default) picks the dominant pixel per grid cell for clean hard edges; use `nearest` when the source is already pixel-aligned.
- `--palette <style.json> --palette-strength 0.85`: snaps colors perceptually toward the reference palette while preserving silhouette contrast.
- `--outline <hex>|none`: optional 1px dark outline around opaque pixels when silhouettes bleed into the game background.

For multi-frame animations or state sheets, pack frames into a horizontal strip + PixiJS v8 spritesheet JSON:

```sh
python "<skill-dir>/scripts/pixel_forge.py" pack frame-00.png frame-01.png --out sheet.png --json sheet.json --name hero-idle --animation idle --anchor-x 0.5 --anchor-y 1.0
```

## 5. Visual QA Gate

Build a 4x nearest-neighbor side-by-side contact sheet against the reference pack on the target game background:

```sh
python "<skill-dir>/scripts/pixel_forge.py" qa-sheet asset.png --refs <ref1.png> <ref2.png> --out qa.png --scale 4 --bg "#190d0c"
```

Inspect `qa.png` visually and verify every item in [`references/style-and-qa.md`](references/style-and-qa.md):
- Zero mixels or blurry anti-aliased edges; every pixel sits on the 1x grid.
- Palette, contrast, and outline weight match the reference pack.
- Binary alpha (`0` or `255`) with zero magenta/halo fringing and exact transparent cutouts where layers show through.
- Readable silhouette at 1x scale; animated frames share a stable anchor with no jitter.

If any check fails, adjust the prompt, cutout mask, or `process` flags and re-run steps 3-5 until the contact sheet passes. When wiring into PixiJS v8, set `texture.source.scaleMode = "nearest"` (or `spritesheet.textureSource.scaleMode = "nearest"`).
