"""Write one format fixture with the Thrums of an older stage (not collected by pytest).

The fixtures in this folder are files written by the Thrums that first wrote each
format version, so the tests can prove that today's Thrums still opens them. They
are made once and committed; never regenerate them with the current code, or they
stop being old files. Run from the root of a checkout of the tag named in
``README.md``, for example::

    git worktree add /tmp/thrums-stage-4 stage-4-done
    cd /tmp/thrums-stage-4 && uv run python /path/to/generate.py draft-v1 /path/to/out

It uses only what the old code already had, chosen per kind.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

FIXTURE = Path("tests/fixtures/point_twill.json")
BUILTIN_YARNS = Path("thrums/resources/yarns/builtin.json")


def _draft() -> Any:
    from thrums.io.native import draft_from_dict

    draft = draft_from_dict(json.loads(FIXTURE.read_text(encoding="utf-8"))["draft"])
    draft.meta.title = "Format fixture"
    draft.meta.author = "Thrums test suite"
    draft.meta.notes = "Written by an older Thrums to check that newer ones still open it."
    return draft


def _builtin_yarn() -> Any:
    from thrums.core.yarn import yarns_from_document

    data = json.loads(BUILTIN_YARNS.read_text(encoding="utf-8"))
    return yarns_from_document(data)[0]  # 8/2 unmercerized cotton


def _with_yarn(draft: Any) -> Any:
    from thrums.core.model import PaletteEntry
    from thrums.core.sett import Structure

    yarn = _builtin_yarn()
    draft.yarns = {yarn.id: yarn}
    draft.palette[0] = PaletteEntry(draft.palette[0].color, yarn.id)
    draft.sett_epcm = 8.0
    draft.ppcm = 7.5
    draft.structure = Structure.TWILL
    return draft


def _with_ravelry_fields(yarn: Any) -> Any:
    """Yarn schema 2 and draft format 5: a link, a put-up and a weight class. The put-up
    is one pound at 3360 yd, which is 8/2 cotton's grist by definition; the link and the
    weight class are plainly test values."""
    from dataclasses import replace

    from thrums.core.yarn import YarnPutUp

    return replace(
        yarn,
        link="https://example.com/yarns/cotton-8-2",
        put_up=YarnPutUp(453.59237, 3360, "yd"),
        weight_class="Test weight class",
    )


def _with_drawing(draft: Any) -> Any:
    from thrums.core.drawcloth import start_drawing

    return start_drawing(draft)


def main(kind: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    if kind.startswith("draft-v"):
        from thrums.io import native
        from thrums.io.native import CURRENT_VERSION

        version = int(kind.removeprefix("draft-v"))
        assert version == CURRENT_VERSION, f"this checkout writes version {CURRENT_VERSION}"
        draft = _draft()
        if version >= 2:
            draft = _with_yarn(draft)
        if version >= 3:
            draft = _with_drawing(draft)
        if version >= 4:
            from thrums.core.model import QuantityPlan

            draft.plan = QuantityPlan(finished_length_cm=180.0, pieces=2, extra_per_piece_cm=10.0)
        if version >= 5:
            (yarn,) = draft.yarns.values()
            draft.yarns = {yarn.id: _with_ravelry_fields(yarn)}
        native.save(draft, out / f"{kind}.thrums", backup=False)
    elif kind == "settings-v1":
        from thrums.app import settings as app_settings
        from thrums.app.settings import SETTINGS_VERSION, Settings
        from thrums.convention import EUROPEAN

        assert SETTINGS_VERSION == 1
        settings = Settings(
            theme="dark",
            convention=EUROPEAN,
            drawdown="color",
            grain=False,
            cell=24,
            strong_every=8,
            sidebar=False,
            recent=["/home/weaver/scarf.thrums"],
        )
        app_settings.save(settings, out / f"{kind}.json")
    elif kind == "loom-preset-v1":
        from thrums.app import my_looms
        from thrums.core.loom import PRESET_SCHEMA_VERSION, LoomProfile, LoomType
        from thrums.core.model import ControlMode, ShedType

        assert PRESET_SCHEMA_VERSION == 1
        profile = LoomProfile(
            "My countermarch",
            LoomType.FLOOR_COUNTERMARCH,
            8,
            10,
            ControlMode.TREADLE,
            ShedType.RISING,
            weaving_width_cm=100.0,
        )
        _, path = my_looms.save(profile, out)
        path.rename(out / f"{kind}.json")
    elif kind == "yarn-v1":
        from dataclasses import replace

        from thrums.app import my_yarns
        from thrums.core.yarn import YARN_SCHEMA_VERSION

        assert YARN_SCHEMA_VERSION == 1
        yarn = replace(_builtin_yarn(), id="my-yarns/cotton-8-2", name="My 8/2 cotton", wpi=None)
        _, path = my_yarns.save(yarn, out)
        path.rename(out / f"{kind}.json")
    elif kind == "yarn-v2":
        from dataclasses import replace

        from thrums.app import my_yarns
        from thrums.core.yarn import YARN_SCHEMA_VERSION

        assert YARN_SCHEMA_VERSION == 2
        yarn = replace(_builtin_yarn(), id="my-yarns/cotton-8-2", name="My 8/2 cotton", wpi=None)
        _, path = my_yarns.save(_with_ravelry_fields(yarn), out)
        path.rename(out / f"{kind}.json")
    elif kind == "wif-thrums":
        from thrums.io.wif import write_wif

        text = write_wif(_with_drawing(_with_yarn(_draft())))
        (out / "wif-from-thrums-stage-12.wif").write_bytes(text.encode("utf-8"))
    else:
        raise SystemExit(f"unknown kind {kind!r}")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]).resolve())
