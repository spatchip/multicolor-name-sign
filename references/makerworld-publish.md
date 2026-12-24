# Publishing a Model on MakerWorld (Bambu Lab)

Anyone with a Bambu Lab account can publish a `.3mf` on MakerWorld in the
browser. The agent cannot log in or upload directly — prepare a clean upload
package and walk the user through the steps below.

## Originality & Licensing Checklist (Do First)

- **Base geometry:** Must be the user's own design or derived from a model whose
  licence permits remixes. If adapted from an existing MakerWorld model, publish
  it as a **Remix** linked to the original with a compatible licence.
- **AI-generated charm art:** Any AI-generated images (including the bundled
  sample art in `assets/art/`; see [NOTICE.md](../NOTICE.md)) **must** be
  declared as AI-generated on MakerWorld. Do not publish art that reproduces
  copyrighted characters or third-party artwork.
- **Fonts:** Bundled `Pacifico` and `Great Vibes` are licensed under SIL OFL 1.1
  (commercial and non-commercial model use permitted; credit the font and keep
  the OFL text if redistributing the `.ttf`). Verify the licence of any other
  font before publishing.
- **Privacy:** Avoid publishing real names of private individuals unless the
  user intentionally wants a customizable example name.

## Upload Package (`makerworld-package/`)

1. **Main `.3mf`** — 4-colour (or 3-colour), sliced-ready, 0.20 mm Standard,
   Bambu A1 profile with accurate filament colours and slot order. (Optionally
   include a second glue-on top-layer `.3mf`.)
2. **Real print photos (3–6)** — hero shot first, 4:3, clear lighting.
   MakerWorld requires photos of an actual physical print; renders may only be
   used as secondary images.
3. **Listing copy** — title, summary, description (template below), tags,
   category, licence, and print settings (weight, time, swaps from slice check).
4. **Optional source files** — attach config JSON / Python scripts if desired.

## Step-by-Step Upload

1. Sign in at <https://makerworld.com>, click **Upload** (top right) ->
   **Upload 3D Model**.
2. Drag in the `.3mf` (or use **File -> Share / Publish** inside Bambu Studio to
   upload the project together with its print profile).
3. Wait for processing, set the cover photo, and add the real print photos.
4. Fill in Title, Category (e.g., *Home -> Decor* or *Toys & Games*), Tags,
   Description, and Licence (e.g., CC BY-NC or CC BY — choose deliberately).
5. Add a **Print Profile**: Bambu A1, 0.4 mm nozzle, 0.20 mm Standard, plate
   type, filament colours in AMS slot order, and slicer weight/time/swaps.
6. Complete the **Originality** and **AI-Generated Content** declarations
   honestly.
7. Submit for review (typically a few hours to a day).

## Description Template

```text
Title: Personalised Multi-Colour Name Sign with Charms (AMS)

Summary:
Circular name sign / door hanger with raised script lettering and traced
multi-colour charms. Designed in stacked colour bands so a 4-colour sign prints
with only 3 filament changes on a Bambu Lab A1 + AMS lite.

Filament Slots (PLA Matte):
1. Ice Blue (base ring + backing)
2. White (name + charm highlights)
3. Black (charm outlines)
4. Light Pink (accent details)

Print Settings:
- Printer: Bambu Lab A1 + AMS lite
- Nozzle / Layer: 0.4 mm / 0.20 mm Standard
- Walls: 3 | Supports: None
- Filament changes: 3 | Weight: ~36 g | Time: ~1h40

AI Disclosure:
Charm artwork was AI-generated and traced into 3D vectors. Fonts and CAD
generator scripts are not AI-generated.

Credits:
- Font: Pacifico (Vernon Adams, SIL OFL 1.1) / Great Vibes (Robert Leuschke, SIL OFL 1.1)
```

Suggested tags: `name sign`, `door hanger`, `personalised`, `multicolor`, `AMS`,
`Bambu A1`, `gift`.
