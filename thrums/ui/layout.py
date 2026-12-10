"""Where each part of a draft goes on the page, in cell units (no Qt).

The renderer, the canvas (stage 6), and the tests share this geometry, so a
click is always mapped back to the same cell that was drawn there.

Bands, with the threading above (the default American layout):

    end numbers  |                    |
    warp colors  |                    | treadle numbers
    threading    |  tie-up            |
    drawdown     |  treadling         | weft colors | pick numbers

with shaft numbers to the left of the threading. With the threading below,
the vertical order is reversed. In liftplan mode the liftplan takes the
treadling's place and there is no tie-up; its columns are numbered as shafts.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from thrums.convention import DEFAULT, Convention
from thrums.core.model import ControlMode, Draft, Quadrant


class Area(Enum):
    THREADING = "threading"
    TIEUP = "tieup"
    TREADLING = "treadling"
    LIFTPLAN = "liftplan"
    DRAWDOWN = "drawdown"
    WARP_COLORS = "warp_colors"
    WEFT_COLORS = "weft_colors"
    SHAFT_NUMBERS = "shaft_numbers"
    END_NUMBERS = "end_numbers"
    RIGHT_NUMBERS = "right_numbers"  # treadle numbers, or shaft numbers over a liftplan
    PICK_NUMBERS = "pick_numbers"


QUADRANT_AREAS: dict[Quadrant, Area] = {
    Quadrant.THREADING: Area.THREADING,
    Quadrant.TIEUP: Area.TIEUP,
    Quadrant.TREADLING: Area.TREADLING,
    Quadrant.LIFTPLAN: Area.LIFTPLAN,
    Quadrant.DRAWDOWN: Area.DRAWDOWN,
}

# Spacing, in cells.
MARGIN = 1.0
GUTTER = 1.0  # between threading/drawdown and between drawdown/treadling
COLOR_GAP = 0.5  # between a color band and its grid
LABEL_SHAFTS = 2.0  # width of the shaft-number column
LABEL_ENDS = 1.25  # height of the end-number row
LABEL_PICKS = 2.5  # width of the pick-number column


@dataclass(frozen=True)
class Block:
    """A rectangle of cells, and how the data grid maps onto it.

    The data grid has shape ``(rows, cols)`` before ``transposed`` is applied;
    ``cols`` and ``rows`` here are the displayed sizes. One-dimensional bands
    (colors, numbers) take data index ``i`` as cell ``(i, 0)``.
    """

    area: Area
    x: float  # left edge, in cells
    y: float  # top edge, in cells
    cols: int  # displayed columns
    rows: int  # displayed rows
    transposed: bool = False  # data rows become displayed columns
    flip_rows: bool = False  # data row 0 is drawn at the bottom
    flip_cols: bool = False  # data column 0 is drawn at the right

    def to_display(self, r: int, c: int) -> tuple[int, int]:
        """Data cell ``(r, c)`` to displayed ``(row, col)`` within the block."""
        dr, dc = (c, r) if self.transposed else (r, c)
        if self.flip_rows:
            dr = self.rows - 1 - dr
        if self.flip_cols:
            dc = self.cols - 1 - dc
        return dr, dc

    def to_data(self, dr: int, dc: int) -> tuple[int, int]:
        """Displayed ``(row, col)`` back to the data cell."""
        if self.flip_rows:
            dr = self.rows - 1 - dr
        if self.flip_cols:
            dc = self.cols - 1 - dc
        return (dc, dr) if self.transposed else (dr, dc)

    def data_boundary_col(self, i: int) -> int:
        """Displayed vertical line ``i`` (0..cols) as a count of data columns from the start.

        Lets the renderer place stronger rules every N ends counted from end 1,
        whichever side end 1 is drawn on.
        """
        return self.cols - i if self.flip_cols else i

    def data_boundary_row(self, i: int) -> int:
        return self.rows - i if self.flip_rows else i


@dataclass(frozen=True)
class Layout:
    """All blocks for one draft and convention, in cell units."""

    blocks: dict[Area, Block]
    width: float  # cells
    height: float  # cells
    convention: Convention

    def __getitem__(self, area: Area) -> Block:
        return self.blocks[area]

    def __contains__(self, area: object) -> bool:
        return area in self.blocks

    def hit(self, x: float, y: float) -> tuple[Area, int, int] | None:
        """The block and data cell under point ``(x, y)`` (in cells), if any."""
        for block in self.blocks.values():
            dc = x - block.x
            dr = y - block.y
            if 0 <= dc < block.cols and 0 <= dr < block.rows:
                r, c = block.to_data(int(dr), int(dc))
                return block.area, r, c
        return None


def compute_layout(
    draft: Draft,
    convention: Convention = DEFAULT,
    *,
    numbers: bool = True,
    colors: bool = True,
) -> Layout:
    """Place every block of ``draft`` according to ``convention``."""
    ends, picks, shafts = draft.num_ends, draft.num_picks, draft.num_shafts
    treadle = draft.control_mode is ControlMode.TREADLE
    right_cols = draft.num_treadles if treadle else shafts
    cv = convention

    # Horizontal positions.
    x_main = MARGIN + (LABEL_SHAFTS if numbers else 0.0)
    x_right = x_main + ends + GUTTER
    x_weft = x_right + right_cols + COLOR_GAP
    x_picknum = x_weft + (1 + COLOR_GAP if colors else 0.0)
    width = x_picknum + (LABEL_PICKS if numbers else 0.0) + (0.0 if numbers else MARGIN)

    # Vertical bands, listed from the drawdown outward.
    top_extra = (1 + COLOR_GAP if colors or numbers else 0.0) + (LABEL_ENDS if numbers else 0.0)
    if cv.threading_above:
        y_end_numbers = MARGIN
        y_warp = y_end_numbers + (LABEL_ENDS if numbers else 0.0)
        y_thread = MARGIN + top_extra
        y_draw = y_thread + shafts + GUTTER
        height = y_draw + picks + MARGIN
    else:
        y_draw = MARGIN
        y_thread = y_draw + picks + GUTTER
        y_warp = y_thread + shafts + COLOR_GAP
        y_end_numbers = y_warp + 1
        height = y_thread + shafts + top_extra + MARGIN

    pick_flip = not cv.picks_top_down
    shaft_flip = cv.threading_above  # shaft 1 next to the drawdown
    blocks: dict[Area, Block] = {
        Area.THREADING: Block(
            Area.THREADING,
            x_main,
            y_thread,
            ends,
            shafts,
            transposed=True,
            flip_rows=shaft_flip,
            flip_cols=cv.end1_right,
        ),
        Area.DRAWDOWN: Block(
            Area.DRAWDOWN,
            x_main,
            y_draw,
            ends,
            picks,
            flip_rows=pick_flip,
            flip_cols=cv.end1_right,
        ),
    }
    if treadle:
        blocks[Area.TIEUP] = Block(
            Area.TIEUP,
            x_right,
            y_thread,
            right_cols,
            shafts,
            transposed=True,
            flip_rows=shaft_flip,
        )
        blocks[Area.TREADLING] = Block(
            Area.TREADLING, x_right, y_draw, right_cols, picks, flip_rows=pick_flip
        )
    else:
        blocks[Area.LIFTPLAN] = Block(
            Area.LIFTPLAN, x_right, y_draw, right_cols, picks, flip_rows=pick_flip
        )
    if colors:
        blocks[Area.WARP_COLORS] = Block(
            Area.WARP_COLORS, x_main, y_warp, ends, 1, transposed=True, flip_cols=cv.end1_right
        )
        blocks[Area.WEFT_COLORS] = Block(
            Area.WEFT_COLORS, x_weft, y_draw, 1, picks, flip_rows=pick_flip
        )
    if numbers:
        blocks[Area.SHAFT_NUMBERS] = Block(
            Area.SHAFT_NUMBERS, MARGIN, y_thread, 1, shafts, flip_rows=shaft_flip
        )
        blocks[Area.END_NUMBERS] = Block(
            Area.END_NUMBERS,
            x_main,
            y_end_numbers,
            ends,
            1,
            transposed=True,
            flip_cols=cv.end1_right,
        )
        blocks[Area.RIGHT_NUMBERS] = Block(
            Area.RIGHT_NUMBERS, x_right, y_warp, right_cols, 1, transposed=True
        )
        blocks[Area.PICK_NUMBERS] = Block(
            Area.PICK_NUMBERS, x_picknum, y_draw, 1, picks, flip_rows=pick_flip
        )
    return Layout(blocks=blocks, width=width, height=height, convention=cv)


def cloth_layout(draft: Draft, convention: Convention = DEFAULT) -> Layout:
    """The drawdown alone, with a margin around it (for exporting the cloth)."""
    block = Block(
        Area.DRAWDOWN,
        MARGIN,
        MARGIN,
        draft.num_ends,
        draft.num_picks,
        flip_rows=not convention.picks_top_down,
        flip_cols=convention.end1_right,
    )
    return Layout(
        blocks={Area.DRAWDOWN: block},
        width=draft.num_ends + 2 * MARGIN,
        height=draft.num_picks + 2 * MARGIN,
        convention=convention,
    )
