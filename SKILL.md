---
name: multicolor-name-sign
description: >-
  Config-driven workflow for generating multi-colour (AMS) 3D-printed name signs
  and door hangers for Bambu Lab printers (ring + backing + raised name + traced
  charm art), exported as a ready-to-slice Bambu Studio 3MF with a coloured
  preview and CLI slice check. Also covers upgrading existing printed signs,
  adapting downloaded multi-colour 3MFs, and packaging models for MakerWorld.
  Use when the user asks to create a name sign or door hanger, add traced
  charms/icons to a sign, generate a multi-colour Bambu 3MF, trace 2D art to 3D,
  or publish a sign to MakerWorld.
---

# Multicolour Name Sign / Door Hanger (Bambu Lab AMS)

Repeatable, config-driven workflow to go from a name and theme to a sliced-ready
multi-colour Bambu Studio `.3mf` in one question round. Use `signkit/sign.py`
directly rather than rewriting pipeline geometry unless building a custom
non-ring layout.

## Defaults & Intake

**Assume by default (do not ask):**
- Printer: Bambu Lab A1 + AMS lite (up to 4 colours, 256 mm bed), 0.4 mm nozzle,
  0.20 mm Standard, PLA matte.
- Mode: `"mode": "stacked"` (each colour gets its own height band, requiring
  only `colours - 1` filament swaps — 3 swaps for a 4-colour sign, 2 for a
  3-colour sign).
- Slots: `1` base colour (ring + backing), `2` white, `3` black, `4` accent.

**Ask in ONE upfront round:**
1. The name (and spelling/casing).
2. Available filament colours **for this print** and material (PLA vs PETG —
   never mix PLA and PETG in one print). Always ask; stock changes between runs.
3. Recipient's age and interests/theme (so charm proposals fit — e.g., avoid
   childish icons for teens) plus any reference photo.
4. Font choice — **after** rendering a multi-font preview image in Step 1.

**Dependencies:** Install missing Python packages from the skill root:
```bash
python3 -m pip install -r <skill>/requirements.txt
```
(On Windows, use `python` or `py -3`.)

## Workflow: New Sign from Scratch

### 1. Preview fonts and let the user choose
```bash
python3 <skill>/signkit/font_preview.py "Name" font_options_v1.png
```
Show the preview image to the user (at least 3 fonts when system fonts are
available, plus bundled SIL OFL fonts `Pacifico-Regular.ttf` and
`GreatVibes-Regular.ttf`). Put the chosen filename or full path in `font`.

### 2. Source or generate charm art (AI + parametric hybrid)
Choose the right tool per charm:
- **Organic pictorial charms** (shoes, dress forms, drama masks, paint palettes,
  cherries, animals): generate flat, 4-colour sticker art on a plain flat grey
  background (no gradients, no shadows, no text, no loose sparkles, **no hanging
  loops/eyelets** — attach uniform eyelets parametrically afterwards via
  `signkit.custom.attach_eyelets`):
  - **Tracing palette (mask keys, not final print colours):** black `(8,8,8)`,
    white `(250,250,250)`, base blue `(111,175,222)`, accent pink
    `(240,140,180)`. `trace_art.py` uses these fixed RGB values only to segment
    the image into the four `base`/`white`/`black`/`accent` layers; your user's
    actual filament colours are mapped separately in `config.json` via `colours`
    (and unused slots can be merged with charm `remap` or `drop_black`).
  - Generate **one icon per image** and pass the user's reference photo or
    earlier charm as `input_images` for style consistency.
  - For hanging charms with open cutouts (scissor finger loops, treble clefs,
    purse handles), pass `preserve_holes_min_mm2` (e.g., `3.5`) to `trace_art`
    so real interior holes stay open instead of being filled into a solid
    backing.
  - If no image-generation tool is available (or rate-limited), ask the user
    for flat sticker-style PNGs or build geometric silhouettes parametrically.
  - Save to `art/<theme>_<n>.png`. Record in `NOTES.md` that AI-generated art
    was used.
- **Geometric, typographic, or precision charms** (plaques, origami paper
  folds, emblems/compasses, keys, name tags): build directly as parametric
  Shapely vectors using `signkit.custom` (`text_polygon`, `curved_text`,
  `add_outline`, `attach_eyelets`) for sharper symmetry and guaranteed minimum
  stroke widths.

### 3. Create a working config
Copy `<skill>/configs/example_ava.json` (1 charm) or
`<skill>/configs/emma_journal_pen.json` (2 charms) into the working folder. Set:
- `name`, `font`, `colours` (actual hex values matching the user's loaded
  filaments — tell the user the exact AMS slot order to load).
- `charms`: `art`, `width`, `x`, and `from` (`"top"` or `"bottom"`, or explicit
  `y`). Art paths resolve relative to the config file first, then in
  `<skill>/assets/art/`.
- Optional style flags: `ring_inches`, `ring_wave_amp` / `ring_wave_n`,
  `touch_ring`, `name_black`, `drop_black`, charm `remap` or `whiten_black`.
  See [references/config-reference.md](./references/config-reference.md) for
  every key.

### 4. Iterate fast with preview-only, then build and slice-check
```bash
# Fast 2D layout/colour check (~2 s, skips 3D extrusion & 3MF):
python3 <skill>/signkit/sign.py config.json --preview-only

# Full 3D build + Bambu Studio CLI slice check:
python3 <skill>/signkit/sign.py config.json --slice
```
Outputs (`part_*.stl`, `<out>.3mf`, `<out>_preview.png`) are written next to the
config file (or pass `--out-dir <dir>`). For multi-colourway comparisons before
committing to 3D export, use `signkit.custom.render_colourways_grid`.

**Bambu Studio CLI (`--slice`):** `sign.py` automatically searches macOS
(`/Applications/BambuStudio.app/Contents/MacOS/BambuStudio`), Windows
(`C:\Program Files\Bambu Studio\bambu-studio.exe`), `PATH`, or the
`BAMBU_STUDIO` environment variable. If Bambu Studio is not installed, `--slice`
prints `slice SKIPPED` and leaves the `.3mf` intact — in that case, rely on the
geometry checks below plus visual preview inspection, and remind the user to
verify slicing in Bambu Studio before printing.

Verify the printed output on **every build**:
- `connected pieces: 1` (never deliver a multi-piece sign).
- `watertight=True` for every colour slot.
- `hanger hole centre x=0.000 mm` (hanger lug must sit centred on a top crest).
- `prime tower at (x, y)` (free bed corner, no collision).
- When sliced (`slice OK`): `filament changes` equals `active_colours - 1` in
  stacked mode, and `conflicts False`. Note that Bambu Studio CLI does not
  report GUI-only warnings (floating cantilevers, non-manifold edges), so always
  rely on the script's watertightness and support checks too.

### 5. Inspect preview, iterate, and deliver
- **Always open and visually inspect `<out>_preview.png`** against the user's
  reference before delivering. Use a new filename per iteration so image viewers
  do not serve cached renders.
- For multi-piece hanging signs, render **both** an *assembled hanging preview*
  (with jump-ring drops to catch colliding charms) and a *build-plate layout
  preview* (confirming prime-tower clearance). Check **outline consistency**
  across all charms (e.g., use `signkit.custom.add_outline` if one parametric
  charm looks borderless beside black-outlined charms).
- Fix alignment or proportions via config (`name_width`, `name_dx`, `name_dy`,
  charm `x` / `width` / `gap`) or updated art — never via ad-hoc geometry hacks.
- Deliver the final `.3mf` to the user's Downloads folder (`Path.home() / "Downloads"`)
  with a **new versioned filename per fix** (e.g., `Maya_Sign_v2.3mf`). If
  `~/Downloads` is not writable (e.g., sandboxed workspaces), keep the `.3mf`
  in the working folder and link it directly.
- Maintain a `NOTES.md` in the sign's working folder (next to `config.json`)
  recording the recipient/theme, exact AMS filament slot order, AI-art
  disclosure, and a one-line changelog per version (`v1`, `v2`, ...). Read
  `NOTES.md` first when resuming an existing sign project.
- State clearly in your reply whether `--slice` ran or was skipped (and that the
  file was not opened in the Bambu Studio GUI), along with the AMS slot order.

## Rules of the Road

- **Prefer stacked mode** (`"mode": "stacked"`): keeps filament swaps at
  `colours - 1` (~1h30–2h vs 2h30+ and 30+ swaps in `flush` mode). Only switch
  to `"mode": "flush"` if the user explicitly requests flat side-by-side art.
- **Multi-plate minimal-swap splits (5+ colours or mixed-palette charms):**
  When a design uses 5+ filaments or only a few small charms need an extra
  colour, split into 2+ plates with `signkit.custom.stack_and_export_plate`:
  keep shared colours (e.g., White & Black) in fixed AMS slots across plates so
  the user only swaps Slot 1 between plates, keep the large main plaque on a
  low-swap (2–3 swap) plate, and let single-colour plates automatically disable
  the prime tower (0 swaps).
- **Light/metallic bands over dark:** When stacking Gold, Yellow, or pastel
  `accent` layers directly on top of `black`, use `0.6–0.8 mm` (3–4 layers) so
  dark filament does not bleed through.
- **Readability beats cleverness**: if a dark/high-contrast sign reads poorly,
  invert it (light base + `"name_black": true`) before redrawing art.
- **Credit and disclose**: every AI-generated charm image must be noted in
  project notes and declared as AI-generated when published. Credit bundled
  fonts per [NOTICE.md](./NOTICE.md) (SIL OFL 1.1) and verify licences for any
  other font used.
- **Cross-platform**: keep commands pure Python (use `Path.home() / "Downloads"`,
  forward slashes or `pathlib`, avoid Unix-only `sed`/`grep` on Windows).
- **Restoring earlier versions**: when asked to "go back to vN", restate which
  colours, font, and charms that version used before rebuilding.

## Reference Guides (Read On Demand)

- **All config keys, sizing, stacked vs flush, wavy rings, and charm remapping:**
  [references/config-reference.md](./references/config-reference.md)
- **Upgrading an existing printed sign, adapting downloaded 3MFs (`loader3mf.py`),
  custom non-ring layouts, and overhang support checks:**
  [references/advanced-workflows.md](./references/advanced-workflows.md)
- **Art tracing quirks (RGBA, off-palette colours, colour-it-yourself), Bambu
  Studio CLI troubleshooting, and print lessons:**
  [references/troubleshooting.md](./references/troubleshooting.md)
- **Publishing a finished sign to MakerWorld (originality/AI checklist, package,
  upload steps, description template):**
  [references/makerworld-publish.md](./references/makerworld-publish.md)
