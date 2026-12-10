#!/usr/bin/env python3
"""Unit tests for pixel_forge.py."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import pixel_forge


class PixelForgeTests(unittest.TestCase):
    def test_analyze_process_pack_and_qa_sheet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Create a tiny 4x4 reference sprite with 2 colors + transparent corner
            ref_path = root / "ref.png"
            ref = np.zeros((4, 4, 4), dtype=np.uint8)
            ref[:, :] = [22, 14, 15, 255]
            ref[1:3, 1:3] = [211, 141, 96, 255]
            ref[0, 0] = [0, 0, 0, 0]
            Image.fromarray(ref, mode="RGBA").save(ref_path)

            style_path = root / "style.json"
            swatch_path = root / "swatch.png"
            rc = pixel_forge.main(
                ["analyze", str(ref_path), "--out", str(style_path), "--swatch", str(swatch_path)]
            )
            self.assertEqual(rc, 0)
            style = json.loads(style_path.read_text(encoding="utf-8"))
            self.assertEqual(style["outline_hex"], "#160e0f")
            self.assertTrue(swatch_path.exists())

            # 2. Create a 16x16 raw image with magenta border + 8x8 orange center + isolated speckle
            raw_path = root / "raw.png"
            raw = np.full((16, 16, 4), [255, 0, 255, 255], dtype=np.uint8)
            raw[4:12, 4:12] = [210, 140, 95, 255]
            raw[0, 15] = [210, 140, 95, 255]  # corner speckle (removed after downsample if isolated)
            Image.fromarray(raw, mode="RGBA").save(raw_path)

            proc_path = root / "proc.png"
            rc = pixel_forge.main(
                [
                    "process",
                    str(raw_path),
                    "--out",
                    str(proc_path),
                    "--width",
                    "4",
                    "--height",
                    "4",
                    "--bg",
                    "magenta",
                    "--palette",
                    str(style_path),
                    "--palette-strength",
                    "1.0",
                    "--despeckle",
                ]
            )
            self.assertEqual(rc, 0)
            proc = np.asarray(Image.open(proc_path).convert("RGBA"))
            self.assertEqual(proc.shape, (4, 4, 4))
            # Center should be opaque and snapped to #d38d60 (211, 141, 96)
            self.assertEqual(tuple(proc[1, 1]), (211, 141, 96, 255))
            # Outer border should be transparent
            self.assertEqual(proc[0, 0, 3], 0)
            # Alpha should be strictly binary
            self.assertTrue(set(np.unique(proc[:, :, 3])).issubset({0, 255}))

            # 3. Pack two frames into a PixiJS v8 atlas
            sheet_png = root / "sheet.png"
            sheet_json = root / "sheet.json"
            rc = pixel_forge.main(
                [
                    "pack",
                    str(proc_path),
                    str(proc_path),
                    "--out",
                    str(sheet_png),
                    "--json",
                    str(sheet_json),
                    "--name",
                    "prop",
                    "--animation",
                    "idle",
                ]
            )
            self.assertEqual(rc, 0)
            atlas = json.loads(sheet_json.read_text(encoding="utf-8"))
            self.assertEqual(atlas["meta"]["size"], {"w": 8, "h": 4})
            self.assertEqual(atlas["animations"]["idle"], ["prop-00", "prop-01"])

            # 4. Generate 4x QA sheet
            qa_path = root / "qa.png"
            rc = pixel_forge.main(
                [
                    "qa-sheet",
                    str(proc_path),
                    "--refs",
                    str(ref_path),
                    "--out",
                    str(qa_path),
                    "--scale",
                    "4",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(qa_path.exists())


if __name__ == "__main__":
    unittest.main()
