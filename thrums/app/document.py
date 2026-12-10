"""Document: a draft plus undo history, dirty state, and change notification (SPEC 8).

All edits go through ``Document.execute``. A command is applied, then checked
against the HARD rules; if it breaks one (or raises ``CommandRejectedError``), the
draft is restored and the command is not recorded. No Qt here: views subscribe
with plain callbacks.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np

from thrums.app.commands import (
    EVERYTHING,
    Command,
    CommandRejectedError,
    Region,
    Touched,
    touched_by,
)
from thrums.core.drawdown import compute_drawdown, drawdown_columns, drawdown_rows
from thrums.core.model import BoolGrid, Draft
from thrums.core.validate import (
    DEFAULT_CONFIG,
    Location,
    Severity,
    ValidationConfig,
    Violation,
    hard_violations,
    validate,
)

ChangeListener = Callable[[frozenset[Region]], None]

# Changes the cached drawdown can absorb by recomputing only the touched ends and picks.
_GRID_REGIONS = frozenset(
    {Region.THREADING, Region.TIEUP, Region.TREADLING, Region.LIFTPLAN, Region.DRAWDOWN}
)

DEFAULT_UNDO_LIMIT = 1000


class Document:
    def __init__(
        self,
        draft: Draft,
        path: Path | None = None,
        *,
        undo_limit: int = DEFAULT_UNDO_LIMIT,
        config: ValidationConfig = DEFAULT_CONFIG,
    ) -> None:
        self.draft = draft
        self.path = path
        self.config = config
        self._undo_limit = max(1, undo_limit)
        self._done: list[Command] = []
        self._undone: list[Command] = []
        self._saved_at: int | None = 0  # len(_done) when last saved; None if unreachable
        self._merge_open = False  # may the next command merge into the top one?
        self._drawdown: BoolGrid | None = None
        self._violations: list[Violation] | None = None
        self._listeners: list[ChangeListener] = []
        self.last_rejection: list[Violation] = []
        # What the latest change touched, for listeners that repaint only that
        # (None: the whole of the changed regions).
        self.last_touched: Touched | None = None

    def set_config(self, config: ValidationConfig) -> None:
        """Validate with ``config`` from now on (for example a new sett margin)."""
        if config != self.config:
            self.config = config
            self._violations = None

    # ------------------------------------------------------------ change notification

    def on_changed(self, listener: ChangeListener) -> Callable[[], None]:
        """Call ``listener(regions)`` after every change. Returns an unsubscribe function."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _changed(self, regions: frozenset[Region], touched: Touched | None = None) -> None:
        if Region.DRAWDOWN in regions or Region.STRUCTURE in regions:
            if touched is not None and regions <= _GRID_REGIONS and self._drawdown is not None:
                self._drawdown = self._patched_drawdown(self._drawdown, touched)
            else:
                self._drawdown = None
        self.last_touched = touched if regions <= _GRID_REGIONS else None
        self._violations = None
        for listener in list(self._listeners):
            listener(regions)

    # ------------------------------------------------------------ editing

    def execute(self, cmd: Command) -> list[Violation]:
        """Apply ``cmd``. Returns [] on success, or the reasons it was refused.

        A refused command leaves the draft exactly as it was and is not recorded.
        """
        try:
            cmd.apply(self.draft)
        except CommandRejectedError as exc:
            return self._reject(exc.violations or [_violation(str(exc))])
        problems = [v for v in hard_violations(self.draft) if v.severity is Severity.HARD]
        if problems:
            cmd.revert(self.draft)
            return self._reject(problems)

        self.last_rejection = []
        touched = touched_by(cmd, self.draft)
        top = self._done[-1] if self._done else None
        if self._merge_open and top is not None and top.merge(cmd):
            if self._saved_at == len(self._done):
                self._saved_at = None  # the saved state was folded into the merge
        else:
            self._done.append(cmd)
            if len(self._done) > self._undo_limit:
                self._done.pop(0)
                self._saved_at = None if self._saved_at in (None, 0) else self._saved_at - 1
        if self._undone:
            if self._saved_at is not None and self._saved_at > len(self._done) - 1:
                self._saved_at = None  # the saved state was on the discarded redo branch
            self._undone.clear()
        self._merge_open = True
        self._changed(cmd.regions, touched)
        return []

    def _reject(self, problems: list[Violation]) -> list[Violation]:
        self.last_rejection = problems
        return problems

    def end_merge(self) -> None:
        """Stop the next command from merging into the last one (for example on mouse release)."""
        self._merge_open = False

    def undo(self) -> bool:
        if not self._done:
            return False
        cmd = self._done.pop()
        cmd.revert(self.draft)
        self._undone.append(cmd)
        self._merge_open = False
        self._changed(cmd.regions, touched_by(cmd, self.draft))
        return True

    def redo(self) -> bool:
        if not self._undone:
            return False
        cmd = self._undone.pop()
        cmd.apply(self.draft)
        self._done.append(cmd)
        self._merge_open = False
        self._changed(cmd.regions, touched_by(cmd, self.draft))
        return True

    @property
    def can_undo(self) -> bool:
        return bool(self._done)

    @property
    def can_redo(self) -> bool:
        return bool(self._undone)

    @property
    def undo_label(self) -> str | None:
        return self._done[-1].label if self._done else None

    @property
    def redo_label(self) -> str | None:
        return self._undone[-1].label if self._undone else None

    # ------------------------------------------------------------ saving state

    @property
    def dirty(self) -> bool:
        return self._saved_at != len(self._done)

    def mark_saved(self, path: Path | None = None) -> None:
        if path is not None:
            self.path = path
        self._saved_at = len(self._done)
        self._merge_open = False
        self._changed(frozenset({Region.META}))

    def mark_unsaved(self) -> None:
        """Treat the current state as not saved anywhere (for example a recovered draft)."""
        self._saved_at = None
        self._changed(frozenset({Region.META}))

    def replace_draft(self, draft: Draft) -> None:
        """Start over with ``draft`` (for example after opening a file): clears history."""
        self.draft = draft
        self._done.clear()
        self._undone.clear()
        self._saved_at = 0
        self._merge_open = False
        self._changed(EVERYTHING)

    # ------------------------------------------------------------ derived data

    def drawdown(self) -> BoolGrid:
        """The drawdown, cached until a change touches it. Do not modify the result."""
        if self._drawdown is None:
            self._drawdown = compute_drawdown(self.draft)
            self._drawdown.setflags(write=False)
        return self._drawdown

    def _patched_drawdown(self, old: BoolGrid, touched: Touched) -> BoolGrid:
        """The drawdown after a grid edit, recomputing only the touched ends and picks.

        Works on a copy: arrays handed out earlier never change under their holders.
        """
        dd = old.copy()
        if touched.ends:
            ends = np.fromiter(sorted(touched.ends), dtype=np.intp)
            dd[:, ends] = drawdown_columns(self.draft, ends)
        if touched.picks:
            picks = np.fromiter(sorted(touched.picks), dtype=np.intp)
            dd[picks, :] = drawdown_rows(self.draft, picks)
        dd.setflags(write=False)
        return dd

    def violations(self) -> list[Violation]:
        """All current violations (cached until the next change)."""
        if self._violations is None:
            self._violations = validate(self.draft, config=self.config)
        return list(self._violations)


def _violation(message: str) -> Violation:
    return Violation("command_rejected", Severity.HARD, Location(), message)
