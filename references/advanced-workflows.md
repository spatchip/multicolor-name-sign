# Advanced Workflows

Use these procedures when the task goes beyond a standard ring sign generated
by `signkit/sign.py`.

## 1. Upgrading an Existing Single-Colour Printed Sign

When starting from a single-colour 3MF/STL where the name is already fused into
the ring:

1. **Slice the existing mesh** with `manifold3d`:
   `Manifold.slice(z).to_polygons()` with even-odd polygon combination (note:
   `trimesh.section` requires `scipy`, whereas `manifold3d` is already
   installed).
2. **Fit the real font instead of clipping or smoothing the fused name.**
   Clipping/smoothing leaves jagged spikes and truncated letter joins. Instead,
   search `(scale, stroke_offset, dx, dy)` against the extracted inner name
   outline (maximizing Shapely IoU) with the matching font so the raised name
   uses clean, true glyphs.
3. **Inset the raised name** slightly (e.g., ~1.2 mm) if you want a visible
   base-colour outline border around the letters.
4. **Add full-coverage base pedestals under overhanging charms.**
   Never inset a pedestal underneath overhanging charm or overlay geometry — an
   inset of even 1.0 mm causes floating strands on real prints. Keep pedestal
   inset at `<= 0.05 mm` (or zero).
5. **Run a mandatory overhang support assertion before export:**
   Verify every upper colour band lies inside the footprint of the band directly
   below it:
   ```python
   unsupported = upper.difference(lower.buffer(-0.2))
   assert unsupported.area <= 0.5, f"UNSUPPORTED upper area: {unsupported.area:.2f} mm^2"
   ```
   (`signkit/sign.py` guarantees this by construction in stacked mode; custom
   scripts must assert it explicitly.)
6. **Optional glue-on top-layer export:** When the user already printed the base
   ring and only wants to print and glue the top accents/name, export the white
   (and charm) layers unioned into a single printable body.

## 2. Adapting a Downloaded Multi-Colour 3MF to a Bambu A1

Use `signkit/loader3mf.py` to inspect parts, face counts, extruder slots, and
true world-space bounding boxes:

```bash
python3 signkit/loader3mf.py downloaded_model.3mf
python3 signkit/loader3mf.py downloaded_model.3mf --json
```

Key rules when modifying a downloaded 3MF archive:
- **Use component world transforms from `3D/3dmodel.model`**, not the part
  matrices in `Metadata/model_settings.config`. A 3MF transform has 12 floats
  (3×3 rotation matrix in column order + `tx, ty, tz`). Computing true Z heights
  without applying both item and component transforms can be off by 2× or more.
- **Resize EVERY per-filament array** in `Metadata/project_settings.config`
  whenever the filament count `N` changes — especially:
  - `filament_colour` (`N`)
  - `flush_volumes_matrix` (`N * N`)
  - `flush_volumes_vector` (`2 * N`)
  - `filament_map` (`N`)
  Mismatched lengths cause Bambu Studio to error with
  *"Flush volumes matrix do not match"*.
- **Reduce filament swaps:** Keep base layers in one colour and merge visually
  similar colours by lightness. Swaps only happen on layers where two colours
  sit side-by-side.
- **Bed fit (>256 mm):** Scale proportionally in XY (preserve Z layer multiples)
  or split into multiple plates.
- **Removing keyring tabs:** Refit the outer contour in Shapely and re-extrude
  with `manifold3d` rather than relying on morphological opening (which often
  leaves stub remnants).
- **Different source printer (P1S, X1C, etc.):** Re-slice with A1 settings and
  keep the user's original downloaded file untouched.

## 3. Custom (Non-Ring) Plaques, Hanging Charms & Multi-Plate Builds

For baroque cartouches, plaques with dangling charms, stars, crests, or
multi-plate 5+ colour layouts, compose a short script using the reusable helpers
in **`signkit.custom`** alongside `signkit.trace_art.trace_art`:

- **`text_polygon` / `curved_text`**: non-zero-winding text rendering (safe for
  overlapping cursive joins and arched banners).
- **`attach_eyelets(piece, top_x=..., bot_x=..., r_out=3.3, r_in=1.5)`**:
  attaches uniform, durable base-colour jump-ring eyelets (`wall >= 1.8 mm`,
  `3.0 mm` hole for standard 8–10 mm jump rings). Always omit eyelets from AI
  charm prompts and add them parametrically afterwards.
- **`add_outline(sil, width_mm=0.85)`**: wraps a parametric silhouette (e.g., a
  key or logo) with a crisp continuous black outline so it matches traced
  sticker charms visually.
- **`trace_art(..., preserve_holes_min_mm2=3.5)`**: preserves real open cutouts
  (scissor finger loops, treble clef loops, handles) on dangling charms while
  filtering out tiny pinholes.
- **`pack_row` & `find_prime_tower`**: packs multi-piece plates cleanly on a
  256 mm Bambu A1 bed with guaranteed clearance for the 74 × 31 mm prime tower.
- **`stack_and_export_plate(placed, slot_specs, out_3mf, ...)`**:
  1. Computes top-down cumulative footprints (`upper ⊆ lower`) automatically.
  2. Runs the mandatory overhang support assertion (`unsupported.area <= 0.5 mm^2`).
  3. Applies `.buffer(0.025).buffer(-0.025)` cleanup before `Manifold.extrude`,
     checks `watertight=True`, and exports per-colour STLs + Bambu Studio 3MF.
  4. Automatically disables the prime tower (`enable_prime_tower="0"`) on
     1-colour (0-swap) standalone plates.
- **`render_plate_preview` & `render_colourways_grid`**: render 2D build-plate
  layouts and side-by-side multi-colourway comparisons in ~2 seconds before
  running 3D extrusion and slicing.

### Multi-Plate Minimal-Swap Pattern
When a design uses 5+ filaments or only a few charms need an accent colour:
1. Keep the large main plaque + matching charms on **Plate 1** in 3 colours
   (e.g., Base + White + Black = **only 2 swaps**).
2. Keep shared colours (**White**, **Black**) in fixed AMS slots (`Slot 2`,
   `Slot 3`) across plates so the user only swaps **Slot 1** between plates.
3. Put standalone single-colour charms on their own **0-swap plate** (prime
   tower disabled automatically by `build3mf` when `len(parts) == 1`).
4. When stacking light/metallic top layers (Gold, Yellow, pastel) over Black,
   use `0.6–0.8 mm` (3–4 layers) for full opacity.
