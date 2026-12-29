"""Automated tests for signkit modules and end-to-end 3MF generation.

Compatible with both ``pytest`` and ``python3 -m unittest discover -s tests -v``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import trimesh
from PIL import Image, ImageDraw
from shapely.geometry import Point

from signkit.build3mf import build3mf
from signkit.custom import (
    add_outline,
    attach_eyelets,
    pack_row,
    render_colourways_grid,
    render_plate_preview,
    stack_and_export_plate,
)
from signkit.font_preview import render_font_preview
from signkit.loader3mf import load_meshes
from signkit.sign import build_sign
from signkit.trace_art import trace_art

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIGS_DIR = REPO_ROOT / "configs"
ART_DIR = REPO_ROOT / "assets" / "art"


class SignkitTests(unittest.TestCase):
    def _assert_valid_3mf(self, path: Path, expected_slots: int) -> None:
        self.assertTrue(path.is_file(), f"Missing 3MF output: {path}")
        with zipfile.ZipFile(path, "r") as zf:
            names = set(zf.namelist())
            for required in (
                "[Content_Types].xml",
                "_rels/.rels",
                "3D/3dmodel.model",
                "3D/_rels/3dmodel.model.rels",
                "3D/Objects/object_1.model",
                "Metadata/model_settings.config",
                "Metadata/project_settings.config",
            ):
                self.assertIn(required, names, f"Missing {required} in 3MF")

            ET.fromstring(zf.read("3D/3dmodel.model"))
            ET.fromstring(zf.read("Metadata/model_settings.config"))

            ps = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
            self.assertEqual(len(ps["filament_colour"]), expected_slots)
            self.assertEqual(len(ps["flush_volumes_matrix"]), expected_slots * expected_slots)
            self.assertEqual(len(ps["flush_volumes_vector"]), expected_slots * 2)
            self.assertEqual(len(ps["filament_map"]), expected_slots)

        parts = load_meshes(path)
        self.assertEqual(len(parts), expected_slots)
        self.assertEqual([p.extruder for p in parts], list(range(1, expected_slots + 1)))

    def test_example_configs_build_cleanly(self) -> None:
        for config_name in ("example_ava.json", "emma_journal_pen.json"):
            with self.subTest(config=config_name), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                cfg_path = CONFIGS_DIR / config_name
                config = json.loads(cfg_path.read_text(encoding="utf-8"))

                result = build_sign(
                    config, config_dir=cfg_path.parent, out_dir=tmp_path, render_preview=True
                )

                self.assertEqual(result.connected_pieces, 1)
                self.assertTrue(result.watertight and all(result.watertight.values()))
                self.assertLess(abs(result.hanger_hole_x), 0.05)
                self.assertIsNotNone(result.preview_png)
                self.assertTrue(result.preview_png.is_file())
                with Image.open(result.preview_png) as img:
                    self.assertGreater(img.width, 100)
                    self.assertGreater(img.height, 100)
                self._assert_valid_3mf(result.out_3mf, expected_slots=len(result.stl_paths))

    def test_wavy_ring_touch_ring_and_3colour_remap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            config = {
                "name": "Maya",
                "font": "Pacifico-Regular.ttf",
                "ring_wave_amp": 2.0,
                "ring_wave_n": 16,
                "touch_ring": True,
                "back_close": 1.0,
                "colours": {"base": "#C5B4E3", "white": "#FFFFFF", "black": "#111111"},
                "charms": [
                    {
                        "art": "ballerina.png",
                        "width": 52,
                        "x": -55,
                        "from": "top",
                        "remap": {"accent": "base"},
                    }
                ],
                "out": "Maya_Wavy.3mf",
            }

            result = build_sign(
                config, config_dir=tmp_path, out_dir=tmp_path, render_preview=False
            )

            self.assertEqual(result.connected_pieces, 1)
            self.assertTrue(all(result.watertight.values()))
            self.assertLess(abs(result.hanger_hole_x), 0.02)
            self.assertNotIn("accent", result.stl_paths)
            self.assertEqual(set(result.stl_paths.keys()), {"base", "white", "black"})
            self._assert_valid_3mf(result.out_3mf, expected_slots=3)

    def test_flush_mode_and_xml_special_chars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            config = {
                "name": "A & B",
                "font": "Pacifico-Regular.ttf",
                "mode": "flush",
                "name_width": 135,
                "charms": [],
                "out": "AB_Flush.3mf",
            }

            result = build_sign(
                config, config_dir=tmp_path, out_dir=tmp_path, render_preview=False
            )

            self.assertEqual(result.connected_pieces, 1)
            self.assertTrue(all(result.watertight.values()))
            self.assertEqual(set(result.stl_paths.keys()), {"base", "white"})
            self._assert_valid_3mf(result.out_3mf, expected_slots=2)

    def test_name_black_and_drop_black_options(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            res_black = build_sign(
                {
                    "name": "Leo",
                    "font": "Pacifico-Regular.ttf",
                    "name_black": True,
                    "out": "Leo.3mf",
                },
                config_dir=tmp_path,
                out_dir=tmp_path,
                render_preview=False,
            )
            self.assertEqual(set(res_black.stl_paths.keys()), {"base", "white", "black"})
            self._assert_valid_3mf(res_black.out_3mf, expected_slots=3)

            res_no_black = build_sign(
                {
                    "name": "Leo",
                    "font": "Pacifico-Regular.ttf",
                    "drop_black": True,
                    "charms": [{"art": "pen2.png", "width": 42, "x": 55, "from": "bottom"}],
                    "out": "Leo_NoBlack.3mf",
                },
                config_dir=tmp_path,
                out_dir=tmp_path,
                render_preview=False,
            )
            self.assertNotIn("black", res_no_black.stl_paths)
            self._assert_valid_3mf(
                res_no_black.out_3mf, expected_slots=len(res_no_black.stl_paths)
            )

    def test_build3mf_single_colour_padding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            stl_path = tmp_path / "box.stl"
            trimesh.creation.box(extents=[10, 10, 2]).export(str(stl_path))
            out_3mf = build3mf(
                [("Solo & <1>", stl_path, "#123456")],
                tmp_path / "solo.3mf",
                title="A & B",
            )
            self._assert_valid_3mf(out_3mf, expected_slots=1)
            with zipfile.ZipFile(out_3mf, "r") as zf:
                ps = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
                self.assertEqual(ps["enable_prime_tower"], "0")

            dual_3mf = build3mf(
                [("Slot 1", stl_path, "#123456"), ("Slot 2", stl_path, "#FFFFFF")],
                tmp_path / "dual.3mf",
                title="Dual",
            )
            with zipfile.ZipFile(dual_3mf, "r") as zf:
                ps2 = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
                self.assertEqual(ps2["enable_prime_tower"], "1")

    def test_trace_art_preserve_holes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            donut_path = Path(tmp) / "donut.png"
            im = Image.new("RGB", (512, 512), (187, 187, 187))
            draw = ImageDraw.Draw(im)
            # Outer black ring + sky-blue body + large grey cutout hole in the middle
            draw.ellipse((76, 76, 436, 436), fill=(8, 8, 8))
            draw.ellipse((104, 104, 408, 408), fill=(111, 175, 222))
            draw.ellipse((176, 176, 336, 336), fill=(8, 8, 8))
            draw.ellipse((200, 200, 312, 312), fill=(187, 187, 187))
            im.save(donut_path)

            filled = trace_art(donut_path, width_mm=40.0)
            self.assertEqual(len(filled["sil"].interiors), 0)

            open_cutout = trace_art(donut_path, width_mm=40.0, preserve_holes_min_mm2=3.0)
            self.assertEqual(len(open_cutout["sil"].interiors), 1)
            self.assertLess(open_cutout["sil"].area, filled["sil"].area)

    def test_preview_only_skips_3mf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg_path = CONFIGS_DIR / "example_ava.json"
            config = json.loads(cfg_path.read_text(encoding="utf-8"))
            res = build_sign(
                config,
                config_dir=cfg_path.parent,
                out_dir=tmp_path,
                preview_only=True,
            )
            self.assertIsNotNone(res.preview_png)
            self.assertTrue(res.preview_png.is_file())
            self.assertFalse(res.out_3mf.exists())
            self.assertEqual(res.stl_paths, {})

    def test_custom_primitives_and_multiplate_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            disc = Point(0, 0).buffer(14.0, resolution=48)
            charm1 = attach_eyelets(add_outline(disc, width_mm=1.0, name="badge_a"), top_x=0.0)
            charm2 = attach_eyelets(add_outline(disc, width_mm=1.0, name="badge_b"), top_x=0.0)
            self.assertIn("top_eye", charm1)
            self.assertGreater(charm1["black"].area, 20.0)
            self.assertGreater(charm1["base"].area, 100.0)

            placed = pack_row([charm1, charm2], y_center=0.0, gap=10.0)
            res = stack_and_export_plate(
                placed,
                slot_specs=[
                    ("base", "1_Pink", "#F4B6C8", 0.0, 2.0),
                    ("black", "2_Black", "#181818", 2.0, 2.6),
                ],
                out_3mf=tmp_path / "custom_dual.3mf",
                title="Custom Dual",
                stl_prefix="dual",
            )
            self.assertTrue(all(res.watertight.values()))
            self.assertIsNotNone(res.prime_tower)
            self._assert_valid_3mf(res.out_3mf, expected_slots=2)

            # Standalone 1-colour plate should disable prime tower automatically
            solo_res = stack_and_export_plate(
                [placed[0]],
                slot_specs=[("base", "1_Pink", "#F4B6C8", 0.0, 2.4)],
                out_3mf=tmp_path / "custom_solo.3mf",
                title="Custom Solo",
                stl_prefix="solo",
            )
            self.assertTrue(all(solo_res.watertight.values()))
            self.assertIsNone(solo_res.prime_tower)
            self._assert_valid_3mf(solo_res.out_3mf, expected_slots=1)

            plate_png = render_plate_preview(placed, tmp_path / "plate.png", tower=res.prime_tower)
            self.assertTrue(plate_png.is_file())
            grid_png = render_colourways_grid(
                placed,
                [
                    ("Pink", {"base": "#F4B6C8", "black": "#181818"}),
                    ("Purple", {"base": "#C7B2E3", "black": "#181818"}),
                ],
                tmp_path / "grid.png",
            )
            self.assertTrue(grid_png.is_file())

    def test_trace_art_and_whiten_black(self) -> None:
        traced = trace_art(ART_DIR / "ballerina.png", width_mm=55.0)
        x0, _, x1, _ = traced["sil"].bounds
        self.assertLess(abs((x1 - x0) - 55.0), 0.5)
        self.assertGreater(traced["sil"].area, 100.0)

        traced_whitened = trace_art(ART_DIR / "pen2.png", width_mm=45.0, whiten_black=15)
        self.assertGreater(traced_whitened["sil"].area, 50.0)

        with tempfile.TemporaryDirectory() as tmp:
            blank_path = Path(tmp) / "blank.png"
            Image.new("RGB", (64, 64), (187, 187, 187)).save(blank_path)
            with self.assertRaisesRegex(ValueError, "No foreground"):
                trace_art(blank_path, width_mm=50.0)

    def test_font_preview_bundled_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_png, count = render_font_preview(
                "Ava", Path(tmp) / "fonts.png", include_system=False
            )
            self.assertTrue(out_png.is_file())
            self.assertGreaterEqual(count, 2)

    def test_cli_help(self) -> None:
        for script in (
            "signkit/sign.py",
            "signkit/font_preview.py",
            "signkit/trace_art.py",
            "signkit/loader3mf.py",
        ):
            with self.subTest(script=script):
                proc = subprocess.run(
                    [sys.executable, str(REPO_ROOT / script), "--help"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("usage:", proc.stdout.lower())


if __name__ == "__main__":
    unittest.main()
