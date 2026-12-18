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


def known_only(data: Any, schema_name: str, definition: str) -> tuple[Any, list[str]]:
    """``data`` without the object properties the named schema definition does not know
    (where it allows no others), and the dotted paths of what was left out.

    For files from a newer minor format version (DECISIONS 2026-12-18, file formats):
    fields added later are left out rather than refused. Everything else is kept as it is,
    for the schema check to judge.
    """
    schema = json.loads(schema_path(schema_name).read_text(encoding="utf-8"))
    dropped: list[str] = []

    def resolve(node: Any) -> Any:
        while isinstance(node, dict) and "$ref" in node:
            node = schema["$defs"][str(node["$ref"]).rsplit("/", 1)[-1]]
        return node

    def branches(node: Any) -> list[Any]:
        return [resolve(b) for b in node.get("oneOf", []) + node.get("anyOf", [])]

    def strip(node: Any, value: Any, path: list[str]) -> Any:
        node = resolve(node)
        if not isinstance(node, dict):
            return value
        if isinstance(value, dict):
            if "properties" not in node:
                for branch in branches(node):
                    if isinstance(branch, dict) and "properties" in branch:
                        return strip(branch, value, path)
                return value
            props = node["properties"]
            out: dict[str, Any] = {}
            for key, item in value.items():
                if key in props:
                    out[key] = strip(props[key], item, [*path, key])
                elif node.get("additionalProperties") is False:
                    dropped.append(".".join([*path, key]))
                else:
                    out[key] = item
            return out
        if isinstance(value, list):
            items = node.get("items")
            if items is None:
                for branch in branches(node):
                    if isinstance(branch, dict) and "items" in branch:
                        items = branch["items"]
                        break
            if items is None:
                return value
            return [strip(items, item, [*path, str(i + 1)]) for i, item in enumerate(value)]
        return value

    return strip(schema["$defs"][definition], data, []), dropped
