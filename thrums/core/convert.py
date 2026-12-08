"""Conversion between control modes (SPEC 6.4).

Stage 1 provides ``to_liftplan``; ``to_treadling`` and ``change_loom`` arrive in stage 2.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from thrums.core.drawdown import selected_shafts
from thrums.core.model import ControlMode, Draft


def to_liftplan(draft: Draft) -> Draft:
    """Return a LIFTPLAN-mode copy of ``draft`` with an identical drawdown. Always lossless.

    The copy's loom keeps everything except the control mode and treadle count.
    """
    if draft.control_mode is ControlMode.LIFTPLAN:
        return draft.copy()
    loom = dataclasses.replace(draft.loom, control_mode=ControlMode.LIFTPLAN, num_treadles=None)
    shafts = draft.num_shafts
    out = draft.copy()
    out.loom = loom
    out.liftplan = selected_shafts(draft)
    out.tieup = np.zeros((0, shafts), dtype=np.bool_)
    out.treadling = np.zeros((draft.num_picks, 0), dtype=np.bool_)
    out.check_shapes()
    return out
