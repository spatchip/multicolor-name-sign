# Troubleshooting & Print Lessons

Hard-won pitfalls from real multi-colour prints and Bambu Studio CLI runs.

## Charm Art & Tracing (`signkit/trace_art.py`)

- **RGBA / transparent PNGs:** AI image generators frequently output RGBA PNGs
  with transparent backgrounds. Converting directly with `.convert("RGB")` turns
  transparency black and destroys tracing. `trace_art.py` automatically
  composites RGBA/LA/P images onto neutral grey `(187, 187, 187)`, but you
  should still prompt generators for a plain flat grey background.
- **Off-palette base colours (e.g., lavender/purple):** `trace_art.py` snaps
  each pixel to the closest palette colour (`black`, `white`, `base` blue
  `(111, 175, 222)`, `accent` pink `(240, 140, 180)`, or background). Soft
  lavender `(176, 155, 215)` can snap to grey background (creating holes) or
  black. Recolour base-colour pixels to `(111, 175, 222)` with Pillow before
  tracing (save as `art/<name>_recoloured.png`) and set the actual filament hex
  in `config.json` under `colours.base`.
- **Unmistakable silhouettes:** Small internal dots or ambiguous shapes don't
  read well in 3D plastic (e.g., a dotted cookie can look like a film reel).
  Choose bold, high-contrast, iconic silhouettes.
- **Charm connectivity:** A charm that barely kisses the ring at a single vertex
  will snap off or print detached. Ensure `sil` overlaps the ring/backing by
  3–4 mm and verify `connected pieces: 1` in the build output.
- **Colour-it-yourself regions:** Set `"whiten_black": 21` on a charm config to
  erode large black fills into white interiors with black outlines so kids can
  colour them with markers. Even better: prompt the art generator to leave those
  areas white from the start.
- **3-colour signs (minimum swaps = 2):** Use `"remap": {"accent": "base"}` on
  charms to merge pink into the base colour; `sign.py` automatically omits the
  empty slot so the 3MF only defines 3 filaments.
- **Tracing user logos:** Upscale small raster logos 5× first, then map dark
  pixels to black `(8, 8, 8)`, light/red accents to white `(250, 250, 250)`,
  interior background disc to `(111, 175, 222)`, and exterior to grey `187`.
- **Dangling charms with open holes (scissors, clefs, handles):** Default
  `trace_art()` fills interior cutouts into a solid sticker backing. Pass
  `preserve_holes_min_mm2=3.5` (or `--preserve-holes 3.5` via CLI) so genuine
  cutouts stay open while tiny speckles are still removed.
- **Sandboxed Matplotlib cache warnings:** `signkit` now automatically sets a
  writable temporary `MPLCONFIGDIR` when `~/.matplotlib` is read-only.

## Geometry, Readability & Filament Strategy

- **Low-contrast dark signs:** A black ring swallows black charm outlines. If a
  dark-base sign looks muddy in the preview, invert it — use a light base colour
  (white, pastel, ice blue) and set `"name_black": true` so the name and charm
  outlines read sharply.
- **2-colour shortcut warning:** Assigning the same hex to both `base` and
  `black` still triggers an extra filament swap unless the parts share one slot.
- **Script font letter joins:** `sign.py` uses non-zero winding (not even-odd)
  so overlapping cursive joins do not carve notches. Use `"back_close": 1` when
  you want the backing plate to hug script letters tightly instead of filling
  gaps between strokes.
- **Do not mix PLA and PETG** in the same multi-colour print — they do not bond
  reliably and cause delamination between colour bands.
- **Confirm 4th filament availability** before designing a 4-colour layout
  (adding a 4th colour adds one swap and ~15 minutes).

## Bambu Studio CLI Quirks

- **Executable location:** Neither macOS
  (`/Applications/BambuStudio.app/Contents/MacOS/BambuStudio`) nor Windows
  (`C:\Program Files\Bambu Studio\bambu-studio.exe`) installs on `PATH`.
  `sign.py` searches standard paths automatically, or set `BAMBU_STUDIO=/path`.
- **Absolute paths only for `--export-3mf`:** Relative export paths can fail
  silently in Bambu Studio CLI.
- **Never pass `--load-settings` or `--load-filaments`:** These flags crash
  current Bambu Studio CLI builds. Embed settings directly inside the 3MF via
  `assets/bambu_template/` (must come from Bambu Studio 2.x; older 1.x templates
  silently reset every part to filament 1).
- **Harmless log noise:** `T65535 Invalid T command` in CLI stdout/stderr is
  benign and can be ignored.
- **Counting filament changes:** Count lines matching `^M620 S\d+A` in
  `Metadata/plate_1.gcode` and subtract `1` (the first `M620` is the initial
  filament load).
- **GUI-only warnings:** Bambu Studio CLI never surfaces floating-cantilever or
  non-manifold GUI warnings. Rely on `sign.py`'s `watertight=True` check and
  the stacked-band support invariant.
- **Long slice runs:** Always run with a timeout and inspect stdout/output files
  rather than piping indefinitely into `grep`.
