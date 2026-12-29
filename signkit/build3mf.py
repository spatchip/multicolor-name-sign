#!/usr/bin/env python3
"""Write a multi-colour Bambu Studio 3MF (one object, one part per filament slot).

Uses the bundled ``assets/bambu_template`` (Bambu Lab A1 0.4 mm nozzle project
settings exported from Bambu Studio 2.x). Per-filament setting lists are resized
to match the exact number of parts (1..N) so Bambu Studio opens and slices
cleanly without flush-matrix mismatches.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Sequence
from xml.sax.saxutils import escape

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
_ASSETS_DIR = (HERE.parent / "assets") if (HERE.parent / "assets").is_dir() else (HERE / "_assets")
TEMPLATE_DIR = _ASSETS_DIR / "bambu_template"

_XML_ATTR_ENTITIES = {'"': "&quot;", "'": "&apos;"}


def _xml_attr(value: object) -> str:
    return escape(str(value), _XML_ATTR_ENTITIES)


def build3mf(
    parts: Sequence[tuple[str, str | Path, str]],
    out: str | Path,
    title: str = "Sign",
    wipe: tuple[float, float] = (6, 6),
    walls: int = 3,
    bed_center: tuple[float, float] = (128, 128),
    template_dir: str | Path | None = None,
    enable_prime_tower: bool | None = None,
) -> Path:
    """Package STL meshes into a ready-to-slice multi-colour Bambu Studio 3MF.

    Args:
        parts: Sequence of ``(label, stl_path, "#RRGGBB")`` in AMS slot order.
        out: Output ``.3mf`` path.
        title: Object name shown in Bambu Studio.
        wipe: ``(x, y)`` prime/wipe tower position in mm.
        walls: Number of wall loops (default 3).
        bed_center: ``(x, y)`` build-plate centre in mm (default ``(128, 128)`` for A1).
        template_dir: Optional override for the Bambu Studio template folder.
        enable_prime_tower: Override prime tower setting. Defaults to ``False`` for
            single-colour (1-part) plates and ``True`` for multi-colour (2+ part) plates.

    Returns:
        Resolved ``Path`` of the written ``.3mf`` file.
    """
    if not parts:
        raise ValueError("build3mf requires at least one part.")

    tpl = Path(template_dir) if template_dir is not None else TEMPLATE_DIR
    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = len(parts)

    settings_path = tpl / "Metadata" / "project_settings.config"
    with settings_path.open("r", encoding="utf-8") as fh:
        project_settings = json.load(fh)

    for key, val in list(project_settings.items()):
        if (
            isinstance(val, list)
            and len(val) == 2
            and not key.startswith("machine_")
            and key not in ("start_end_points", "extruder_ams_count")
        ):
            project_settings[key] = (val + [val[-1]] * max(0, n - len(val)))[:n]

    project_settings["filament_colour"] = [colour for *_, colour in parts]
    project_settings["flush_volumes_matrix"] = [
        ("0" if i == j else "300") for i in range(n) for j in range(n)
    ]
    project_settings["flush_volumes_vector"] = ["140"] * (2 * n)
    project_settings["filament_map"] = ["1"] * n
    project_settings["filament_map_mode"] = "Auto For Flush"
    project_settings["print_settings_id"] = "0.20mm Standard @BBL A1"
    project_settings["wall_loops"] = str(walls)
    project_settings["layer_height"] = "0.2"
    project_settings["initial_layer_print_height"] = "0.2"
    use_tower = (n > 1) if enable_prime_tower is None else bool(enable_prime_tower)
    project_settings["enable_prime_tower"] = "1" if use_tower else "0"

    for axis, coord in (("x", wipe[0]), ("y", wipe[1])):
        key = f"wipe_tower_{axis}"
        if isinstance(project_settings.get(key), list):
            project_settings[key] = [str(coord)] * len(project_settings[key])
        else:
            project_settings[key] = str(coord)

    meshes: list[tuple[np.ndarray, np.ndarray]] = []
    for _, stl_path, _ in parts:
        loaded = trimesh.load(str(stl_path))
        meshes.append((np.asarray(loaded.vertices), np.asarray(loaded.faces)))

    model_header = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
        'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
        'requiredextensions="p">\n'
        ' <metadata name="Application">BambuStudio-01.10.02.76</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
    )

    def _format_object(obj_id: int, mesh: tuple[np.ndarray, np.ndarray]) -> str:
        verts, faces = mesh
        vert_lines = "\n".join(
            f'    <vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in verts
        )
        tri_lines = "\n".join(
            f'    <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces
        )
        return (
            f' <object id="{obj_id}" p:UUID="{obj_id:08x}-61cb-4c03-9d28-80fed5dfa1dc" type="model">\n'
            f"  <mesh>\n"
            f"   <vertices>\n{vert_lines}\n   </vertices>\n"
            f"   <triangles>\n{tri_lines}\n   </triangles>\n"
            f"  </mesh>\n"
            f" </object>\n"
        )

    object_model_xml = (
        model_header
        + " <resources>\n"
        + "".join(_format_object(i + 1, mesh) for i, mesh in enumerate(meshes))
        + " </resources>\n <build/>\n</model>\n"
    )

    components_xml = "".join(
        f'    <component p:path="/3D/Objects/object_1.model" objectid="{i + 1}" '
        f'p:UUID="{0x00010000 + i:08x}-b206-40ff-9872-83e8017abed1" '
        f'transform="1 0 0 0 1 0 0 0 1 0 0 0" />\n'
        for i in range(n)
    )
    assembly_id = n + 1
    cx, cy = bed_center
    main_model_xml = (
        model_header
        + f' <resources>\n'
        + f'  <object id="{assembly_id}" p:UUID="00000004-61cb-4c03-9d28-80fed5dfa1dc" type="model">\n'
        + f"   <components>\n{components_xml}   </components>\n"
        + f"  </object>\n"
        + f" </resources>\n"
        + f' <build p:UUID="2c7c17d8-22b5-4d84-8835-1976022ea369">\n'
        + f'  <item objectid="{assembly_id}" p:UUID="00000002-b1ec-4553-aec9-835e5b724bb4" '
        + f'transform="1 0 0 0 1 0 0 0 1 {cx} {cy} 0" printable="1" />\n'
        + f" </build>\n"
        + f"</model>\n"
    )

    parts_xml = "".join(
        f'    <part id="{i + 1}" subtype="normal_part" '
        f'uuid="8f8a0997-3001-4c1a-8124-ef08393f4e{i:02x}">\n'
        f'      <metadata key="name" value="{_xml_attr(label)}"/>\n'
        f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
        f'      <metadata key="source_file" value="part_{i + 1}.stl"/>\n'
        f'      <metadata key="source_object_id" value="{i}"/>\n'
        f'      <metadata key="source_volume_id" value="0"/>\n'
        f'      <metadata key="extruder" value="{i + 1}"/>\n'
        f'      <mesh_stat face_count="{len(meshes[i][1])}" edges_fixed="0" '
        f'degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
        f"    </part>\n"
        for i, (label, _, _) in enumerate(parts)
    )

    total_faces = sum(len(mesh[1]) for mesh in meshes)
    model_settings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<config>\n"
        f'  <object id="{assembly_id}">\n'
        f'    <metadata key="name" value="{_xml_attr(title)}"/>\n'
        '    <metadata key="extruder" value="1"/>\n'
        f'    <metadata face_count="{total_faces}"/>\n'
        f"{parts_xml}"
        "  </object>\n"
        "  <plate>\n"
        '    <metadata key="plater_id" value="1"/>\n'
        '    <metadata key="plater_name" value=""/>\n'
        '    <metadata key="locked" value="false"/>\n'
        '    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
        "    <model_instance>\n"
        f'      <metadata key="object_id" value="{assembly_id}"/>\n'
        '      <metadata key="instance_id" value="0"/>\n'
        "    </model_instance>\n"
        "  </plate>\n"
        "</config>\n"
    )

    rel_template = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        ' <Relationship Target="{target}" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        "</Relationships>\n"
    )

    def _read_tpl(rel_path: str) -> bytes:
        return (tpl / rel_path).read_bytes()

    archive_files: dict[str, bytes] = {
        "[Content_Types].xml": _read_tpl("Content_Types.xml"),
        "_rels/.rels": rel_template.format(target="/3D/3dmodel.model").encode("utf-8"),
        "3D/3dmodel.model": main_model_xml.encode("utf-8"),
        "3D/_rels/3dmodel.model.rels": rel_template.format(
            target="/3D/Objects/object_1.model"
        ).encode("utf-8"),
        "3D/Objects/object_1.model": object_model_xml.encode("utf-8"),
        "Metadata/model_settings.config": model_settings_xml.encode("utf-8"),
        "Metadata/project_settings.config": json.dumps(project_settings, indent=4).encode("utf-8"),
        "Metadata/slice_info.config": _read_tpl("Metadata/slice_info.config"),
        "Metadata/cut_information.xml": _read_tpl("Metadata/cut_information.xml"),
    }

    if out_path.exists():
        out_path.unlink()
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, payload in archive_files.items():
            zf.writestr(arcname, payload)

    return out_path
