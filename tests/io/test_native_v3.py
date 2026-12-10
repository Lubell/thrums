"""File format version 3: the draw cloth drawing (stage 11)."""

from __future__ import annotations

import copy
import json
from typing import Any

import numpy as np
import pytest

from tests.helpers import load_fixture
from thrums.core.drawcloth import start_drawing
from thrums.io import native
from thrums.io.native import DraftFormatError, draft_from_dict, draft_to_dict, dumps, migrate_2_to_3


def test_version_2_documents_migrate_to_the_thread_editor() -> None:
    data: dict[str, Any] = draft_to_dict(load_fixture("twill_2_2").draft)
    data["version"] = 2
    del data["drawing"]
    before = copy.deepcopy(data)
    out = migrate_2_to_3(data)
    assert data == before
    assert (out["version"], out["drawing"]) == (3, None)
    assert native.MIGRATIONS[2] is migrate_2_to_3
    assert draft_from_dict(data).drawing is None


def test_a_drawing_round_trips_as_rows_of_raised_ends() -> None:
    d = start_drawing(load_fixture("twill_2_2").draft)
    data = json.loads(dumps(d))
    assert data["drawing"][0] == [i + 1 for i in np.flatnonzero(d.drawing[0])]  # type: ignore[index]
    back = draft_from_dict(data)
    assert back == d
    assert back.drawing is not None


def test_a_bad_drawing_is_a_clear_error() -> None:
    data = draft_to_dict(start_drawing(load_fixture("twill_2_2").draft))
    data["drawing"][0] = [9]
    with pytest.raises(
        DraftFormatError, match="drawing pick 1 refers to end 9, but the draft has 4 ends"
    ):
        draft_from_dict(data)
    data["drawing"] = data["drawing"][:2]
    with pytest.raises(DraftFormatError, match="'drawing' has 2 rows, expected 4"):
        draft_from_dict(data)
