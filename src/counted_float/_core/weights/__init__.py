"""This package holds the flop weights, which say how expensive each flop type is compared to an addition.

- `builtin_weights` gives access to the weights that ship with the package, and `active_weights` holds the
  ones that are used now.
- `data_files` reads the files with the shipped data.
- `weights_tree` averages these data at each level of a hierarchy, such as CPU family and architecture, and
  `weights_tree_view` prints the result.
"""

from .active_weights import get_active_flop_weights, set_active_flop_weights
from .builtin_weights import BuiltInData, get_builtin_flop_weights, get_default_consensus_flop_weights
