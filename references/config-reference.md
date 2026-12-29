# Configuration Reference

`signkit/sign.py` is driven by a JSON configuration file. Every key except
`name` is optional.

## Top-Level Keys

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `name` | string | *(required)* | Text to render across the sign. |
| `font` | string | `"Pacifico-Regular.ttf"` | Filename in `assets/fonts/` or path to any `.ttf`/`.otf` font. |
| `out` | string | `"<name>_Sign.3mf"` | Output `.3mf` filename (preview saved as `<stem>_preview.png`). |
| `mode` | string | `"stacked"` | `"stacked"` (minimum swaps, stepped relief) or `"flush"` (flat side-by-side). |
| `ring_inches` | float | `0` | Outer ring diameter in inches (e.g., `7` for a 7 in ornament). Scales XY defaults proportionally; never scales Z heights. Overrides `ring_r_out` when non-zero. |
| `ring_r_out` | float | `88.0` | Outer ring radius in mm (ignored if `ring_inches > 0`). |
| `ring_width` | float | `8.0 * K` | Ring radial thickness in mm (`K = r_out / 88.0`). |
| `ring_wave_amp` | float | `0.0` | Scalloped/wavy ring amplitude in mm (scaled by `K`). `0` = plain circle; `2.0` gives a crisp scallop. |
| `ring_wave_n` | int | `16` | Number of waves around the ring circumference. Phase always places a crest at 12 o'clock (`x = 0`). |
| `lug_r` | float | `9.0 * K` | Outer radius of the top hanger lug in mm. |
| `hole_r` | float | `3.5 * K` | Inner radius of the hanger hole in mm. |
| `name_width` | float | `150.0 * K` | Target name width in mm (~150 for 3-letter names; script auto-shrinks if backing exceeds ring interior). |
| `boldness` | float | `0.8` | Stroke thickening applied to glyphs in final mm. |
| `name_dx` | float | `0.0` | Horizontal shift applied after fitting (mm), e.g. `-1.6` to sink a leading letter into the ring. |
| `name_dy` | float | `-3.0 * K` | Vertical offset of the name inside the ring (mm). |
| `backing` | float | `2.0` | Base-colour outline margin around letters (mm). |
| `back_close` | float | `4.0` | Gap-closing radius for the backing plate (mm). Smaller values (e.g., `1`) make backing hug script letters tightly; letter counters (holes in `a`, `o`, `e`) always remain open. |
| `touch_ring` | bool | `false` | Grows the name until its backing sinks into both sides of the ring, bridging any small remaining gap. |
| `gap` | float | `1.2` | Minimum clearance (mm) between auto-placed charms and the name letters. |
| `h_ring` | float | `3.0` | Base layer / ring height in mm (0.2 mm multiples recommended). |
| `h_backing` | float | `2.0` | Backing height in mm (`flush` mode only). |
| `h_art` | float | `0.8` | Raised charm height above ring in mm (`flush` mode only). |
| `bands` | object | `{"white":0.6,"black":0.4,"accent":0.4}` | Height (mm) of each upper colour band in `stacked` mode. Use `0.6–0.8` for light or metallic `accent` (Gold/Yellow/pastel) stacked over `black` to prevent dark bleed-through. |
| `colours` | object | `{"base":"#9FC5E8","white":"#FFFFFF","black":"#111111","accent":"#F4B6C8"}` | Hex preview & AMS slot colours. |
| `name_black` | bool | `false` | Prints the name in the black band over a white floor (stacked mode). Ideal with a light base colour so black lettering and charm outlines stay legible. |
| `drop_black` | bool | `false` | Removes the black band in stacked mode; accent sits directly on the white band. |
| `walls` | int | `3` | Wall loops written into the Bambu Studio project settings. |
| `bed_size` | float | `256.0` | Build plate size in mm (used for fit check, bed centre, and prime tower corners). |
| `charms` | array | `[]` | List of charm objects (see below). |

## Charm Object Keys

```json
{
  "art": "ballerina.png",
  "width": 55,
  "x": -55,
  "from": "top",
  "mirror": false,
  "remap": {"accent": "base"},
  "whiten_black": 0
}
```

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `art` | string | *(required)* | Image filename or path. Resolved relative to the config file first, then `<skill>/assets/art/`. |
| `width` | float | *(required)* | Traced silhouette width in mm. |
| `x` | float | *(required)* | Horizontal centre position in mm (`0` = sign centre). |
| `from` | string | `"top"` | Auto-placement direction (`"top"` or `"bottom"`): slides charm inward along Y until `gap` mm from the name. Ignored if `y` is provided. |
| `y` | float | *(auto)* | Explicit vertical centre position in mm. |
| `mirror` | bool | `false` | Horizontally flip the charm before placement. |
| `remap` | object | `{}` | Remap traced palette layers (e.g., `{"accent": "base"}` merges pink into the base colour for a 3-colour sign). Empty slots are omitted automatically. |
| `whiten_black` | int | `0` | Erosion kernel size (e.g., `21`) that turns interiors of large black shapes white while keeping outlines, creating colour-it-yourself regions for markers. |
| `preserve_holes_min_mm2` | float \| null | `null` | When set (e.g., `3.5`), preserves open interior cutouts >= this area (mm^2) in the traced silhouette (ideal for scissors finger loops, treble clefs, handles) instead of filling into a solid sticker backing. |
| `smooth_px` | float \| null | `null` | Overrides morphological silhouette smoothing radius in pixels (`22.0` default for solid charms; `2.5` default when `preserve_holes_min_mm2` is set). |

## Stacked Mode vs. Flush Mode

### Stacked Mode (Default — `"mode": "stacked"`)
Each colour occupies its own Z height band so the printer only swaps filaments
once per band transition (**`active_colours - 1` swaps total**):

1. `base`: `0.0` to `h_ring` (default `0–3.0 mm`) — ring, backing, charm silhouettes
2. `white`: `3.0–3.6 mm` — name + charm white/black/accent footprint
3. `black`: `3.6–4.0 mm` — charm black lines/details (+ name if `name_black: true`)
4. `accent`: `4.0–4.4 mm` — accent details

The visible colour of any point is its highest band, producing a crisp stepped
relief. Tested benchmarks on Bambu A1 (0.20 mm Standard):
- 4-colour sign (`Ava`): **3 changes**, ~1h38, ~36 g (vs. 30 changes and 2h20+ in flush mode).
- 3-colour 7-inch ornament: **2 changes**, ~2h incl. prime tower, 242 × 188 × 4.4 mm.

**Limitation:** A colour cannot appear directly above a band that sits higher in
the stack (e.g., black cannot print on top of the accent band).

### Flush Mode (`"mode": "flush"`)
Side-by-side colours share the same Z layers (`ring 0–3 mm`, `backing 0–2 mm`,
`white name 2–3 mm`, `charm black base 0–3 mm`, `raised charm art 3–3.8 mm`).
This forces filament swaps on every shared layer (~30+ swaps). Use only when the
user explicitly wants flat side-by-side art and accepts the extra print time and
purge waste.

## Wavy Rings & Hanger Symmetry

Set `"ring_wave_amp": 2.0` and `"ring_wave_n": 16` for a scalloped border.
`signkit/sign.py` locks the wave phase so a **crest sits at exactly 12 o'clock**
(`x = 0`) and raises the hanger lug onto that crest. Always confirm the build
log reports `hanger hole centre x=0.000 mm` and inspect the preview for visual
symmetry.

## Bundled Fonts (SIL OFL 1.1)

Located in `assets/fonts/` with full licence texts:
- **`Pacifico-Regular.ttf`** — sturdy, thick script strokes; prints reliably at
  most sizes (recommended default).
- **`GreatVibes-Regular.ttf`** — fancier calligraphy with thinner (~3 mm)
  strokes; bump `boldness` to `1.0` for durability.
