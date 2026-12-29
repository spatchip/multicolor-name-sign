#!/usr/bin/env python3
"""Render a name across bundled and system script/display fonts into one comparison image."""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:
    from signkit.custom import ensure_writable_mplconfigdir
except ImportError:
    from custom import ensure_writable_mplconfigdir

ensure_writable_mplconfigdir()

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import PathPatch
from matplotlib.textpath import TextPath

_ASSETS_DIR = (HERE.parent / "assets") if (HERE.parent / "assets").is_dir() else (HERE / "_assets")
DEFAULT_FONTS_DIR = _ASSETS_DIR / "fonts"

_MACOS_PATTERNS = (
    "Snell Roundhand*",
    "Zapfino*",
    "Brush Script*",
    "Bradley Hand*",
    "Savoye*",
    "Apple Chancery*",
    "Noteworthy*",
    "Georgia Bold*",
    "Arial Rounded*",
)

_WINDOWS_PATTERNS = (
    "segoesc",
    "BRUSHSCI",
    "LHANDW",
    "Inkfree",
    "georgiab",
    "ARLRDBD",
    "FRSCRIPT",
    "PALSCRIP",
    "VINERITC",
)

_LINUX_PATTERNS = (
    "*Pacifico*",
    "*GreatVibes*",
    "*Lobster*",
    "*DancingScript*",
    "*DejaVuSerif-Bold*",
    "*LiberationSerif-Bold*",
    "*URWChancery*",
)


def discover_fonts(
    fonts_dir: Path = DEFAULT_FONTS_DIR,
    include_system: bool = True,
) -> list[Path]:
    """Return deduplicated font paths (bundled fonts first, then optional system fonts)."""
    found: list[Path] = []
    seen: set[str] = set()

    def _add(path_str: str) -> None:
        p = Path(path_str)
        key = str(p.resolve()) if p.exists() else str(p)
        if p.is_file() and key not in seen:
            seen.add(key)
            found.append(p)

    if fonts_dir.is_dir():
        for ext in ("*.ttf", "*.otf"):
            for p in sorted(fonts_dir.glob(ext)):
                _add(str(p))

    if include_system:
        for pat in _MACOS_PATTERNS:
            for root in ("/System/Library/Fonts/Supplemental", "/System/Library/Fonts"):
                for match in sorted(glob.glob(f"{root}/{pat}.ttf")):
                    _add(match)
        for pat in _WINDOWS_PATTERNS:
            for match in sorted(glob.glob(f"C:/Windows/Fonts/{pat}.[tT][tT][fF]")):
                _add(match)
        for pat in _LINUX_PATTERNS:
            for root in ("/usr/share/fonts", "/usr/local/share/fonts"):
                if Path(root).is_dir():
                    for match in sorted(glob.glob(f"{root}/**/{pat}.ttf", recursive=True)):
                        _add(match)

    return found


def render_font_preview(
    name: str,
    out_path: str | Path = "font_options.png",
    fonts: list[Path] | None = None,
    include_system: bool = True,
) -> tuple[Path, int]:
    """Render ``name`` in every discovered font and save a stacked comparison PNG."""
    if not name.strip():
        raise ValueError("Name must be non-empty.")

    font_list = fonts if fonts is not None else discover_fonts(include_system=include_system)
    if not font_list:
        raise FileNotFoundError(
            f"No .ttf/.otf fonts found in {DEFAULT_FONTS_DIR} or system font folders."
        )

    renderable: list[tuple[Path, TextPath]] = []
    for font_path in font_list:
        try:
            tp = TextPath((0, 0), name, size=10, prop=FontProperties(fname=str(font_path)))
            ext = tp.get_extents()
            if ext.width > 0 and ext.height > 0:
                renderable.append((font_path, tp))
        except Exception:
            continue

    if not renderable:
        raise RuntimeError(f"Could not render {name!r} with any discovered font.")

    fig, axs = plt.subplots(len(renderable), 1, figsize=(8, 1.6 * len(renderable)))
    ax_list = list(axs) if len(renderable) > 1 else [axs]

    for ax, (font_path, tp) in zip(ax_list, renderable):
        ax.add_patch(PathPatch(tp, fc="#222222", ec="none"))
        ext = tp.get_extents()
        ax.set_xlim(ext.x0 - 2, ext.x1 + 2)
        ax.set_ylim(ext.y0 - 2, ext.y1 + 2)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(font_path.stem, fontsize=8, loc="left")

    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(dest, dpi=70, bbox_inches="tight")
    plt.close(fig)
    return dest, len(renderable)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a name in bundled and system script fonts as one preview image."
    )
    parser.add_argument("name", help="Name text to preview")
    parser.add_argument(
        "output",
        nargs="?",
        default="font_options.png",
        help="Output PNG path (default: font_options.png)",
    )
    parser.add_argument(
        "--bundled-only",
        action="store_true",
        help="Only preview fonts bundled in assets/fonts/",
    )
    args = parser.parse_args(argv)

    dest, count = render_font_preview(
        args.name, args.output, include_system=not args.bundled_only
    )
    print(f"{dest} ({count} fonts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
