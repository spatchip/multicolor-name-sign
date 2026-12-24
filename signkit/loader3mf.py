#!/usr/bin/env python3
"""Inspect parts, world-transformed bounding boxes, and extruder assignments in a Bambu 3MF."""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class PartMesh:
    """One world-transformed part mesh extracted from a 3MF archive."""

    object_id: str
    part_id: str
    extruder: int | None
    vertices: np.ndarray
    triangles: np.ndarray

    @property
    def bounds_min(self) -> np.ndarray:
        return self.vertices.min(axis=0)

    @property
    def bounds_max(self) -> np.ndarray:
        return self.vertices.max(axis=0)


def parse_transform(transform_str: str) -> np.ndarray:
    """Parse a 3MF 3x4 affine transform string (9 rotation values + tx, ty, tz) into a 4x4 matrix."""
    vals = [float(x) for x in transform_str.split()]
    if len(vals) != 12:
        raise ValueError(f"Expected 12 transform values, got {len(vals)}: {transform_str!r}")
    mat = np.eye(4)
    mat[:3, :3] = np.array(
        [
            [vals[0], vals[3], vals[6]],
            [vals[1], vals[4], vals[7]],
            [vals[2], vals[5], vals[8]],
        ]
    )
    mat[:3, 3] = vals[9:12]
    return mat


def _parse_model_objects(xml_text: str) -> dict[str, tuple[np.ndarray, np.ndarray, str]]:
    objects: dict[str, tuple[np.ndarray, np.ndarray, str]] = {}
    for match in re.finditer(r'<object id="(\d+)"[^>]*>(.*?)</object>', xml_text, re.DOTALL):
        body = match.group(2)
        verts = np.array(
            re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', body),
            dtype=float,
        ).reshape((-1, 3))
        tris = np.array(
            re.findall(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"', body),
            dtype=int,
        ).reshape((-1, 3))
        objects[match.group(1)] = (verts, tris, body)
    return objects


def _parse_extruders(model_settings_xml: str) -> dict[tuple[str, str], int]:
    extruders: dict[tuple[str, str], int] = {}
    for obj_match in re.finditer(
        r'<object id="(\d+)">(.*?)</object>', model_settings_xml, re.DOTALL
    ):
        obj_id = obj_match.group(1)
        for part_match in re.finditer(
            r'<part id="(\d+)"(.*?)</part>', obj_match.group(2), re.DOTALL
        ):
            part_id = part_match.group(1)
            ext_vals = re.findall(r'key="extruder" value="(\d+)"', part_match.group(2))
            extruders[(obj_id, part_id)] = int(ext_vals[0]) if ext_vals else 0
    return extruders


def load_meshes(path: str | Path) -> list[PartMesh]:
    """Load all built component meshes with world transforms and extruder slots from a 3MF file."""
    archive_path = Path(path)
    if not archive_path.is_file():
        raise FileNotFoundError(f"3MF file not found: {archive_path}")

    with zipfile.ZipFile(archive_path, "r") as zf:
        names = set(zf.namelist())
        main_xml = zf.read("3D/3dmodel.model").decode("utf-8")
        object_files = {
            name: _parse_model_objects(zf.read(name).decode("utf-8"))
            for name in names
            if name.startswith("3D/Objects/")
        }
        main_objects = _parse_model_objects(main_xml)

        extruders: dict[tuple[str, str], int] = {}
        if "Metadata/model_settings.config" in names:
            extruders = _parse_extruders(
                zf.read("Metadata/model_settings.config").decode("utf-8")
            )

    items = {
        m.group(1): parse_transform(m.group(2))
        for m in re.finditer(
            r'<item objectid="(\d+)"[^>]*transform="([^"]*)"', main_xml
        )
    }
    identity_str = "1 0 0 0 1 0 0 0 1 0 0 0"
    results: list[PartMesh] = []

    for obj_id, (verts, tris, body) in main_objects.items():
        if obj_id not in items:
            continue
        components = list(re.finditer(r"<component ([^>]*)/>", body))
        if not components and len(verts) > 0:
            mat = items[obj_id]
            rot_t = np.ascontiguousarray(mat[:3, :3].T)
            world = np.einsum("ij,jk->ik", verts, rot_t) + mat[:3, 3]
            results.append(
                PartMesh(
                    object_id=obj_id,
                    part_id=obj_id,
                    extruder=extruders.get((obj_id, obj_id)),
                    vertices=world,
                    triangles=tris,
                )
            )
            continue

        for comp in components:
            attrs = dict(re.findall(r'(\S+?)="([^"]*)"', comp.group(1)))
            part_id = attrs["objectid"]
            if "p:path" in attrs:
                file_key = "3D/Objects/" + attrs["p:path"].split("/")[-1]
                comp_verts, comp_tris, _ = object_files[file_key][part_id]
            else:
                comp_verts, comp_tris, _ = main_objects[part_id]

            mat = items[obj_id] @ parse_transform(attrs.get("transform", identity_str))
            rot_t = np.ascontiguousarray(mat[:3, :3].T)
            world = np.einsum("ij,jk->ik", comp_verts, rot_t) + mat[:3, 3]
            results.append(
                PartMesh(
                    object_id=obj_id,
                    part_id=part_id,
                    extruder=extruders.get((obj_id, part_id)),
                    vertices=world,
                    triangles=comp_tris,
                )
            )

    return results


# Backward-compatible tuple helper matching earlier scripts.
def meshes(path: str | Path) -> list[tuple[str, str, int | None, np.ndarray, np.ndarray]]:
    return [
        (p.object_id, p.part_id, p.extruder, p.vertices, p.triangles)
        for p in load_meshes(path)
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect part bounding boxes, face counts, and extruder slots in a 3MF file."
    )
    parser.add_argument("path", help="Path to input .3mf archive")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output as JSON")
    args = parser.parse_args(argv)

    parts = load_meshes(args.path)
    if args.as_json:
        payload = [
            {
                "object_id": p.object_id,
                "part_id": p.part_id,
                "extruder": p.extruder,
                "faces": int(len(p.triangles)),
                "min": np.round(p.bounds_min, 2).tolist(),
                "max": np.round(p.bounds_max, 2).tolist(),
            }
            for p in parts
        ]
        print(json.dumps(payload, indent=2))
    else:
        for p in parts:
            print(
                f"obj={p.object_id} part={p.part_id} extruder={p.extruder} "
                f"faces={len(p.triangles)} min={np.round(p.bounds_min, 2)} "
                f"max={np.round(p.bounds_max, 2)}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
