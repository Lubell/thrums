"""The user's own looms ("My Looms"), stored as user presets (SPEC 6.2).

A loom set up in the loom editor can be saved here so that it appears in the
preset browser and the New Draft dialog. Files go to the user preset folder,
``$XDG_CONFIG_HOME/thrums/looms/``, in the shareable preset format.
"""

from __future__ import annotations

import dataclasses
import json
import unicodedata
from pathlib import Path

from thrums.core.loom import LoomPreset, LoomProfile, preset_from_profile, preset_to_dict, slugify
from thrums.io.native import atomic_write_text
from thrums.paths import user_looms_dir

MY_LOOMS = "My Looms"  # the manufacturer shown for the user's own looms
ID_PREFIX = "my-looms/"


def preset_id_for(name: str) -> str:
    """``my-looms/`` plus the name as a slug, accents folded ("Glimåkra" -> "glimakra")."""
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = slugify(folded)
    if not slug:
        raise ValueError("give the loom a name before saving it")
    return ID_PREFIX + slug


def path_for(name: str, directory: Path | None = None) -> Path:
    """Where a loom with this name is stored."""
    directory = directory or user_looms_dir()
    return directory / f"{preset_id_for(name).removeprefix(ID_PREFIX)}.json"


def save(profile: LoomProfile, directory: Path | None = None) -> tuple[LoomProfile, Path]:
    """Store ``profile`` as a user preset (replacing one with the same name).

    Returns the profile with ``preset_id`` set to the saved preset, and the file.
    """
    preset_id = preset_id_for(profile.name)
    preset: LoomPreset = preset_from_profile(
        profile, preset_id=preset_id, manufacturer=MY_LOOMS, model=profile.name
    )
    path = path_for(profile.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = preset_to_dict(preset)
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return dataclasses.replace(profile, preset_id=preset_id), path
