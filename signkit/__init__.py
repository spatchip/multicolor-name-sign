"""signkit — config-driven multi-colour 3D name sign generator for Bambu Lab AMS printers."""

from pathlib import Path

__version__ = "1.1.0"

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent
ASSETS_DIR = (
    REPO_ROOT / "assets" if (REPO_ROOT / "assets").is_dir() else PACKAGE_DIR / "_assets"
)
FONTS_DIR = ASSETS_DIR / "fonts"
ART_DIR = ASSETS_DIR / "art"
BAMBU_TEMPLATE_DIR = ASSETS_DIR / "bambu_template"
