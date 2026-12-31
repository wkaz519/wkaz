"""Which of the four Kioku Duo layouts a window gets. No Qt, no Anki."""

from __future__ import annotations

from dataclasses import dataclass

STRIP_BELOW_HEIGHT = 500
BOOK_FROM_WIDTH = 820
TALL_FROM_WIDTH = 600
COLUMN_FROM_INSET = 60


@dataclass(frozen=True)
class Layout:
    name: str  # "strip", "book", "tall" or "pocket"
    column: str | None  # the side the phone keeps for its clock, if any


def choose(width: float, height: float, left: float = 0, right: float = 0) -> Layout:
    """Sizes and safe insets in points."""
    column = None
    if max(left, right) >= COLUMN_FROM_INSET:
        column = "left" if left > right else "right"
    if height < STRIP_BELOW_HEIGHT:
        name = "strip"
    elif width >= BOOK_FROM_WIDTH:
        name = "book"
    elif width >= TALL_FROM_WIDTH:
        name = "tall"
    else:
        name = "pocket"
    return Layout(name, column)
