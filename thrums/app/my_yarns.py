"""The user's own yarns ("My Yarns"): one shareable yarn file per yarn (SPEC 7.3).

Files go to ``$XDG_CONFIG_HOME/thrums/yarns/`` in the same format as the
built-in library, so they can be shared or contributed (CONTRIBUTING-YARNS.md).
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from thrums.core.yarn import MY_YARNS_PREFIX, Yarn, library_document, my_yarn_id, slug
from thrums.io.native import atomic_write_text
from thrums.paths import user_yarns_dir


def path_for(yarn: Yarn, directory: Path | None = None) -> Path:
    """Where ``yarn`` is stored: the part of its id after the group, as a file name."""
    directory = directory or user_yarns_dir()
    name = yarn.id.split("/", 1)[1] if "/" in yarn.id else slug(yarn.id)
    group = yarn.id.split("/", 1)[0]
    stem = name if group == MY_YARNS_PREFIX.rstrip("/") else f"{group}--{name}"
    return directory / f"{stem}.json"


def save(yarn: Yarn, directory: Path | None = None) -> tuple[Yarn, Path]:
    """Store ``yarn`` in My Yarns (replacing a file for the same id).

    A yarn from the built-in library keeps its id, so the saved copy overrides
    the built-in one (for example with a measured WPI). A new yarn gets an id
    from its name. Returns the stored yarn and its file.
    """
    if not yarn.id:
        yarn = dataclasses.replace(yarn, id=my_yarn_id(yarn.name))
    problems = yarn.problems()
    if problems:
        raise ValueError(problems[0])
    path = path_for(yarn, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(library_document([yarn]), indent=2, ensure_ascii=False) + "\n"
    atomic_write_text(path, text)
    return yarn, path
