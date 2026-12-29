#!/usr/bin/env python3
"""Reusable primitives for custom (non-ring) plaques, hanging charms, and multi-plate AMS builds.

Eliminates boilerplate when building baroque/bespoke plaques, dangling charms with jump-ring
eyelets, black-outlined parametric charms, fast 2D colourway comparisons, and strictly nested
multi-plate Bambu Lab AMS 3MFs.
"""

from __future__ import annotations

import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import manifold3d as m3
import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

try:
    from signkit.build3mf import build3mf
except ImportError:
    from build3mf import build3mf

PLA_DENSITY_G_CM3 = 1.24


def ensure_writable_mplconfigdir() -> None:
    """Ensure Matplotlib has a writable cache directory in sandboxed/restricted environments."""
    if os.environ.get("MPLCONFIGDIR"):
        return
    default_dir = Path.home() / ".matplotlib"
    try:
        if default_dir.is_dir() and os.access(default_dir, os.W_OK):
            return
        if not default_dir.exists() and os.access(Path.home(), os.W_OK):
            return
    except OSError:
        pass
    fallback = Path(tempfile.gettempdir()) / "signkit_mpl_cache"
    fallback.mkdir(parents=True, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(fallback)


@dataclass
class PlateBuildResult:
    """Summary of a custom stacked plate export."""

    out_3mf: Path
    stl_paths: dict[str, Path]
    watertight: dict[str, bool]
    prime_tower: tuple[float, float] | None
    masses_g: dict[str, float]


def polygons(geom) -> list[Polygon]:
    """Flatten a Shapely geometry into a list of non-empty Polygons."""
    if geom is None or geom.is_empty:
        return []
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    return [g for g in geoms if g.geom_type == "Polygon" and not g.is_empty]


def clean_2d(geom, eps: float = 0.03):
    """Remove touching-vertex slivers via tiny morphological open/close before 3D extrusion."""
    if geom is None or geom.is_empty:
        return Polygon()
    g = geom.buffer(0)
    if eps > 0:
        g = g.buffer(eps).buffer(-eps)
    return g.buffer(0)


def extrude_polygons(geom, z0: float, z1: float, min_area: float = 0.04) -> list[m3.Manifold]:
    """Extrude a 2D Shapely geometry cleanly from ``z0`` to ``z1`` using manifold3d."""
    height = z1 - z0
    if height <= 0 or geom is None or geom.is_empty:
        return []
    solids: list[m3.Manifold] = []
    for poly in polygons(clean_2d(geom, eps=0.025)):
        if poly.area < min_area:
            continue
        oriented = orient(poly, 1.0)
        contours = [list(oriented.exterior.coords[:-1])] + [
            list(hole.coords[:-1]) for hole in oriented.interiors if Polygon(hole).area >= min_area
        ]
        try:
            solid = m3.Manifold.extrude(m3.CrossSection(contours), height).translate([0, 0, z0])
            if not solid.is_empty():
                solids.append(solid)
        except Exception:
            p2 = orient(poly.simplify(0.02, preserve_topology=True), 1.0)
            if p2.geom_type == "Polygon" and p2.area >= min_area:
                contours2 = [list(p2.exterior.coords[:-1])] + [
                    list(hole.coords[:-1]) for hole in p2.interiors if Polygon(hole).area >= min_area
                ]
                solid = m3.Manifold.extrude(m3.CrossSection(contours2), height).translate([0, 0, z0])
                if not solid.is_empty():
                    solids.append(solid)
    return solids


def text_polygon(text: str, font_path: str | Path, size: float = 10.0, boldness: float = 0.0):
    """Render ``text`` to a centred Shapely geometry using non-zero winding (safe for script joins)."""
    ensure_writable_mplconfigdir()
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    fp = Path(font_path)
    tp = TextPath((0, 0), text, size=size, prop=FontProperties(fname=str(fp)))
    contours = [poly for poly in tp.to_polygons() if len(poly) >= 3]
    if not contours:
        raise ValueError(f"Font {fp.name} produced no glyph contours for {text!r}.")

    def _signed_area(pts: np.ndarray) -> float:
        return 0.5 * float(
            np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1])
        )

    largest = max(contours, key=lambda pts: abs(_signed_area(pts)))
    outer_sign = np.sign(_signed_area(largest))
    outers = [Polygon(p).buffer(0) for p in contours if np.sign(_signed_area(p)) == outer_sign]
    holes = [Polygon(p).buffer(0) for p in contours if np.sign(_signed_area(p)) != outer_sign]
    geom = unary_union(outers).difference(unary_union(holes) if holes else Polygon())
    if boldness:
        geom = geom.buffer(boldness, join_style=1)
    x0, y0, x1, y1 = geom.bounds
    return affinity.translate(geom, -(x0 + x1) / 2.0, -(y0 + y1) / 2.0)


def curved_text(
    text: str,
    font_path: str | Path,
    letter_height: float,
    arc_radius: float,
    arc_center_y: float,
    angular_span_deg: float,
    boldness: float = 0.0,
):
    """Arrange characters along an upper circular arc centred at ``(0, arc_center_y)``."""
    chars = list(text)
    n = len(chars)
    angles = np.linspace(angular_span_deg / 2.0, -angular_span_deg / 2.0, n) if n > 1 else [0.0]
    ref = text_polygon("M", font_path, size=10.0)
    scale = letter_height / (ref.bounds[3] - ref.bounds[1])
    placed = []
    for ch, ang_deg in zip(chars, angles):
        if ch.isspace():
            continue
        g = affinity.scale(text_polygon(ch, font_path, size=10.0), scale, scale, origin=(0, 0))
        if boldness:
            g = g.buffer(boldness, join_style=1)
        g = affinity.rotate(g, ang_deg, origin=(0, 0))
        theta = math.radians(90.0 + ang_deg)
        px = arc_radius * math.cos(theta)
        py = arc_center_y + arc_radius * math.sin(theta)
        placed.append(affinity.translate(g, px, py))
    return unary_union(placed)


def make_eyelet(
    cx: float, cy: float, r_out: float = 3.3, r_in: float = 1.5
) -> tuple[Polygon, Polygon]:
    """Return ``(outer_disk, hole_disk)`` for a durable jump-ring eyelet (wall >= 1.8 mm)."""
    if r_out <= r_in + 0.8:
        raise ValueError(f"Eyelet wall too thin ({r_out - r_in:.2f} mm); need >= 0.8 mm.")
    return Point(cx, cy).buffer(r_out, resolution=48), Point(cx, cy).buffer(r_in, resolution=36)


def attach_eyelets(
    piece: dict[str, Any],
    top_x: float | None = 0.0,
    bot_x: float | None = None,
    r_out: float = 3.3,
    r_in: float = 1.5,
    top_overlap: float = 1.9,
    bot_overlap: float = 1.9,
) -> dict[str, Any]:
    """Attach uniform base-colour hanging eyelets to the top and/or bottom of a charm dict.

    Expects ``piece`` to contain ``'sil'`` and optional colour layers ``'base'``, ``'white'``,
    ``'black'``, ``'accent'``. Records ``'top_eye'`` and/or ``'bot_eye'`` centre coordinates.
    """
    out = dict(piece)
    sil = out["sil"]
    outers: list[Polygon] = []
    holes: list[Polygon] = []

    if top_x is not None:
        inter = sil.intersection(LineString([(top_x, -500), (top_x, 500)]).buffer(1.4))
        y_top = inter.bounds[3] if not inter.is_empty else sil.bounds[3]
        ey = y_top + r_out - top_overlap
        o, h = make_eyelet(top_x, ey, r_out=r_out, r_in=r_in)
        outers.append(o)
        holes.append(h)
        out["top_eye"] = (top_x, ey)

    if bot_x is not None:
        inter = sil.intersection(LineString([(bot_x, -500), (bot_x, 500)]).buffer(1.4))
        y_bot = inter.bounds[1] if not inter.is_empty else sil.bounds[1]
        ey = y_bot - r_out + bot_overlap
        o, h = make_eyelet(bot_x, ey, r_out=r_out, r_in=r_in)
        outers.append(o)
        holes.append(h)
        out["bot_eye"] = (bot_x, ey)

    if outers:
        holes_u = unary_union(holes)
        new_sil = unary_union([sil] + outers).difference(holes_u).buffer(0)
        out["sil"] = new_sil
        upper = []
        for k in ("white", "black", "accent"):
            g = out.get(k, Polygon())
            cleaned = g.difference(holes_u).buffer(0) if g is not None and not g.is_empty else Polygon()
            out[k] = cleaned
            if not cleaned.is_empty:
                upper.append(cleaned)
        out["base"] = new_sil.difference(unary_union(upper)).buffer(0) if upper else new_sil
    return out


def add_outline(sil, width_mm: float = 0.85, name: str = "charm") -> dict[str, Any]:
    """Wrap any 2D silhouette with a uniform inner outline band so parametric charms match sticker art."""
    if width_mm <= 0:
        raise ValueError("width_mm must be positive.")
    sil_clean = sil.buffer(0)
    interior = sil_clean.buffer(-width_mm, join_style=1).buffer(0)
    outline = sil_clean.difference(interior).buffer(0)
    return {
        "name": name,
        "sil": sil_clean,
        "base": interior,
        "white": Polygon(),
        "black": outline,
        "accent": Polygon(),
    }


def translate_piece(piece: dict[str, Any], dx: float, dy: float) -> dict[str, Any]:
    """Return a translated copy of a charm/plaque dict."""
    out = dict(piece)
    for k in ("sil", "base", "white", "black", "accent"):
        if k in piece and piece[k] is not None and not piece[k].is_empty:
            out[k] = affinity.translate(piece[k], dx, dy)
    for eye_key in ("top_eye", "bot_eye"):
        if eye_key in piece and piece[eye_key] is not None:
            ex, ey = piece[eye_key]
            out[eye_key] = (ex + dx, ey + dy)
    return out


def find_prime_tower(
    geoms: Sequence[Any], bed_size: float = 256.0, margin: float = 3.0
) -> tuple[float, float] | None:
    """Pick the first collision-free corner on a ``bed_size`` plate for the 74 x 31 mm prime tower."""
    bed_mid = bed_size / 2.0
    all_on_bed = affinity.translate(unary_union(list(geoms)), bed_mid, bed_mid).buffer(margin)
    corners = (
        (6.0, 6.0),
        (6.0, bed_size - 37.0),
        (bed_size - 80.0, 6.0),
        (bed_size - 80.0, bed_size - 37.0),
    )
    return next(
        ((x, y) for x, y in corners if not box(x, y, x + 74.0, y + 31.0).intersects(all_on_bed)),
        None,
    )


def pack_row(
    pieces: Sequence[dict[str, Any]],
    y_center: float = 0.0,
    gap: float = 12.0,
    x_offset: float = 0.0,
    bed_size: float = 256.0,
) -> list[dict[str, Any]]:
    """Pack pieces left-to-right in one horizontal row centred around ``(x_offset, y_center)``."""
    widths = [p["sil"].bounds[2] - p["sil"].bounds[0] for p in pieces]
    total_w = sum(widths) + gap * max(0, len(pieces) - 1)
    cur_x = x_offset - total_w / 2.0
    placed: list[dict[str, Any]] = []
    half_bed = bed_size / 2.0
    for p, w in zip(pieces, widths):
        bx0, by0, bx1, by1 = p["sil"].bounds
        tp = translate_piece(p, cur_x - bx0, y_center - (by0 + by1) / 2.0)
        nx0, ny0, nx1, ny1 = tp["sil"].bounds
        if nx0 < -half_bed + 4 or nx1 > half_bed - 4 or ny0 < -half_bed + 4 or ny1 > half_bed - 4:
            raise ValueError(
                f"Piece {p.get('name', '?')!r} exceeds {bed_size:.0f} mm bed bounds: "
                f"x={nx0:.1f}..{nx1:.1f}, y={ny0:.1f}..{ny1:.1f}"
            )
        placed.append(tp)
        cur_x += w + gap
    return placed


def stack_and_export_plate(
    placed: Sequence[dict[str, Any]],
    slot_specs: Sequence[tuple[str, str, str, float, float]],
    out_3mf: str | Path,
    title: str = "Custom Sign Plate",
    stl_dir: str | Path | None = None,
    stl_prefix: str = "plate",
    walls: int = 3,
    bed_size: float = 256.0,
    min_piece_gap: float = 2.0,
    max_unsupported_mm2: float = 0.5,
) -> PlateBuildResult:
    """Validate clearances & stacked overhangs, extrude watertight STLs, and export a Bambu 3MF.

    Args:
        placed: Sequence of positioned piece dicts (``'sil'``, ``'base'``, ``'white'``, ``'black'``, ``'accent'``).
        slot_specs: Bottom-to-top list of ``(layer_key, slot_label, "#RRGGBB", z0, z1)``.
            The first entry should normally be ``'base'`` (the full silhouette footprint).
        out_3mf: Destination ``.3mf`` path.
        title: Object name shown in Bambu Studio.
        stl_dir: Folder for intermediate per-colour STL files (defaults to ``out_3mf.parent``).
        stl_prefix: Filename prefix for intermediate STLs.
        walls: Number of wall loops written to project settings.
        bed_size: Build plate size in mm (default 256 mm for Bambu Lab A1).
        min_piece_gap: Minimum required XY clearance (mm) between separate pieces on the plate.
        max_unsupported_mm2: Overhang assertion threshold (default 0.5 mm^2).
    """
    if not placed:
        raise ValueError("stack_and_export_plate requires at least one piece.")
    if not slot_specs:
        raise ValueError("slot_specs must define at least one colour band.")

    # 1. Verify bed fit & non-collision between distinct pieces
    half_bed = bed_size / 2.0
    for i, piece in enumerate(placed):
        bx0, by0, bx1, by1 = piece["sil"].bounds
        if bx0 < -half_bed + 3 or bx1 > half_bed - 3 or by0 < -half_bed + 3 or by1 > half_bed - 3:
            raise ValueError(
                f"Piece {piece.get('name', i)!r} exceeds {bed_size:.0f} mm bed: "
                f"x={bx0:.1f}..{bx1:.1f}, y={by0:.1f}..{by1:.1f}"
            )
        for j in range(i + 1, len(placed)):
            dist = piece["sil"].distance(placed[j]["sil"])
            if dist < min_piece_gap:
                raise ValueError(
                    f"Pieces {piece.get('name', i)!r} and {placed[j].get('name', j)!r} "
                    f"are too close ({dist:.2f} mm < {min_piece_gap:.2f} mm)."
                )

    # 2. Build strictly nested top-down cumulative 2D footprints (upper ⊆ lower)
    band_base = unary_union([p["sil"] for p in placed]).buffer(0)
    keys_order = [k for k, *_ in slot_specs]
    cumulative: dict[str, Any] = {}
    running = Polygon()
    for key in reversed(keys_order):
        if key == "base":
            cumulative[key] = band_base
        else:
            layer_geoms = [p[key] for p in placed if p.get(key) is not None and not p[key].is_empty]
            layer_vis = unary_union(layer_geoms).intersection(band_base).buffer(0) if layer_geoms else Polygon()
            running = unary_union([running, layer_vis]).intersection(band_base).buffer(0)
            cumulative[key] = running

    # 3. Mandatory overhang support invariant
    for idx in range(1, len(keys_order)):
        lo_k, hi_k = keys_order[idx - 1], keys_order[idx]
        if cumulative[hi_k].is_empty:
            continue
        unsupported = cumulative[hi_k].difference(cumulative[lo_k].buffer(0.05))
        if unsupported.area > max_unsupported_mm2:
            raise AssertionError(
                f"UNSUPPORTED upper band {hi_k!r} over {lo_k!r}: {unsupported.area:.2f} mm^2"
            )

    # 4. Extrude watertight meshes per active colour band
    out_path = Path(out_3mf)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    export_dir = Path(stl_dir) if stl_dir is not None else out_path.parent
    export_dir.mkdir(parents=True, exist_ok=True)

    slots: list[tuple[str, Path, str]] = []
    stl_paths: dict[str, Path] = {}
    watertight: dict[str, bool] = {}
    masses_g: dict[str, float] = {}

    for key, label, colour_hex, z0, z1 in slot_specs:
        geom = cumulative[key]
        if geom.is_empty:
            continue
        solids = extrude_polygons(geom, z0, z1)
        if not solids:
            continue
        unioned = m3.Manifold.batch_boolean(solids, m3.OpType.Add)
        mesh_data = unioned.to_mesh()
        tm = trimesh.Trimesh(mesh_data.vert_properties[:, :3], mesh_data.tri_verts, process=True)
        if not tm.is_watertight:
            comps = tm.split(only_watertight=False)
            kept = [c for c in comps if abs(c.volume) > 0.2]
            if kept and len(kept) < len(comps):
                tm = trimesh.util.concatenate(kept)

        stl_path = export_dir / f"{stl_prefix}_part_{key}.stl"
        tm.export(str(stl_path))
        stl_paths[key] = stl_path
        watertight[key] = bool(tm.is_watertight)
        masses_g[key] = float(tm.volume / 1000.0 * PLA_DENSITY_G_CM3)
        slots.append((label, stl_path, colour_hex))

    if not slots:
        raise RuntimeError("No non-empty 3D geometry generated for plate.")

    # 5. Prime tower placement (disabled automatically for 1-colour plates!)
    needs_tower = len(slots) > 1
    tower = find_prime_tower([p["sil"] for p in placed], bed_size=bed_size) if needs_tower else None
    if needs_tower and tower is None:
        raise ValueError("No collision-free corner available on the build plate for the prime tower.")

    build3mf(
        slots,
        out_path,
        title=title,
        wipe=tower if tower is not None else (6.0, 6.0),
        walls=walls,
        bed_center=(half_bed, half_bed),
        enable_prime_tower=needs_tower,
    )

    return PlateBuildResult(
        out_3mf=out_path,
        stl_paths=stl_paths,
        watertight=watertight,
        prime_tower=tower,
        masses_g=masses_g,
    )


def _draw_shapely(ax, geom, colour: str, zorder: int = 1) -> None:
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path as MplPath

    for poly in polygons(geom):
        verts: list[tuple[float, float]] = []
        codes: list[int] = []
        for ring in [poly.exterior] + list(poly.interiors):
            xy = list(ring.coords)
            verts.extend(xy)
            codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(xy) - 2) + [MplPath.CLOSEPOLY])
        ax.add_patch(PathPatch(MplPath(verts, codes), fc=colour, ec="none", zorder=zorder))


def draw_piece(ax, piece: dict[str, Any], colours: dict[str, str] | None = None) -> None:
    """Draw a 4-layer piece dict onto a Matplotlib axes (base -> white -> black -> accent)."""
    pal = colours or piece.get("palette") or {
        "base": "#9FC5E8",
        "white": "#FFFFFF",
        "black": "#181818",
        "accent": "#F4B6C8",
    }
    _draw_shapely(ax, piece["sil"], pal["base"], zorder=1)
    for idx, key in enumerate(("white", "black", "accent"), start=2):
        if piece.get(key) is not None and not piece[key].is_empty and key in pal:
            _draw_shapely(ax, piece[key], pal[key], zorder=idx)


def render_plate_preview(
    placed: Sequence[dict[str, Any]],
    out_png: str | Path,
    colours: dict[str, str] | None = None,
    tower: tuple[float, float] | None = None,
    bed_size: float = 256.0,
    title: str = "Build Plate Preview",
) -> Path:
    """Render a 2D build-plate layout preview PNG with grid and optional prime tower box."""
    ensure_writable_mplconfigdir()
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    half_bed = bed_size / 2.0
    fig, ax = plt.subplots(figsize=(8.5, 8.5), facecolor="#2B2B2B")
    ax.set_facecolor("#2B2B2B")
    ax.add_patch(Rectangle((-half_bed, -half_bed), bed_size, bed_size, fc="#3E3E42", ec="#888888", lw=2, zorder=0))
    for g in range(-int(half_bed - 8), int(half_bed - 7), 20):
        ax.plot([-half_bed, half_bed], [g, g], color="#4D4D52", lw=0.5, zorder=0)
        ax.plot([g, g], [-half_bed, half_bed], color="#4D4D52", lw=0.5, zorder=0)

    for piece in placed:
        draw_piece(ax, piece, colours=colours)

    if tower is not None:
        tx, ty = tower
        ax.add_patch(
            Rectangle((tx - half_bed, ty - half_bed), 74, 31, fc="#666666", ec="#FFD700", lw=1.5, ls="--", zorder=5)
        )
        ax.text(
            tx - half_bed + 37,
            ty - half_bed + 15.5,
            "Prime Tower\n74 x 31 mm",
            color="#FFFFFF",
            ha="center",
            va="center",
            fontsize=8.5,
            zorder=6,
        )

    ax.set_xlim(-half_bed - 6, half_bed + 6)
    ax.set_ylim(-half_bed - 6, half_bed + 6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, color="white", fontsize=11, fontweight="bold", pad=10)

    dest = Path(out_png)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    return dest


def render_colourways_grid(
    pieces: Sequence[dict[str, Any]],
    colourways: Sequence[tuple[str, dict[str, str]]],
    out_png: str | Path,
    suptitle: str = "Colourway Comparison",
) -> Path:
    """Render side-by-side 2D colourway options without running 3D extrusion (fast visual iteration)."""
    ensure_writable_mplconfigdir()
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n = len(colourways)
    if n == 0:
        raise ValueError("colourways must contain at least one (label, palette) pair.")
    cols = 2 if n > 1 else 1
    rows = math.ceil(n / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(7.2 * cols, 6.8 * rows), facecolor="#F2F0EC")
    ax_list = list(np.ravel(axes)) if n > 1 else [axes]

    for ax, (label, pal) in zip(ax_list, colourways):
        ax.set_facecolor("#F2F0EC")
        for piece in pieces:
            draw_piece(ax, piece, colours=pal)
        ax.autoscale()
        ax.margins(0.06)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(label, fontsize=10.5, fontweight="bold", pad=8)

    for ax in ax_list[n:]:
        ax.axis("off")

    fig.suptitle(suptitle, fontsize=13.5, fontweight="bold", y=0.985)
    dest = Path(out_png)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    return dest
