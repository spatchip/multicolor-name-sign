#!/usr/bin/env python3
"""Trace flat-colour sticker art into Shapely 2D colour layers in millimetres.

Expected art palette (on any flat grey/plain or transparent background):
  - black  : (8, 8, 8)
  - white  : (250, 250, 250)  (light grey (226, 226, 226) is merged into white)
  - base   : (111, 175, 222)
  - accent : (240, 140, 180)

Background colour is sampled from the top-left 8x8 corner of the resized image.
RGBA / LA / P images are alpha-composited onto neutral grey (187, 187, 187) so
transparent backgrounds never turn black.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Callable

import contourpy
import numpy as np
from PIL import Image, ImageFilter
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

PALETTE: dict[str, tuple[int, int, int]] = {
    "black": (8, 8, 8),
    "white": (250, 250, 250),
    "base": (111, 175, 222),
    "accent": (240, 140, 180),
    "lgrey": (226, 226, 226),
}

COMPOSITE_GREY = (187, 187, 187, 255)
TRACE_RESOLUTION = 1024


def _polygons(geom) -> list[Polygon]:
    geoms = list(geom.geoms) if hasattr(geom, "geoms") else [geom]
    return [g for g in geoms if g.geom_type == "Polygon" and not g.is_empty]


def _mask_to_geometry(mask: np.ndarray):
    """Convert a 2D boolean mask into a Shapely polygon/multipolygon via marching squares."""
    generator = contourpy.contour_generator(
        z=np.pad(mask.astype(float), 1),
        name="serial",
        line_type=contourpy.LineType.Separate,
    )
    polys = [Polygon(line - 1).buffer(0) for line in generator.lines(0.5) if len(line) > 3]
    result = Polygon()
    for poly in sorted((p for p in polys if p.area > 1.0), key=lambda p: -p.area):
        result = result.symmetric_difference(poly)
    return result


def _load_rgb_image(path: str | Path) -> Image.Image:
    """Load an image as RGB, compositing any alpha/palette transparency onto neutral grey."""
    with Image.open(path) as raw:
        im = raw.copy()
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, COMPOSITE_GREY)
        bg.alpha_composite(rgba)
        im = bg
    return im.convert("RGB")


def _whiten_black_interiors(im: Image.Image, kernel_size: int) -> Image.Image:
    """Turn interiors of large black regions white while preserving their black outlines.

    Useful for colour-it-yourself areas (e.g., paint palettes, colouring charms).
    """
    arr = np.asarray(im).copy()
    dark_mask = (arr.sum(axis=2) < 120).astype(np.uint8) * 255
    eroded = np.asarray(Image.fromarray(dark_mask).filter(ImageFilter.MinFilter(kernel_size))) > 0
    arr[eroded] = (250, 250, 250)
    return Image.fromarray(arr)


def trace_art(
    path: str | Path,
    width_mm: float,
    min_mm2: float = 0.25,
    fix: Callable[[Image.Image], None] | None = None,
    remap: dict[str, str] | None = None,
    whiten_black: int = 0,
    preserve_holes_min_mm2: float | None = None,
    smooth_px: float | None = None,
) -> dict[str, object]:
    """Trace a flat-colour charm image into centred Shapely geometries (in mm, +Y up).

    Args:
        path: Input PNG/JPG sticker-style charm image.
        width_mm: Target silhouette width in mm.
        min_mm2: Drop tiny detail polygons below this area (mm^2).
        fix: Optional callback invoked on the resized RGB ``PIL.Image`` before segmentation.
        remap: Optional layer remapping, e.g. ``{"accent": "base"}``.
        whiten_black: MinFilter kernel size to turn large black interiors white (0 = off).
        preserve_holes_min_mm2: When set (e.g., ``3.5``), preserve open interior cutouts in
            ``'sil'`` with area >= this threshold (ideal for dangling charms like scissors,
            treble clefs, or handles). ``None`` (default) fills all interior holes into a
            solid sticker backing.
        smooth_px: Morphological closing radius in pixels for the outer silhouette. Defaults
            to ``22.0`` for solid sticker backings or ``2.5`` when ``preserve_holes_min_mm2``
            is set so real cutouts and narrow notches are not bridged shut.

    Returns a dict with keys ``'sil'``, ``'black'``, ``'white'``, ``'base'``, ``'accent'``.
    """
    art_path = Path(path)
    if not art_path.is_file():
        raise FileNotFoundError(f"Charm art file not found: {art_path}")
    if width_mm <= 0:
        raise ValueError(f"width_mm must be positive, got {width_mm}")

    im = _load_rgb_image(art_path).resize((TRACE_RESOLUTION, TRACE_RESOLUTION))
    if whiten_black:
        im = _whiten_black_interiors(im, int(whiten_black) | 1)
    if fix is not None:
        fix(im)

    arr = np.asarray(im, dtype=float)
    bg_colour = tuple(int(v) for v in arr[:8, :8].reshape(-1, 3).mean(axis=0))

    palette = {"bg": bg_colour, **PALETTE}
    keys = list(palette.keys())
    distances = np.stack([((arr - np.array(palette[k])) ** 2).sum(axis=2) for k in keys])
    labels = distances.argmin(axis=0).astype(np.uint8)
    labels = np.asarray(Image.fromarray(labels).filter(ImageFilter.ModeFilter(5)))

    layers = {key: _mask_to_geometry(labels == idx) for idx, key in enumerate(keys)}
    layers["white"] = unary_union([layers["white"], layers.pop("lgrey")]).buffer(0)

    foreground = _mask_to_geometry(labels != 0)
    if preserve_holes_min_mm2 is not None:
        fg_polys = [p for p in _polygons(foreground) if p.area > 400]
        if not fg_polys:
            raise ValueError(
                f"No foreground shapes detected in {art_path}. "
                "Ensure the charm sits on a plain flat background contrasting with the art."
            )
        radius = 2.5 if smooth_px is None else float(smooth_px)
        largest_area = max(p.area for p in fg_polys)
        kept_fg = unary_union([p for p in fg_polys if p.area > 0.1 * largest_area])
        silhouette = kept_fg.buffer(radius).buffer(-radius) if radius > 0 else kept_fg
        sil_polys = _polygons(silhouette)
        if not sil_polys:
            raise ValueError(f"Empty silhouette produced for {art_path}.")
        silhouette = max(sil_polys, key=lambda p: p.area)
    else:
        fg_polys = [Polygon(p.exterior) for p in _polygons(foreground) if p.area > 400]
        if not fg_polys:
            raise ValueError(
                f"No foreground shapes detected in {art_path}. "
                "Ensure the charm sits on a plain flat background contrasting with the art."
            )

        smoothed = unary_union(fg_polys).buffer(6).buffer(-6)
        smoothed_polys = _polygons(smoothed)
        if not smoothed_polys:
            raise ValueError(f"Foreground collapsed during smoothing for {art_path}.")

        radius = 22.0 if smooth_px is None else float(smooth_px)
        largest_area = max(p.area for p in smoothed_polys)
        # Drop tiny loose sparkle islands (<10% of the main silhouette).
        base_sil = unary_union([p for p in smoothed_polys if p.area > 0.1 * largest_area])
        silhouette = base_sil.buffer(radius).buffer(-radius) if radius > 0 else base_sil
        sil_polys = _polygons(silhouette)
        if not sil_polys:
            raise ValueError(f"Empty silhouette produced for {art_path}.")
        silhouette = max(sil_polys, key=lambda p: p.area)

    layers["sil"] = silhouette
    layers.pop("bg", None)

    for key in list(layers.keys()):
        if key != "sil":
            layers[key] = layers[key].intersection(silhouette)

    for src, dst in (remap or {}).items():
        if src not in layers or dst not in layers:
            raise ValueError(f"Invalid remap {src!r} -> {dst!r}; valid keys: {sorted(layers)}")
        layers[dst] = unary_union([layers[dst], layers[src]]).buffer(0)
        layers[src] = Polygon()

    x0, y0, x1, y1 = silhouette.bounds
    if x1 <= x0:
        raise ValueError(f"Degenerate silhouette bounds for {art_path}: {silhouette.bounds}")
    scale = width_mm / (x1 - x0)
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0

    result: dict[str, object] = {}
    for key, geom in layers.items():
        transformed = (
            affinity.scale(affinity.translate(geom, -cx, -cy), scale, -scale, origin=(0, 0))
            .buffer(0)
            .simplify(0.04)
        )
        if key == "sil" and preserve_holes_min_mm2 is not None:
            cleaned = []
            for poly in _polygons(transformed):
                kept_holes = [
                    list(h.coords)
                    for h in poly.interiors
                    if Polygon(h).area >= preserve_holes_min_mm2
                ]
                cleaned.append(Polygon(poly.exterior.coords, kept_holes).buffer(0))
            transformed = max(cleaned, key=lambda p: p.area) if cleaned else Polygon()
        elif key != "sil" and not transformed.is_empty:
            kept = [p for p in _polygons(transformed) if p.area >= min_mm2]
            transformed = unary_union(kept) if kept else Polygon()
        result[key] = transformed

    if preserve_holes_min_mm2 is not None and not result["sil"].is_empty:
        for key in ("base", "white", "black", "accent"):
            if not result[key].is_empty:
                result[key] = result[key].intersection(result["sil"]).buffer(0)

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Trace a flat-colour charm image and print per-layer Shapely areas."
    )
    parser.add_argument("image", help="Path to input PNG/JPG charm image")
    parser.add_argument(
        "--width", type=float, default=55.0, help="Target silhouette width in mm (default: 55)"
    )
    parser.add_argument(
        "--whiten-black",
        type=int,
        default=0,
        help="MinFilter kernel size to turn black interiors white (0 = disabled)",
    )
    parser.add_argument(
        "--preserve-holes",
        type=float,
        default=None,
        help="Preserve interior cutouts >= this area in mm^2 (e.g., 3.5 for scissors/handles)",
    )
    parser.add_argument(
        "--smooth-px",
        type=float,
        default=None,
        help="Override silhouette morphological smoothing radius in pixels",
    )
    args = parser.parse_args(argv)

    traced = trace_art(
        args.image,
        width_mm=args.width,
        whiten_black=args.whiten_black,
        preserve_holes_min_mm2=args.preserve_holes,
        smooth_px=args.smooth_px,
    )
    x0, y0, x1, y1 = traced["sil"].bounds
    print(f"Silhouette: {x1 - x0:.1f} x {y1 - y0:.1f} mm (area {traced['sil'].area:.1f} mm^2)")
    for layer in ("base", "white", "black", "accent"):
        geom = traced[layer]
        print(f"  {layer:6s}: {geom.area:7.1f} mm^2 ({len(_polygons(geom))} polygons)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
