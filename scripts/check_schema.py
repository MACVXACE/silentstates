"""Validate every output artifact in outputs/ against schema.json (v1.2.1).

Artifacts are matched to a schema definition by file stem (outbreaks.csv -> #/$defs/outbreak).
.csv, .json (a list of objects, or one object) and .jsonl are supported.
CSV encoding: an empty cell is null where the field allows null; nested fields (provenance, flags,
early_response_actions) are JSON-encoded cells; non-string scalars (integers, booleans) are parsed as JSON.
Artifacts with no mapped definition are listed and skipped. Exits 0 iff there are zero errors
(including when outputs/ is empty or missing).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

EXPECTED_VERSION = "1.2.1"
STEM_TO_DEF = {
    "outbreaks": "outbreak",
    "week_headers": "week_header",
    "filing_matrix": "filing_cell",
    "records_717": "form_717",
}
MAX_ERRORS_SHOWN = 20


def _allowed_types(prop, defs):
    """JSON types a property may take, following $ref / oneOf / anyOf / enum / const."""
    if "$ref" in prop:
        return _allowed_types(defs[prop["$ref"].split("/")[-1]], defs)
    types = set()
    t = prop.get("type")
    if t:
        types.update([t] if isinstance(t, str) else t)
    for key in ("oneOf", "anyOf"):
        for sub in prop.get(key, []):
            types |= _allowed_types(sub, defs)
    values = prop.get("enum", []) + ([prop["const"]] if "const" in prop else [])
    for v in values:
        types.add({str: "string", bool: "boolean", int: "integer", type(None): "null"}.get(type(v), "other"))
    return types


def _coerce(cell, types):
    if cell == "" and "null" in types:
        return None
    if "string" in types:
        return cell
    try:
        return json.loads(cell.lower() if cell in ("True", "False") else cell)
    except (json.JSONDecodeError, TypeError):
        return cell  # left as a string so the validator reports the type error


def _load_rows(path, def_schema, defs):
    if path.suffix == ".json":
        data = json.loads(path.read_text())
        return data if isinstance(data, list) else [data]
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    props = def_schema.get("properties", {})
    with open(path, newline="") as f:
        return [{k: _coerce(v, _allowed_types(props.get(k, {}), defs)) for k, v in row.items()}
                for row in csv.DictReader(f)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", required=True)
    ap.add_argument("--outputs", required=True)
    args = ap.parse_args(argv)

    schema = json.loads(Path(args.schema).read_text())
    Draft202012Validator.check_schema(schema)
    if schema.get("version") != EXPECTED_VERSION:
        print(f"check-schema: schema.json version {schema.get('version')!r} != {EXPECTED_VERSION}")
        return 1
    defs = schema["$defs"]

    out_dir = Path(args.outputs)
    artifacts = sorted(p for p in out_dir.rglob("*") if p.suffix in (".csv", ".json", ".jsonl")) if out_dir.is_dir() else []
    if not artifacts:
        print(f"check-schema: schema v{EXPECTED_VERSION} OK; {out_dir}/ has no artifacts; 0 errors")
        return 0

    total_errors = 0
    for path in artifacts:
        def_name = STEM_TO_DEF.get(path.stem)
        rel = path.relative_to(out_dir)
        if def_name is None:
            print(f"  SKIP {rel}: no schema definition mapped")
            continue
        validator = Draft202012Validator({"$defs": defs, "$ref": f"#/$defs/{def_name}"})
        rows = _load_rows(path, defs[def_name], defs)
        errors = [(i, e) for i, row in enumerate(rows, start=1) for e in validator.iter_errors(row)]
        total_errors += len(errors)
        print(f"  {'OK  ' if not errors else 'FAIL'} {rel}: {len(rows)} rows vs #/$defs/{def_name}, {len(errors)} errors")
        for i, e in errors[:MAX_ERRORS_SHOWN]:
            loc = "/".join(str(p) for p in e.absolute_path) or "<row>"
            print(f"       {rel} row {i} {loc}: {e.message[:200]}")
    print(f"check-schema: {total_errors} errors")
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
