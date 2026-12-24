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

## 3. Custom (Non-Ring) Stacked Layouts

For star, plaque, crest, or bespoke outlines, compose a standalone script using
`shapely`, `manifold3d`, `signkit.trace_art.trace_art`, and
`signkit.build3mf.build3mf`:

1. **Strict band nesting:** Every upper band's 2D footprint must lie completely
   inside the band below it (e.g., `black 0–2.0 mm` -> `pink 2.0–2.8 mm` ->
   `white 2.8–3.8 mm` -> `red 3.8–4.2 mm`).
2. **Layered outlines:** Build visible stepped borders by buffering outward from
   the top shape (e.g., `name` -> `+1.7 mm` mid band -> `+3.3 mm` base band)
   while keeping letter counters open (`shape.buffer(d).difference(counters.buffer(-d))`).
3. **High-contrast accent pads:** Place dark red or saturated accent details on
   a white under-band so colours stay bright rather than darkening over black.
4. **Fix touching-vertex non-manifold edges:** Apply
   `geom.buffer(0.03).buffer(-0.03)` to 2D polygons before `Manifold.extrude`,
   and union all solids per colour with `Manifold.batch_boolean(..., OpType.Add)`.
5. **Prime tower clearance:** On a 256 mm Bambu A1 bed, pick the first free
   corner that does not intersect the sign + 3 mm margin for the ~74 × 31 mm
   prime tower: `(6, 6)`, `(6, 219)`, `(176, 6)`, or `(176, 219)`.
