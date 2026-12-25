"""This module prints a tree of flop weights as a text table."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from rich.console import Console

    from counted_float._core.models import FlopType

    from .weights_tree import FlopWeightsTree


# ==================================================================================================
#  Tree view
# ==================================================================================================
class FlopWeightsTreeView:
    """A tree view is a text table of a flop weights tree, with a row per node and a column per flop type."""

    # These are the rich styles of a branch row, by depth; deeper branches take the last one. The 2 bright
    # backgrounds set a dark text color, because the light default text color of a dark terminal theme
    # is barely legible on them.
    _BRANCH_STYLE_BY_DEPTH = (
        "bold on #888888",
        "bold on #7777dd",
        "bold #333333 on #77dd77",
        "bold #333333 on #ee7777",
        "bold italic",
    )

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __init__(self, tree: FlopWeightsTree) -> None:
        """Lay out the rows and the columns; the columns are in ascending order of the root's weights."""
        self._rows = list(self._iter_rows(tree))
        self._label_width = 5 + max(len(row.connector + row.node.name) for row in self._rows)
        self._flop_types = tree.weights.get_sorted_flop_types()

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def show(self) -> None:
        """Print the table, split into as many blocks of columns as the console width requires."""
        # rich is imported here, because `import counted_float` loads this module and must stay fast
        from rich.console import Console

        console = Console()
        for flop_types in self._split_flop_types_into_blocks(console.width):
            self._show_block(console, flop_types)
            print()

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @classmethod
    def _iter_rows(
        cls, node: FlopWeightsTree, *, depth: int = 0, connector: str = "", child_indent: str = ""
    ) -> Iterator[_TreeRow]:
        """Iterate over the rows of a node and all nodes below it, from top to bottom.

        Args:
            node: Node to start from.
            depth: Number of levels between `node` and the root.
            connector: Line-drawing characters in front of the node's own name.
            child_indent: Prefix of the rows of all nodes below `node`.
        """
        yield _TreeRow(depth, connector, node)
        for child in node.children:
            if child is node.children[-1]:
                yield from cls._iter_rows(
                    child, depth=depth + 1, connector=f"{child_indent} └─", child_indent=f"{child_indent}   "
                )
            else:
                yield from cls._iter_rows(
                    child, depth=depth + 1, connector=f"{child_indent} ├─", child_indent=f"{child_indent} │ "
                )

    def _split_flop_types_into_blocks(self, console_width: int) -> list[list[FlopType]]:
        """Distribute the flop types over blocks that each fit the console, with at least 1 per block."""
        blocks: list[list[FlopType]] = []
        block_width = 0
        for flop_type in self._flop_types:
            column_width = self._column_width(flop_type)
            if not blocks or self._label_width + block_width + column_width > console_width:
                blocks.append([])
                block_width = 0
            blocks[-1].append(flop_type)
            block_width += column_width
        return blocks

    def _show_block(self, console: Console, flop_types: list[FlopType]) -> None:
        """Print a header and all rows, for the given flop types only."""
        header = "".join(flop_type.name.rjust(self._column_width(flop_type)) for flop_type in flop_types)
        console.print(" " * self._label_width + header, style="bold")

        for row in self._rows:
            text = row.node.name.ljust(self._label_width - len(row.connector))
            for flop_type in flop_types:
                text += self._format_weight(row.node.weights.weights[flop_type]).rjust(self._column_width(flop_type))
            if row.node.children:
                style = self._BRANCH_STYLE_BY_DEPTH[min(row.depth, len(self._BRANCH_STYLE_BY_DEPTH) - 1)]
                text = f"[{style}]{text}[/]"
            console.print(row.connector + text, highlight=False)

    @staticmethod
    def _column_width(flop_type: FlopType) -> int:
        """Return a width that leaves at least 1 space in front of the right-aligned column name."""
        return max(10, len(flop_type.name) + 1)

    @staticmethod
    def _format_weight(weight: float) -> str:
        """Format a weight for display; a missing one becomes a slash."""
        if math.isnan(weight):
            return "/ "
        elif isinstance(weight, int):
            return str(weight)
        else:
            return f"{weight:.2f}"


# ==================================================================================================
#  Rows
# ==================================================================================================
@dataclass(frozen=True)
class _TreeRow:
    """A tree row holds a node, its depth, and the line-drawing characters that connect it to its parent's row."""

    depth: int
    connector: str
    node: FlopWeightsTree
