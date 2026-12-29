#!/usr/bin/env python3
"""Config-driven multi-colour name sign / door hanger generator for Bambu Lab AMS printers.

Usage:
    python3 signkit/sign.py config.json [--slice] [--out-dir DIR] [--no-preview]

Outputs (written next to the config file unless --out-dir is given):
    - part_{base,white,black,accent}.stl
    - <out>.3mf
    - <out>_preview.png

See references/config-reference.md for the full JSON configuration schema.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:
    from signkit.build3mf import build3mf
    from signkit.custom import ensure_writable_mplconfigdir
    from signkit.trace_art import trace_art
except ImportError:
    from build3mf import build3mf
    from custom import ensure_writable_mplconfigdir
    from trace_art import trace_art

ensure_writable_mplconfigdir()

import manifold3d as m3
import numpy as np
import trimesh
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

ASSETS_DIR = (HERE.parent / "assets") if (HERE.parent / "assets").is_dir() else (HERE / "_assets")
FONTS_DIR = ASSETS_DIR / "fonts"
ART_DIR = ASSETS_DIR / "art"

DEFAULT_COLOURS = {
    "base": "#9FC5E8",
    "white": "#FFFFFF",
    "black": "#111111",
    "accent": "#F4B6C8",
}

SLOT_LABELS = {
    "base": "Base colour (ring+backing)",
    "white": "White",
    "black": "Black",
    "accent": "Accent",
}

PLA_DENSITY_G_CM3 = 1.24


@dataclass
class BuildResult:
    """Summary of a completed sign build."""

    out_3mf: Path
    preview_png: Path | None
    stl_paths: dict[str, Path]
    connected_pieces: int
    watertight: dict[str, bool]
    prime_tower: tuple[float, float]
    hanger_hole_x: float


def _polygons(geom) -> list[Polygon]:
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    return [g for g in geoms if g.geom_type == "Polygon" and not g.is_empty]


def _extrude(geom, z0: float, z1: float) -> list[m3.Manifold]:
    height = z1 - z0
    if height <= 0:
        return []
    solids: list[m3.Manifold] = []
    for poly in _polygons(geom):
        if poly.area < 0.05:
            continue
        oriented = orient(poly, 1.0)
        contours = [list(oriented.exterior.coords[:-1])] + [
            list(hole.coords[:-1]) for hole in oriented.interiors
        ]
        solid = m3.Manifold.extrude(m3.CrossSection(contours), height).translate([0, 0, z0])
        solids.append(solid)
    return solids


def _resolve_art_path(raw_path: str, config_dir: Path) -> Path:
    """Look up charm art relative to the config folder first, then bundled assets/art/."""
    candidate = Path(raw_path)
    if candidate.is_absolute() and candidate.is_file():
        return candidate
    rel_to_config = config_dir / candidate
    if rel_to_config.is_file():
        return rel_to_config
    bundled = ART_DIR / candidate.name
    if bundled.is_file():
        return bundled
    raise FileNotFoundError(
        f"Charm art not found: {raw_path!r} (checked {rel_to_config} and {bundled})"
    )


def _resolve_font_path(raw_font: str, config_dir: Path) -> Path:
    """Look up a font file directly, relative to config_dir, or in bundled assets/fonts/."""
    candidate = Path(raw_font)
    for path in (candidate, config_dir / candidate, FONTS_DIR / candidate.name):
        if path.is_file():
            return path
    available = ", ".join(sorted(p.name for p in FONTS_DIR.glob("*.ttf")))
    raise FileNotFoundError(
        f"Font not found: {raw_font!r}. Bundled fonts in {FONTS_DIR}: {available}"
    )


def _build_name_polygon(name: str, font_path: Path, target_width: float, boldness: float):
    """Build a centred Shapely polygon for ``name`` using non-zero winding."""
    tp = TextPath((0, 0), name, size=10, prop=FontProperties(fname=str(font_path)))
    contours = [poly for poly in tp.to_polygons() if len(poly) >= 3]
    if not contours:
        raise ValueError(f"Font {font_path.name} produced no glyph contours for {name!r}.")

    def _signed_area(pts: np.ndarray) -> float:
        return 0.5 * float(
            np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1])
        )

    # Non-zero winding avoids cutting notches where script letters overlap at joins.
    largest = max(contours, key=lambda pts: abs(_signed_area(pts)))
    outer_sign = np.sign(_signed_area(largest))
    outers = [Polygon(p).buffer(0) for p in contours if np.sign(_signed_area(p)) == outer_sign]
    holes = [Polygon(p).buffer(0) for p in contours if np.sign(_signed_area(p)) != outer_sign]
    nm = unary_union(outers).difference(unary_union(holes) if holes else Polygon())

    raw_width = nm.bounds[2] - nm.bounds[0]
    if raw_width <= 0:
        raise ValueError(f"Degenerate text bounds for {name!r} in {font_path.name}.")

    if boldness:
        nm = nm.buffer(boldness / (target_width / raw_width), join_style=1)

    x0, y0, x1, y1 = nm.bounds
    return affinity.translate(nm, -(x0 + x1) / 2.0, -(y0 + y1) / 2.0)


def _make_ring_circle(radius: float, wave_amp: float, wave_n: int) -> Polygon:
    """Plain circle or mirror-symmetric scalloped ring with a crest at 12 o'clock."""
    if not wave_amp:
        return Point(0, 0).buffer(radius, resolution=128)
    theta = np.linspace(0, 2 * np.pi, 1440, endpoint=False)
    # Phase aligns a wave CREST at theta = pi/2 (12 o'clock) so the hanger lug is centred.
    r_wave = radius + wave_amp * np.sin(wave_n * (theta - np.pi / 2) + np.pi / 2)
    return Polygon(np.column_stack([r_wave * np.cos(theta), r_wave * np.sin(theta)]))


def _render_preview(
    out_png: Path,
    base_ring,
    base_back,
    name_vis,
    placed_charms: list[dict[str, Any]],
    colours: dict[str, str],
    name_black: bool,
) -> Path:
    """Render a top-down coloured preview PNG using compound PathPatches so holes show."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MplPath

    fig, ax = plt.subplots(figsize=(9, 9), facecolor="#dddddd")

    def _draw(geom, colour: str) -> None:
        for poly in _polygons(geom):
            verts: list[tuple[float, float]] = []
            codes: list[int] = []
            for ring in [poly.exterior] + list(poly.interiors):
                xy = list(ring.coords)
                verts.extend(xy)
                codes.extend(
                    [MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY]
                )
            ax.add_patch(PathPatch(MplPath(verts, codes), fc=colour, ec="none"))

    _draw(base_ring, colours["base"])
    _draw(base_back, colours["base"])
    _draw(name_vis, colours["black"] if name_black else colours["white"])
    for charm in placed_charms:
        _draw(charm["sil"], colours["black"])
        for layer_key in ("base", "accent", "white", "black"):
            _draw(charm[layer_key], colours[layer_key])

    ax.autoscale()
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(out_png, dpi=80)
    plt.close(fig)
    return out_png


def find_bambu_studio() -> str | None:
    """Locate the Bambu Studio executable via BAMBU_STUDIO env var or standard install paths."""
    candidates: list[str] = []
    env_bin = os.environ.get("BAMBU_STUDIO", "")
    if env_bin:
        candidates.append(env_bin)
    candidates.extend(glob.glob("/Applications/Bambu*.app/Contents/MacOS/Bambu*"))
    for env_var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(env_var, "")
        if base:
            candidates.extend(glob.glob(os.path.join(base, "Bambu Studio", "bambu-studio.exe")))
            candidates.extend(glob.glob(os.path.join(base, "Bambu Studio", "BambuStudio.exe")))
    for name in ("BambuStudio", "bambu-studio"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((c for c in candidates if c and os.path.exists(c)), None)


def slice_check(threemf_path: Path) -> bool:
    """Slice a generated 3MF with Bambu Studio CLI and print colour changes, weight, and time."""
    exe = find_bambu_studio()
    if not exe:
        print(
            "slice SKIPPED: Bambu Studio executable not found "
            "(install Bambu Studio or set BAMBU_STUDIO=/path/to/BambuStudio)"
        )
        return False

    with tempfile.TemporaryDirectory(prefix="signkit_slice_") as tmp_dir:
        sliced_3mf = Path(tmp_dir) / "sliced.3mf"
        proc = subprocess.run(
            [exe, "--allow-newer-file", "--slice", "1", "--export-3mf", str(sliced_3mf), str(threemf_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        if not sliced_3mf.is_file():
            print(f"slice FAILED (exit {proc.returncode}): {proc.stdout[-300:]}")
            return False

        try:
            with zipfile.ZipFile(sliced_3mf, "r") as zf:
                gcode = zf.read("Metadata/plate_1.gcode").decode("utf-8", errors="replace")
            changes = max(0, len(re.findall(r"^M620 S\d+A", gcode, re.MULTILINE)) - 1)
            weight_m = re.search(r"; total filament weight \[g\] : .*", gcode)
            time_m = re.search(r"; model printing time.*", gcode)
            weight_str = weight_m.group(0) if weight_m else "weight N/A"
            time_str = time_m.group(0) if time_m else "time N/A"
            has_conflict = "conflict" in (proc.stdout + proc.stderr).lower()
            print(
                f"slice OK: filament changes {changes} | {weight_str} | {time_str} "
                f"| conflicts {has_conflict}"
            )
            return not has_conflict
        except Exception as exc:
            print(f"slice FAILED: {exc} {proc.stdout[-300:]}")
            return False


def build_sign(
    config: dict[str, Any],
    config_dir: Path,
    out_dir: Path | None = None,
    render_preview: bool = True,
    preview_only: bool = False,
) -> BuildResult:
    """Generate STL parts, a multi-colour Bambu Studio 3MF, and an optional preview PNG.

    When ``preview_only=True``, skips 3D extrusion and 3MF export to render the coloured
    2D preview PNG quickly for font/layout/colourway iteration.
    """
    if "name" not in config or not str(config["name"]).strip():
        raise ValueError("Config must include a non-empty 'name' field.")

    name = str(config["name"])
    mode = str(config.get("mode", "stacked"))
    if mode not in ("stacked", "flush"):
        raise ValueError(f"Unsupported mode {mode!r}; expected 'stacked' or 'flush'.")

    output_dir = (out_dir or config_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    font_path = _resolve_font_path(config.get("font", "Pacifico-Regular.ttf"), config_dir)

    ring_inches = float(config.get("ring_inches", 0))
    r_out = ring_inches * 25.4 / 2.0 if ring_inches else float(config.get("ring_r_out", 88.0))
    # K scales XY ring-relative defaults proportionally; Z heights are never scaled.
    k_scale = r_out / 88.0

    ring_width = float(config.get("ring_width", 8.0 * k_scale))
    lug_r = float(config.get("lug_r", 9.0 * k_scale))
    hole_r = float(config.get("hole_r", 3.5 * k_scale))
    h_ring = float(config.get("h_ring", 3.0))
    h_backing = float(config.get("h_backing", 2.0))
    h_art = float(config.get("h_art", 0.8))
    backing_offset = float(config.get("backing", 2.0))
    charm_gap = float(config.get("gap", 1.2))
    boldness = float(config.get("boldness", 0.8))
    name_width = float(config.get("name_width", 150.0 * k_scale))
    name_dy = float(config.get("name_dy", -3.0 * k_scale))
    name_dx = float(config.get("name_dx", 0.0))
    wave_amp = float(config.get("ring_wave_amp", 0.0)) * k_scale
    wave_n = int(config.get("ring_wave_n", 16))
    touch_ring = bool(config.get("touch_ring", False))
    back_close = float(config.get("back_close", 4.0))
    name_black = bool(config.get("name_black", False))
    drop_black = bool(config.get("drop_black", False))
    walls = int(config.get("walls", 3))
    bed_size = float(config.get("bed_size", 256.0))
    colours = {**DEFAULT_COLOURS, **config.get("colours", {})}
    charms_cfg = list(config.get("charms", []))
    out_name = str(config.get("out", f"{name}_Sign.3mf"))
    out_3mf = output_dir / out_name

    # ---- 1. Name geometry ----
    base_name = _build_name_polygon(name, font_path, name_width, boldness)
    r_in = r_out - ring_width

    def _circ(radius: float) -> Polygon:
        return _make_ring_circle(radius, wave_amp, wave_n)

    def _fit_name(scale: float):
        return affinity.translate(
            affinity.scale(base_name, scale, scale, origin=(0, 0)), 0, name_dy
        )

    scale = name_width / (base_name.bounds[2] - base_name.bounds[0])
    name_geom = _fit_name(scale)
    inner_fit = _circ(r_in + 0.5)
    while not name_geom.buffer(backing_offset).within(inner_fit):
        scale *= 0.97
        name_geom = _fit_name(scale)

    if touch_ring:
        ring_in = _circ(r_in)
        ring_mid = _circ(r_in + ring_width * 0.6)

        def _ends_touch(geom) -> bool:
            bk = geom.buffer(backing_offset)
            return all(
                bk.intersection(
                    box(0 if sx > 0 else -999, -999, 999 if sx > 0 else 0, 999)
                )
                .difference(ring_in)
                .area
                > 0
                for sx in (-1, 1)
            )

        while (
            not _ends_touch(name_geom)
            and name_geom.buffer(backing_offset).within(ring_mid)
            and scale < name_width * 3
        ):
            scale *= 1.003
            name_geom = _fit_name(scale)
        print(f"touch_ring: name scale {round(scale, 3)} ends touch: {_ends_touch(name_geom)}")

    if name_dx:
        name_geom = affinity.translate(name_geom, name_dx, 0)

    print(
        f'name "{name}" width {name_geom.bounds[2] - name_geom.bounds[0]:.1f} mm '
        f"height {name_geom.bounds[3] - name_geom.bounds[1]:.1f} mm"
    )

    # ---- 2. Backing + ring + centred hanger lug ----
    b0 = name_geom.buffer(backing_offset, join_style=1)
    counters = unary_union([Polygon(r) for p in _polygons(b0) for r in p.interiors])
    backing = (
        name_geom.buffer(backing_offset + back_close, join_style=1)
        .buffer(-back_close, join_style=1)
        .difference(counters)
        .union(b0)
    )

    ring = _circ(r_out).difference(_circ(r_in))
    lug_y = r_out + wave_amp + lug_r - 5.0
    lug = Point(0, lug_y).buffer(lug_r, resolution=64)
    ring = unary_union([ring, lug]).difference(Point(0, lug_y).buffer(hole_r, resolution=48))

    if wave_amp != 0 and abs(ring.bounds[0] + ring.bounds[2]) >= 0.5:
        raise AssertionError(f"Wavy ring is not centred horizontally: bounds={ring.bounds}")

    lug_holes = [
        r for p in _polygons(ring) for r in p.interiors if Polygon(r).centroid.y > r_out * 0.9
    ]
    hanger_hole_x = float(Polygon(lug_holes[0]).centroid.x) if lug_holes else float("nan")
    print(f"hanger hole centre x={hanger_hole_x:.3f} mm (must be 0), crest at top")

    if touch_ring:
        ring_in = _circ(r_in)
        ring_band = _circ(r_out).difference(ring_in)
        for sx in (-1, 1):
            end_part = name_geom.intersection(
                box(0 if sx > 0 else -999, -999, 999 if sx > 0 else 0, 999)
            )
            dist = end_part.distance(ring_band)
            if dist > 0:
                p_a, p_b = nearest_points(end_part, ring_band)
                backing = unary_union([backing, LineString([p_a, p_b]).buffer(backing_offset + 0.5)])
                print(f"bridged name end to ring, gap {dist:.2f} mm")

    # ---- 3. Charms ----
    placed_charms: list[dict[str, Any]] = []
    for charm_cfg in charms_cfg:
        art_file = _resolve_art_path(charm_cfg["art"], config_dir)
        traced = trace_art(
            art_file,
            float(charm_cfg["width"]),
            remap=charm_cfg.get("remap"),
            whiten_black=int(charm_cfg.get("whiten_black", 0)),
            preserve_holes_min_mm2=charm_cfg.get("preserve_holes_min_mm2"),
            smooth_px=charm_cfg.get("smooth_px"),
        )
        if charm_cfg.get("mirror"):
            traced = {
                k: affinity.scale(v, -1, 1, origin=(0, 0)) for k, v in traced.items()
            }
        cx = float(charm_cfg["x"])
        if "y" in charm_cfg:
            cy = float(charm_cfg["y"])
        else:
            from_top = charm_cfg.get("from", "top") == "top"
            cy = 100.0 if from_top else -100.0
            step = -0.25 if from_top else 0.25
            while affinity.translate(traced["sil"], cx, cy).distance(name_geom) >= charm_gap:
                cy += step
                if abs(cy) > 130.0:
                    raise SystemExit(
                        f"charm {charm_cfg['art']}: no placement found, specify explicit x/y"
                    )
        placed = {k: affinity.translate(v, cx, cy) for k, v in traced.items()}
        placed_charms.append(placed)
        print(
            f"charm {art_file.name} at ({cx},{cy:.1f}) "
            f"gap to name {placed['sil'].distance(name_geom):.2f} mm"
        )

    charms_union = unary_union([p["sil"] for p in placed_charms]) if placed_charms else Polygon()

    # ---- 4. Connectivity: ensure single connected piece ----
    whole = unary_union([ring, backing, charms_union]).buffer(0.01)
    for _ in range(6):
        pieces = sorted(_polygons(whole), key=lambda p: -p.area)
        if len(pieces) < 2:
            break
        main_piece = pieces[0]
        for stray in pieces[1:]:
            p_a, p_b = nearest_points(stray, main_piece)
            print("bridging stray piece at", [round(v, 1) for v in p_a.coords[0]])
            backing = unary_union([backing, LineString([p_a, p_b]).buffer(2.5)])
        whole = unary_union([ring, backing, charms_union]).buffer(0.01)

    connected_pieces = len(_polygons(whole))
    print(f"connected pieces: {connected_pieces}")

    # ---- 5. Build 3D colour bands (or return early in preview-only mode) ----
    name_vis = name_geom.difference(charms_union)
    base_ring = ring.difference(charms_union)
    base_back = backing.difference(charms_union).difference(base_ring)

    if preview_only:
        preview_name = re.sub(r"\.3mf$", "", out_name, flags=re.IGNORECASE) + "_preview.png"
        preview_path = _render_preview(
            output_dir / preview_name,
            base_ring,
            base_back,
            name_vis,
            placed_charms,
            colours,
            name_black,
        )
        print(f"preview-only {preview_path} (skipped 3D extrusion and 3MF export)")
        return BuildResult(
            out_3mf=out_3mf,
            preview_png=preview_path,
            stl_paths={},
            connected_pieces=connected_pieces,
            watertight={},
            prime_tower=(6.0, 6.0),
            hanger_hole_x=hanger_hole_x,
        )

    bands = {"white": 0.6, "black": 0.4, "accent": 0.4, **config.get("bands", {})}
    parts_solids: dict[str, list[m3.Manifold]] = {
        k: [] for k in ("base", "white", "black", "accent")
    }

    if mode == "stacked":
        # Bottom-to-top colour bands: each colour owns its height band -> (colours - 1) swaps.
        z1 = h_ring
        z2 = z1 + float(bands["white"])
        z3 = z2 + float(bands["black"])
        z4 = z3 + float(bands["accent"])

        parts_solids["base"].extend(_extrude(unary_union([ring, backing, charms_union]), 0.0, z1))
        white_geoms = [name_vis]
        black_geoms = [name_vis] if name_black else []
        accent_geoms: list[Any] = []

        for charm in placed_charms:
            inner = unary_union([charm["white"], charm["accent"], charm["base"]])
            uncovered = charm["sil"].difference(inner)
            blk_all = unary_union([charm["black"], uncovered]).intersection(charm["sil"])
            charm["blk_all"] = blk_all
            white_geoms.append(unary_union([charm["white"], charm["accent"], blk_all]))
            black_geoms.append(unary_union([blk_all, charm["accent"]]))
            accent_geoms.append(charm["accent"])

        if drop_black:
            z3 = z2
            z4 = z3 + float(bands["accent"])
            black_geoms = []

        parts_solids["white"].extend(_extrude(unary_union(white_geoms), z1, z2))
        if black_geoms:
            parts_solids["black"].extend(_extrude(unary_union(black_geoms), z2, z3))
        if accent_geoms:
            parts_solids["accent"].extend(_extrude(unary_union(accent_geoms), z3, z4))
    else:
        parts_solids["base"].extend(
            _extrude(base_ring, 0.0, h_ring) + _extrude(base_back, 0.0, h_backing)
        )
        parts_solids["white"].extend(_extrude(name_vis, h_backing, h_ring))
        for charm in placed_charms:
            parts_solids["black"].extend(_extrude(charm["sil"], 0.0, h_ring))
            for colour_key in ("black", "white", "base", "accent"):
                parts_solids[colour_key].extend(_extrude(charm[colour_key], h_ring, h_ring + h_art))

    # ---- 6. Export clean manifold STLs per active colour ----
    slots: list[tuple[str, Path, str]] = []
    stl_paths: dict[str, Path] = {}
    watertight_map: dict[str, bool] = {}

    for colour_key, manifolds in parts_solids.items():
        if not manifolds:
            continue
        unioned = m3.Manifold.batch_boolean(manifolds, m3.OpType.Add)
        mesh_data = unioned.to_mesh()
        tm = trimesh.Trimesh(mesh_data.vert_properties[:, :3], mesh_data.tri_verts, process=True)
        if not tm.is_watertight:
            # Drop degenerate zero-volume slivers caused by touching vertices.
            components = tm.split(only_watertight=False)
            kept = [c for c in components if abs(c.volume) > 0.5]
            if kept and len(kept) < len(components):
                tm = trimesh.util.concatenate(kept)

        stl_path = output_dir / f"part_{colour_key}.stl"
        tm.export(str(stl_path))
        stl_paths[colour_key] = stl_path
        watertight_map[colour_key] = bool(tm.is_watertight)
        slots.append((colour_key, stl_path, colours[colour_key]))
        mass_g = tm.volume / 1000.0 * PLA_DENSITY_G_CM3
        print(
            f"{colour_key:6s} watertight={tm.is_watertight} "
            f"z={tm.bounds[0][2]:.1f}..{tm.bounds[1][2]:.1f} ~{mass_g:.1f} g"
        )

    # ---- 7. Bed fit + prime tower placement ----
    bx0, by0, bx1, by1 = whole.bounds
    max_span = bed_size - 6.0
    if max(bx1 - bx0, by1 - by0) > max_span:
        raise SystemExit(
            f"sign is {bx1 - bx0:.0f} x {by1 - by0:.0f} mm: too big for the {bed_size:.0f} mm bed; "
            "reduce ring_r_out / name_width / charms"
        )

    bed_mid = bed_size / 2.0
    solid_on_bed = affinity.translate(
        unary_union([ring, backing, charms_union]), bed_mid, bed_mid
    ).buffer(3.0)
    tower_corners = (
        (6, 6),
        (6, bed_size - 37),
        (bed_size - 80, 6),
        (bed_size - 80, bed_size - 37),
    )
    tower = next(
        ((x, y) for x, y in tower_corners if not box(x, y, x + 74, y + 31).intersects(solid_on_bed)),
        None,
    )
    print("prime tower at", tower or "NO FREE CORNER - shrink the sign")
    chosen_tower = tower if tower is not None else (6, 6)

    build3mf(
        [(SLOT_LABELS[k], p, c) for k, p, c in slots],
        out_3mf,
        title=f"{name} sign",
        wipe=chosen_tower,
        walls=walls,
        bed_center=(bed_mid, bed_mid),
    )
    print(f"built {out_3mf}")

    # ---- 8. Preview image ----
    preview_path: Path | None = None
    if render_preview:
        preview_name = re.sub(r"\.3mf$", "", out_name, flags=re.IGNORECASE) + "_preview.png"
        preview_path = _render_preview(
            output_dir / preview_name,
            base_ring,
            base_back,
            name_vis,
            placed_charms,
            colours,
            name_black,
        )
        print(f"preview {preview_path} (view it, compare to the reference)")

    return BuildResult(
        out_3mf=out_3mf,
        preview_png=preview_path,
        stl_paths=stl_paths,
        connected_pieces=connected_pieces,
        watertight=watertight_map,
        prime_tower=chosen_tower,
        hanger_hole_x=hanger_hole_x,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a multi-colour Bambu Lab AMS name sign 3MF from a JSON config."
    )
    parser.add_argument("config", help="Path to sign JSON config file")
    parser.add_argument(
        "--slice",
        action="store_true",
        help="Run a Bambu Studio CLI slice check after building the 3MF",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Directory for generated STL/3MF/preview files (defaults to config's directory)",
    )
    parser.add_argument(
        "--no-preview",
        action="store_true",
        help="Skip rendering the top-down preview PNG",
    )
    parser.add_argument(
        "--preview-only",
        action="store_true",
        help="Render the 2D coloured preview PNG only (skip 3D extrusion, STLs, and 3MF)",
    )
    args = parser.parse_args(argv)

    cfg_path = Path(args.config).resolve()
    if not cfg_path.is_file():
        raise SystemExit(f"Config file not found: {cfg_path}")

    with cfg_path.open("r", encoding="utf-8") as fh:
        config = json.load(fh)

    result = build_sign(
        config,
        config_dir=cfg_path.parent,
        out_dir=args.out_dir,
        render_preview=not args.no_preview,
        preview_only=args.preview_only,
    )

    if args.slice and not args.preview_only:
        slice_check(result.out_3mf)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
