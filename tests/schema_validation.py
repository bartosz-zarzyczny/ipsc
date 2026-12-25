"""Walidacja odpowiedzi API względem schematów z spec/schemas."""
import json
import pathlib

import jsonschema
from referencing import Registry, Resource

SCHEMAS_DIR = pathlib.Path(__file__).parent.parent / "spec" / "schemas"


def _load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _registry() -> Registry:
    """Schematy odwołują się do siebie przez `$ref` z wartością `$id` (nazwa pliku)."""
    schemas = [_load(p) for p in SCHEMAS_DIR.glob("*.json")]
    return Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas
    )


def validate(data, schema_name: str) -> None:
    """Rzuca AssertionError, gdy dane nie pasują do schematu."""
    validator = jsonschema.Draft202012Validator(_load(SCHEMAS_DIR / schema_name), registry=_registry())
    errors = list(validator.iter_errors(data))
    assert not errors, f"Schema '{schema_name}' błędy:\n" + "\n".join(
        f"  {e.json_path}: {e.message}" for e in errors
    )
