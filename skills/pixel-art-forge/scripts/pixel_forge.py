#!/usr/bin/env python3
"""Deterministic pixel-art style analysis, post-processing, atlas packing, and QA sheets."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    cleaned = value.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Expected 6-digit hex color, got: {value!r}")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _luma(rgb: tuple[int, int, int]) -> float:
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _load_rgba(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")


def _extract_palette_from_images(
    paths: list[Path], max_colors: int
) -> tuple[list[dict[str, object]], str, list[dict[str, object]]]:
    color_counts: Counter[tuple[int, int, int]] = Counter()
    source_meta: list[dict[str, object]] = []

    for path in paths:
        img = _load_rgba(path)
        arr = np.asarray(img)
        opaque = arr[arr[:, :, 3] >= 128][:, :3]
        source_meta.append(
            {
                "file": path.name,
                "width": img.width,
                "height": img.height,
                "opaque_pixels": int(len(opaque)),
            }
        )
        if len(opaque) == 0:
            continue
        unique, counts = np.unique(opaque.reshape(-1, 3), axis=0, return_counts=True)
        for rgb_arr, count in zip(unique, counts):
            color_counts[(int(rgb_arr[0]), int(rgb_arr[1]), int(rgb_arr[2]))] += int(count)

    if not color_counts:
        raise ValueError("No opaque pixels found in reference images")

    # If unique colors exceed max_colors, quantize weighted samples via median cut
    if len(color_counts) <= max_colors:
        selected = color_counts.most_common(max_colors)
    else:
        # Build a compact weighted sample image for Pillow MEDIANCUT
        total = sum(color_counts.values())
        sample_pixels: list[tuple[int, int, int]] = []
        target_samples = min(total, 16384)
        for rgb, count in color_counts.items():
            reps = max(1, round((count / total) * target_samples))
            sample_pixels.extend([rgb] * reps)
        side = int(np.ceil(np.sqrt(len(sample_pixels))))
        padded = sample_pixels + [sample_pixels[-1]] * (side * side - len(sample_pixels))
        sample_img = Image.new("RGB", (side, side))
        sample_img.putdata(padded)
        quantized = sample_img.quantize(colors=max_colors, method=Image.Quantize.MEDIANCUT)
        pal_raw = quantized.getpalette() or []
        pal_colors = [
            (pal_raw[i], pal_raw[i + 1], pal_raw[i + 2])
            for i in range(0, min(len(pal_raw), max_colors * 3), 3)
        ]
        # Map original counts to nearest quantized palette color
        pal_arr = np.asarray(pal_colors, dtype=np.float32)
        mapped_counts: Counter[tuple[int, int, int]] = Counter()
        for rgb, count in color_counts.items():
            diff = pal_arr - np.asarray(rgb, dtype=np.float32)
            idx = int(np.argmin(np.sum(diff * diff, axis=1)))
            mapped_counts[pal_colors[idx]] += count
        selected = mapped_counts.most_common(max_colors)

    total_selected = sum(c for _, c in selected) or 1
    palette_entries = [
        {
            "hex": _rgb_to_hex(rgb),
            "rgb": list(rgb),
            "luma": round(_luma(rgb), 2),
            "share": round(count / total_selected, 4),
        }
        for rgb, count in sorted(selected, key=lambda item: _luma(item[0]))
    ]
    outline_hex = str(palette_entries[0]["hex"])
    return palette_entries, outline_hex, source_meta


def _save_swatch(palette_entries: list[dict[str, object]], swatch_path: Path) -> None:
    cell = 24
    cols = min(8, max(1, len(palette_entries)))
    rows = int(np.ceil(len(palette_entries) / cols))
    img = Image.new("RGBA", (cols * cell, rows * cell), (25, 13, 12, 255))
    arr = np.asarray(img).copy()
    for idx, entry in enumerate(palette_entries):
        r, g, b = entry["rgb"]  # type: ignore[misc]
        row, col = divmod(idx, cols)
        y0, y1 = row * cell, (row + 1) * cell
        x0, x1 = col * cell, (col + 1) * cell
        arr[y0:y1, x0:x1] = [int(r), int(g), int(b), 255]
    swatch_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGBA").save(swatch_path)


def cmd_analyze(args: argparse.Namespace) -> int:
    ref_paths: list[Path] = []
    for raw in args.refs:
        p = Path(raw)
        if p.is_dir():
            ref_paths.extend(sorted(p.glob("*.png")))
        elif p.exists():
            ref_paths.append(p)
        else:
            raise FileNotFoundError(f"Reference path not found: {p}")

    if not ref_paths:
        raise ValueError("No PNG files found in reference paths")

    palette_entries, outline_hex, source_meta = _extract_palette_from_images(
        ref_paths, args.max_colors
    )
    style_doc = {
        "outline_hex": outline_hex,
        "palette": palette_entries,
        "sources": source_meta,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(style_doc, indent=2) + "\n", encoding="utf-8")

    if args.swatch:
        _save_swatch(palette_entries, Path(args.swatch))

    print(
        f"Analyzed {len(ref_paths)} reference(s): {len(palette_entries)} colors, "
        f"outline={outline_hex} -> {out_path}"
    )
    return 0


def _flood_fill_border_bg(arr: np.ndarray, key_rgb: tuple[int, int, int], tolerance: int) -> np.ndarray:
    """Return boolean mask of background pixels connected to image borders."""
    h, w, _ = arr.shape
    bg_mask = np.zeros((h, w), dtype=bool)
    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3].astype(np.int32)
    key = np.asarray(key_rgb, dtype=np.int32)
    dist = np.sqrt(np.sum((rgb - key) ** 2, axis=2))
    candidate = (alpha < 128) | (dist <= tolerance)

    queue: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if candidate[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                queue.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if candidate[y, x] and not bg_mask[y, x]:
                bg_mask[y, x] = True
                queue.append((y, x))

    while queue:
        cy, cx = queue.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and candidate[ny, nx] and not bg_mask[ny, nx]:
                bg_mask[ny, nx] = True
                queue.append((ny, nx))

    return bg_mask


def _detect_border_key_color(arr: np.ndarray) -> tuple[int, int, int]:
    h, w, _ = arr.shape
    border_pixels = np.concatenate(
        [
            arr[0, :, :3],
            arr[h - 1, :, :3],
            arr[:, 0, :3],
            arr[:, w - 1, :3],
        ],
        axis=0,
    )
    # Quantize slightly to ignore JPEG/compression jitter when detecting dominant border color
    quant = (border_pixels // 8) * 8
    unique, counts = np.unique(quant, axis=0, return_counts=True)
    dominant = unique[int(np.argmax(counts))]
    return (int(dominant[0]), int(dominant[1]), int(dominant[2]))


def _downsample_mode(arr: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Downsample RGBA image to (target_w, target_h) by picking dominant opaque color per cell."""
    src_h, src_w, _ = arr.shape
    out = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    for ty in range(target_h):
        y0 = int(np.floor(ty * src_h / target_h))
        y1 = max(y0 + 1, int(np.floor((ty + 1) * src_h / target_h)))
        for tx in range(target_w):
            x0 = int(np.floor(tx * src_w / target_w))
            x1 = max(x0 + 1, int(np.floor((tx + 1) * src_w / target_w)))
            cell = arr[y0:y1, x0:x1].reshape(-1, 4)
            opaque = cell[cell[:, 3] >= 128]
            if len(opaque) < len(cell) / 2:
                continue
            # Quantize to 4-bit buckets for mode voting, then average matching pixels
            buckets = (opaque[:, :3] // 16) * 16
            unique, counts = np.unique(buckets, axis=0, return_counts=True)
            best_bucket = unique[int(np.argmax(counts))]
            matches = opaque[np.all(buckets == best_bucket, axis=1)][:, :3]
            mean_rgb = np.round(np.mean(matches, axis=0)).astype(np.uint8)
            out[ty, tx] = [mean_rgb[0], mean_rgb[1], mean_rgb[2], 255]
    return out


def _downsample_pil(img: Image.Image, target_w: int, target_h: int, mode: str) -> np.ndarray:
    resample = Image.Resampling.NEAREST if mode == "nearest" else Image.Resampling.BOX
    resized = img.resize((target_w, target_h), resample=resample)
    arr = np.asarray(resized).copy()
    alpha_mask = arr[:, :, 3] >= 128
    arr[~alpha_mask] = [0, 0, 0, 0]
    arr[alpha_mask, 3] = 255
    return arr


def _snap_to_palette(arr: np.ndarray, palette_rgb: np.ndarray, strength: float) -> np.ndarray:
    out = arr.copy()
    mask = out[:, :, 3] >= 128
    if not np.any(mask) or len(palette_rgb) == 0:
        return out
    pixels = out[mask][:, :3].astype(np.float32)
    # Weighted Euclidean RGB distance (approximates perceptual luminance sensitivity)
    weights = np.asarray([0.299, 0.587, 0.114], dtype=np.float32)
    diff = pixels[:, None, :] - palette_rgb[None, :, :]
    dist = np.sum((diff * diff) * weights[None, None, :], axis=2)
    nearest_idx = np.argmin(dist, axis=1)
    snapped = palette_rgb[nearest_idx]
    blended = np.round(pixels * (1.0 - strength) + snapped * strength).clip(0, 255).astype(np.uint8)
    out[mask, :3] = blended
    return out


def _despeckle(arr: np.ndarray) -> np.ndarray:
    """Remove isolated 1px opaque islands surrounded by 4-connected transparency."""
    out = arr.copy()
    h, w, _ = out.shape
    opaque = out[:, :, 3] >= 128
    for y in range(h):
        for x in range(w):
            if not opaque[y, x]:
                continue
            neighbors = 0
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and opaque[ny, nx]:
                    neighbors += 1
            if neighbors == 0:
                out[y, x] = [0, 0, 0, 0]
    return out


def _apply_outline(arr: np.ndarray, outline_rgb: tuple[int, int, int]) -> np.ndarray:
    """Add 1px dark outline into transparent pixels 4-adjacent to opaque pixels."""
    out = arr.copy()
    h, w, _ = out.shape
    opaque = out[:, :, 3] >= 128
    for y in range(h):
        for x in range(w):
            if opaque[y, x]:
                continue
            has_opaque_neighbor = any(
                0 <= ny < h and 0 <= nx < w and opaque[ny, nx]
                for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
            )
            if has_opaque_neighbor:
                out[y, x] = [outline_rgb[0], outline_rgb[1], outline_rgb[2], 255]
    return out


def cmd_process(args: argparse.Namespace) -> int:
    img = _load_rgba(Path(args.input))
    arr = np.asarray(img).copy()

    bg_opt = args.bg.lower()
    if bg_opt != "transparent":
        if bg_opt == "magenta":
            key_rgb = (255, 0, 255)
        elif bg_opt == "auto":
            key_rgb = _detect_border_key_color(arr)
        else:
            key_rgb = _hex_to_rgb(args.bg)
        bg_mask = _flood_fill_border_bg(arr, key_rgb, args.bg_tolerance)
        arr[bg_mask] = [0, 0, 0, 0]

    # Enforce hard binary alpha before downsampling
    arr[arr[:, :, 3] < 128] = [0, 0, 0, 0]
    arr[arr[:, :, 3] >= 128, 3] = 255

    if args.mode == "mode":
        down = _downsample_mode(arr, args.width, args.height)
    else:
        down = _downsample_pil(Image.fromarray(arr, mode="RGBA"), args.width, args.height, args.mode)

    if args.palette:
        style_doc = json.loads(Path(args.palette).read_text(encoding="utf-8"))
        palette_rgb = np.asarray([entry["rgb"] for entry in style_doc["palette"]], dtype=np.float32)
        down = _snap_to_palette(down, palette_rgb, args.palette_strength)

    if args.despeckle:
        down = _despeckle(down)

    if args.outline and args.outline.lower() != "none":
        down = _apply_outline(down, _hex_to_rgb(args.outline))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(down, mode="RGBA").save(out_path)
    print(f"Processed {args.input} -> {out_path} ({args.width}x{args.height}, mode={args.mode})")
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    frames = [_load_rgba(Path(p)) for p in args.frames]
    if not frames:
        raise ValueError("No frames provided to pack")

    fw, fh = frames[0].width, frames[0].height
    for idx, frame in enumerate(frames):
        if frame.width != fw or frame.height != fh:
            raise ValueError(
                f"Frame {idx} size {frame.width}x{frame.height} does not match frame 0 ({fw}x{fh})"
            )

    cols = args.cols if args.cols and args.cols > 0 else len(frames)
    rows = int(np.ceil(len(frames) / cols))
    sheet = Image.new("RGBA", (cols * fw, rows * fh), (0, 0, 0, 0))

    frame_entries: dict[str, dict[str, object]] = {}
    frame_names: list[str] = []
    for idx, frame in enumerate(frames):
        row, col = divmod(idx, cols)
        x, y = col * fw, row * fh
        sheet.paste(frame, (x, y))
        fname = f"{args.name}-{idx:02d}"
        frame_names.append(fname)
        frame_entries[fname] = {
            "frame": {"x": x, "y": y, "w": fw, "h": fh},
            "anchor": {"x": args.anchor_x, "y": args.anchor_y},
        }

    out_png = Path(args.out)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)

    out_json = Path(args.json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    atlas = {
        "frames": frame_entries,
        "animations": {args.animation: frame_names},
        "meta": {
            "image": out_png.name,
            "size": {"w": sheet.width, "h": sheet.height},
            "scale": "1",
        },
    }
    out_json.write_text(json.dumps(atlas, indent=2) + "\n", encoding="utf-8")
    print(f"Packed {len(frames)} frames ({fw}x{fh}) -> {out_png} + {out_json}")
    return 0


def cmd_qa_sheet(args: argparse.Namespace) -> int:
    bg_rgb = _hex_to_rgb(args.bg)
    items: list[Image.Image] = [_load_rgba(Path(p)) for p in args.generated]
    items.extend(_load_rgba(Path(p)) for p in args.refs)
    if not items:
        raise ValueError("No images provided for QA sheet")

    scale = max(1, args.scale)
    scaled = [
        img.resize((img.width * scale, img.height * scale), resample=Image.Resampling.NEAREST)
        for img in items
    ]
    pad = 16
    total_w = sum(img.width for img in scaled) + pad * (len(scaled) + 1)
    max_h = max(img.height for img in scaled) + pad * 2
    canvas = Image.new("RGBA", (total_w, max_h), (*bg_rgb, 255))

    x = pad
    for img in scaled:
        y = (max_h - img.height) // 2
        canvas.paste(img, (x, y), img)
        x += img.width + pad

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    print(f"Generated {scale}x QA contact sheet ({total_w}x{max_h}) -> {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pixel Art Forge deterministic pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Extract palette and outline color from reference PNGs")
    p_analyze.add_argument("refs", nargs="+", help="Reference PNG files or directories")
    p_analyze.add_argument("--out", required=True, help="Output style.json path")
    p_analyze.add_argument("--swatch", help="Optional output palette swatch PNG path")
    p_analyze.add_argument("--max-colors", type=int, default=32, help="Maximum palette colors")
    p_analyze.set_defaults(func=cmd_analyze)

    p_process = sub.add_parser("process", help="Clean, downsample, and palette-snap a raw concept PNG")
    p_process.add_argument("input", help="Input raw PNG path")
    p_process.add_argument("--out", required=True, help="Output 1x pixel-art PNG path")
    p_process.add_argument("--width", type=int, required=True, help="Target pixel width")
    p_process.add_argument("--height", type=int, required=True, help="Target pixel height")
    p_process.add_argument(
        "--bg",
        default="auto",
        help="Background removal mode: auto, magenta, transparent, or #RRGGBB",
    )
    p_process.add_argument("--bg-tolerance", type=int, default=36, help="Chroma-key color distance tolerance")
    p_process.add_argument("--palette", help="Optional style.json palette file")
    p_process.add_argument("--palette-strength", type=float, default=0.85, help="Palette snap strength (0..1)")
    p_process.add_argument("--outline", default="none", help="Optional 1px outline hex color or 'none'")
    p_process.add_argument("--despeckle", action="store_true", help="Remove isolated 1px opaque islands")
    p_process.add_argument(
        "--mode",
        choices=["mode", "nearest", "area"],
        default="mode",
        help="Downsampling mode",
    )
    p_process.set_defaults(func=cmd_process)

    p_pack = sub.add_parser("pack", help="Pack frames into a PixiJS v8 spritesheet PNG + JSON")
    p_pack.add_argument("frames", nargs="+", help="Ordered frame PNG paths")
    p_pack.add_argument("--out", required=True, help="Output spritesheet PNG path")
    p_pack.add_argument("--json", required=True, help="Output PixiJS JSON path")
    p_pack.add_argument("--name", required=True, help="Frame prefix name")
    p_pack.add_argument("--animation", default="idle", help="Animation name in JSON")
    p_pack.add_argument("--anchor-x", type=float, default=0.5, help="Frame anchor X")
    p_pack.add_argument("--anchor-y", type=float, default=1.0, help="Frame anchor Y")
    p_pack.add_argument("--cols", type=int, default=0, help="Columns (0 = single row)")
    p_pack.set_defaults(func=cmd_pack)

    p_qa = sub.add_parser("qa-sheet", help="Create a scaled side-by-side QA contact sheet")
    p_qa.add_argument("generated", nargs="+", help="Generated PNG(s) to inspect")
    p_qa.add_argument("--refs", nargs="+", required=True, help="Reference PNG(s) for comparison")
    p_qa.add_argument("--out", required=True, help="Output contact sheet PNG path")
    p_qa.add_argument("--scale", type=int, default=4, help="Nearest-neighbor zoom factor")
    p_qa.add_argument("--bg", default="#190d0c", help="Background hex color")
    p_qa.set_defaults(func=cmd_qa_sheet)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
