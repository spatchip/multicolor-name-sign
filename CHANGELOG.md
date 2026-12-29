# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-29

### Added
- **`signkit.custom` module** with reusable primitives for custom (non-ring)
  plaques, hanging charms, and multi-plate AMS builds: `text_polygon`,
  `curved_text`, `make_eyelet`, `attach_eyelets`, `add_outline`, `pack_row`,
  `find_prime_tower`, `stack_and_export_plate` (with automatic overhang support
  assertions & watertight checks), `render_plate_preview`, and
  `render_colourways_grid`.
- **Open-cutout preservation in `signkit/trace_art.py`**: optional
  `preserve_holes_min_mm2` and `smooth_px` arguments (plus `--preserve-holes` /
  `--smooth-px` CLI flags and charm config keys) for dangling charms such as
  scissors, treble clefs, and handles.
- **Fast 2D iteration (`--preview-only`)** in `signkit/sign.py` to render
  coloured previews without waiting on 3D extrusion or 3MF export.
- **Automatic prime-tower disable for single-colour plates** in
  `signkit/build3mf.py` (`enable_prime_tower="0"` when `len(parts) == 1`, with
  optional explicit override).
- **Writable `MPLCONFIGDIR` fallback** (`ensure_writable_mplconfigdir`) in
  `signkit/sign.py`, `signkit/font_preview.py`, and `signkit/custom.py` for
  sandboxed/restricted environments.

### Changed
- Updated `SKILL.md`, `references/config-reference.md`,
  `references/advanced-workflows.md`, and `references/troubleshooting.md` with
  hybrid AI + parametric charm guidance, multi-plate minimal-swap patterns,
  outline consistency checks, light-over-dark band opacity recommendations
  (`0.6–0.8 mm`), and sandbox-safe delivery fallback.

## [1.0.0] - 2026-12-25

### Added
- Cross-agent `SKILL.md` runbook with progressive-disclosure reference guides in
  `references/` (`config-reference.md`, `advanced-workflows.md`,
  `troubleshooting.md`, `makerworld-publish.md`).
- Refactored `signkit` Python package with `argparse` CLIs and entry points:
  - `signkit-build` (`signkit/sign.py`): config-driven stacked & flush
    multi-colour sign generator, wavy/scalloped ring symmetry, `touch_ring`,
    `name_black`, `drop_black`, auto prime-tower placement, coloured preview,
    and optional Bambu Studio CLI `--slice` verification.
  - `signkit-trace` (`signkit/trace_art.py`): RGBA/RGB flat-palette charm tracer
    with `remap` and `whiten_black` support.
  - `signkit-fonts` (`signkit/font_preview.py`): bundled + cross-platform system
    font comparison renderer.
  - `signkit-inspect` (`signkit/loader3mf.py`): 3MF component transform,
    bounding-box, and extruder inspector.
  - `signkit/build3mf.py`: Bambu Studio 2.x multi-colour 3MF packager with XML
    escaping and 1..N filament list resizing.
- Bundled Bambu Lab A1 project template, SIL OFL 1.1 fonts (`Pacifico`,
  `Great Vibes`), sample AI-generated charm art with full disclosure in
  `NOTICE.md`, and runnable example configs.
- Automated `unittest`/`pytest` suite (`tests/test_signkit.py`), GitHub Actions
  CI (Python 3.10 & 3.12), PyPI Trusted Publishing workflow, and community
  health files.
