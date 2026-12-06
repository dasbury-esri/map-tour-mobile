#!/usr/bin/env python3
"""Check a trip bundle (.trip.zip or folder) against schema/trip-bundle/ with the jsonschema package.

Also checks what JSON Schema can't: every photo path is in the bundle, and track.gpx is XML.
Shares no code with the writers it checks (the app's TripBundle.kt, the publisher's bundle.py).
Exit 0 if valid; prints each problem and exits 1 otherwise. Needs: pip install jsonschema
"""
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMAS = Path(__file__).resolve().parent.parent / "schema" / "trip-bundle"


def read_files(path: Path) -> dict:
    if path.is_dir():
        return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def main(path: Path) -> int:
    files = read_files(path)
    problems = []
    for name, schema_file in (("manifest.json", "manifest-v1.schema.json"), ("trip.geojson", "trip-v1.schema.json")):
        schema = json.loads((SCHEMAS / schema_file).read_text())
        Draft202012Validator.check_schema(schema)
        if name not in files:
            problems.append(f"{name}: missing")
            continue
        doc = json.loads(files[name])
        for e in Draft202012Validator(schema).iter_errors(doc):
            problems.append(f"{name} {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
        if name == "trip.geojson":
            for f in doc.get("features", []):
                for ph in (f.get("properties") or {}).get("photos") or []:
                    if isinstance(ph, dict) and ph.get("path") not in files:
                        problems.append(f"trip.geojson: photo {ph.get('path')!r} is not in the bundle")
    declared_pdf = ((json.loads(files["manifest.json"]).get("map") or {}).get("pdf")) if "manifest.json" in files else None
    if declared_pdf:
        if declared_pdf not in files:
            problems.append(f"manifest.json: map.pdf {declared_pdf!r} is not in the bundle")
        elif not files[declared_pdf].startswith(b"%PDF-"):
            problems.append(f"{declared_pdf}: does not start with %PDF-")
    declared_image = (((json.loads(files["manifest.json"]).get("map") or {}).get("image")) or {}).get("path") if "manifest.json" in files else None
    if declared_image:
        if declared_image not in files:
            problems.append(f"manifest.json: map.image {declared_image!r} is not in the bundle")
        elif not (files[declared_image].startswith(b"\xff\xd8") or files[declared_image].startswith(b"\x89PNG\r\n\x1a\n")):
            problems.append(f"{declared_image}: is not a JPEG or PNG")
    if "track.gpx" in files:
        try:
            ET.fromstring(files["track.gpx"])
        except ET.ParseError as e:
            problems.append(f"track.gpx: not well-formed XML ({e})")
    # In GitHub Actions each problem becomes an error annotation, readable without signing in.
    prefix = "::error title=Trip bundle invalid::" if os.environ.get("GITHUB_ACTIONS") else "INVALID "
    for p in problems:
        print(prefix + p)
    if not problems:
        n = len(json.loads(files["trip.geojson"])["features"])
        print(f"OK {path}: manifest and trip.geojson valid ({n} features), {sum(k.startswith('photos/') for k in files)} photos")
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: validate_trip_bundle.py BUNDLE")
    sys.exit(main(Path(sys.argv[1])))
