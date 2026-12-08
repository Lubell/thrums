"""Typed wrapper around JSON Schema validation (Draft 2020-12).

All use of the untyped ``jsonschema`` package goes through this module.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema

from thrums.resources import SCHEMAS_DIR


@cache
def _validator(name: str) -> Any:
    schema = json.loads((SCHEMAS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    cls = jsonschema.Draft202012Validator
    cls.check_schema(schema)
    return cls(schema)


def _path(error: Any) -> str:
    parts = [str(p + 1) if isinstance(p, int) else str(p) for p in error.absolute_path]
    return ".".join(parts) if parts else "(top level)"


def schema_errors(data: Any, schema_name: str) -> list[str]:
    """Plain-language problems with ``data`` under the named bundled schema; empty if valid."""
    validator = _validator(schema_name)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    return [f"{_path(e)}: {e.message}" for e in errors]


def schema_path(schema_name: str) -> Path:
    return SCHEMAS_DIR / f"{schema_name}.schema.json"
