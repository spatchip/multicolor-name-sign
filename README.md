# multicolor-name-sign

[![CI](https://github.com/spatchip/multicolor-name-sign/actions/workflows/ci.yml/badge.svg)](https://github.com/spatchip/multicolor-name-sign/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/multicolor-name-sign.svg)](https://pypi.org/project/multicolor-name-sign/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

An [Agent Skill](SKILL.md) and config-driven Python toolkit (`signkit`) for
generating ready-to-slice **multi-colour 3D-printed name signs and door
hangers** for Bambu Lab AMS printers — circular or scalloped ring + backing +
raised script name + traced charm art, exported as a multi-part Bambu Studio
`.3mf` with a top-down preview and optional CLI slice check.

<p align="center">
  <img src="docs/example_emma_preview.png" alt="Example 4-colour Emma name sign preview" width="420">
</p>

## Highlights

- **Minimum filament swaps (`stacked` default):** Each colour occupies its own Z
  height band, so a 4-colour sign prints with **only 3 filament changes**
  (~1h40, ~36 g on a Bambu Lab A1 + AMS lite) instead of 30+ swaps in flat flush
  mode.
- **Guaranteed single-piece, watertight geometry:** Automatically bridges stray
  letter dots (`i`, `j`) or floating charms, keeps letter counters open,
  centres the hanger lug on the top crest (even on wavy/scalloped rings), and
  unions every colour slot with `manifold3d`.
- **Flat-art 2D-to-3D charm tracer:** Turns flat 4-colour sticker PNGs (including
  transparent RGBA images) into crisp multi-colour 3D charms with auto-placement
  and optional colour remapping (`remap`) or marker-colouring interiors
  (`whiten_black`).
- **Auto prime-tower placement & CLI slice check:** Checks bed fit, picks a
  collision-free prime-tower corner, and optionally runs Bambu Studio CLI to
  report filament swaps, mass, print time, and path conflicts.
- **Cross-agent compatible skill:** Ships `SKILL.md` at the repo root with
  progressive-disclosure reference guides in `references/`.

## Installing as an Agent Skill

Clone or install this repository into your agent's skills directory:

- **Antigravity:**
  ```bash
  git clone https://github.com/spatchip/multicolor-name-sign.git ~/.gemini/config/skills/multicolor-name-sign
  ```
- **Claude Code:**
  ```bash
  git clone https://github.com/spatchip/multicolor-name-sign.git ~/.claude/skills/multicolor-name-sign
  ```
- **Copilot CLI:**
  ```bash
  # User-level:
  git clone https://github.com/spatchip/multicolor-name-sign.git ~/.copilot/skills/multicolor-name-sign
  # Or project-local:
  git clone https://github.com/spatchip/multicolor-name-sign.git .github/skills/multicolor-name-sign
  ```
- **Project-local (Antigravity / Codex / Open Agent Skills):**
  ```bash
  git clone https://github.com/spatchip/multicolor-name-sign.git .agents/skills/multicolor-name-sign
  ```
- **Skills CLI:**
  ```bash
  npx skills add spatchip/multicolor-name-sign
  ```

Then install the Python dependencies (Python 3.10+):
```bash
python3 -m pip install -r requirements.txt
```

## Standalone CLI Quick Start

Install from PyPI (Python 3.10+):

```bash
python3 -m pip install multicolor-name-sign

# Preview a name across bundled + system script fonts
signkit-fonts "Emma" font_options.png

# Build a 4-colour Bambu Studio 3MF + preview (add --slice to verify with Bambu Studio CLI)
signkit-build config.json --out-dir ./out --slice

# Inspect parts, world bounding boxes, and extruder slots in any 3MF
signkit-inspect ./out/Emma_Sign.3mf
```

Or run directly from a git clone:

```bash
# 1. Install dependencies (Windows: py -3 -m pip install -r requirements.txt)
python3 -m pip install -r requirements.txt

# 2. Preview a name across bundled + system script fonts
python3 signkit/font_preview.py "Emma" font_options.png

# 3. Build a 4-colour Bambu Studio 3MF + preview (add --slice to verify with Bambu Studio CLI)
python3 signkit/sign.py configs/emma_journal_pen.json --out-dir ./out
python3 signkit/sign.py configs/emma_journal_pen.json --out-dir ./out --slice

# 4. Inspect parts, world bounding boxes, and extruder slots in any 3MF
python3 signkit/loader3mf.py ./out/Emma_Sign.3mf
```

By default, outputs (`part_*.stl`, `<out>.3mf`, `<out>_preview.png`) are written
next to the config file (use `--out-dir` to redirect them). Charm art paths
resolve relative to the config file first, then fall back to `assets/art/`.

`--slice` requires [Bambu Studio](https://bambulab.com/en/download/studio);
`sign.py` detects it automatically on macOS/Windows or via the `BAMBU_STUDIO`
environment variable.

## Configuration Overview

See [references/config-reference.md](references/config-reference.md) for all
configuration keys. Minimal example (`configs/example_ava.json`):

```json
{
  "name": "Ava",
  "font": "GreatVibes-Regular.ttf",
  "name_width": 140,
  "boldness": 1.0,
  "colours": {
    "base": "#E8B6D0",
    "accent": "#F4B6C8"
  },
  "charms": [
    { "art": "ballerina.png", "width": 55, "x": -55, "from": "top" }
  ],
  "out": "Ava_Sign.3mf"
}
```

## Repository Layout

```text
multicolor-name-sign/
├── SKILL.md                          # Agent Skill entry point & workflow
├── references/                       # Progressive-disclosure guides
│   ├── config-reference.md           # Full JSON schema, modes, sizing
│   ├── advanced-workflows.md         # Existing-sign upgrades, 3MF adaptation, custom layouts
│   ├── troubleshooting.md            # Art tracing, readability & Bambu CLI tips
│   └── makerworld-publish.md         # Originality/AI checklist & MakerWorld upload guide
├── signkit/                          # Core Python toolkit & CLIs
│   ├── sign.py                       # Main config-driven sign generator
│   ├── trace_art.py                  # Flat-palette RGBA/RGB -> Shapely tracer
│   ├── build3mf.py                   # Bambu Studio multi-colour 3MF writer
│   ├── font_preview.py               # Multi-font comparison sheet renderer
│   └── loader3mf.py                  # 3MF mesh / transform / extruder inspector
├── configs/                          # Runnable example sign configs
├── assets/
│   ├── art/                          # Sample AI-generated charm PNGs
│   ├── fonts/                        # Bundled SIL OFL 1.1 fonts + licences
│   └── bambu_template/               # Bambu Lab A1 (Studio 2.x) project template
├── docs/                             # README preview image
└── tests/                            # Automated pytest suite
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
# or with pytest:
python3 -m pip install pytest && pytest -v
```

## Credits, Licensing & AI Disclosure

- **Code & docs:** MIT License (see [LICENSE](LICENSE)).
- **Fonts:** Bundled `Pacifico` and `Great Vibes` are licensed under the SIL
  Open Font License 1.1; full licence texts live in `assets/fonts/`. See
  [NOTICE.md](NOTICE.md) for attributions.
- **AI-generated sample art:** Every image in `assets/art/` is AI-generated
  (see [assets/art/README.md](assets/art/README.md)). Disclose AI-generated art
  whenever publishing models or listings built from it, or supply your own art.
- **Bambu Studio template:** Unaffiliated with and not endorsed by Bambu Lab.
