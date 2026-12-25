"""This module holds the entry point of the `counted_float` script.

pip always installs the script, but its commands need `click`, which only comes with the `cli` extra. Without
that extra, the script prints what to install.
"""

import sys

from .compatibility import Capability, MissingCapabilityError


def main() -> None:
    """Run the command line, or exit with a message that says what to install if `click` is missing."""
    try:
        with Capability.CLI.required():
            # absolute, because a test simulates a failing import by matching this full module name
            from counted_float._core.cli import cli
    except MissingCapabilityError as e:
        # a user needs only the message, not a traceback
        sys.stderr.write(f"{e}\n")
        raise SystemExit(1) from None

    cli()
