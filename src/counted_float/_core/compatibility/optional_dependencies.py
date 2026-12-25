"""This module checks whether the packages of an extra are installed, before code uses them.

A capability is a part of this package that needs an extra, such as `pip install "counted-float[cli]"`. Each
member of `Capability` stands for 1 extra. The deprecated extra `numba` has no member, because it installs the
same packages as `benchmarking`.

`pyproject.toml` defines which packages an extra installs. This module reads the list from the metadata of the
installed `counted-float`, so a package that is added to an extra needs no change here. A test checks that
each member of `Capability` is the name of an extra in the metadata.

The check looks for installed packages, and doesn't import them. An import would need the name to import, such
as `cpuinfo`, but the metadata only holds the name to install, such as `py-cpuinfo`. A package that is
installed but broken therefore counts as available.
"""

import re
from collections.abc import Generator
from contextlib import contextmanager
from enum import StrEnum
from functools import cache
from importlib.metadata import PackageNotFoundError, distribution, metadata

_DISTRIBUTION_NAME = "counted-float"

# These patterns read a requirement such as
# `numpy>=2.1; (python_version == '3.13') and extra == 'benchmarking'`: the name is `numpy`, and the extra is
# `benchmarking`. The version and the other conditions are ignored, because the check only asks whether the
# package is installed.
_REQUIREMENT_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_EXTRA_MARKER = re.compile(r"""extra\s*==\s*['"]([^'"]+)['"]""")


class MissingCapabilityError(ImportError):
    """This error is raised when code needs an extra that is not installed."""


# ==================================================================================================
#  Capability
# ==================================================================================================
class Capability(StrEnum):
    """A `Capability` is a part of this package that only works when its extra is installed.

    The value of a member is the name of the extra in `pyproject.toml`.
    """

    CLI = "cli"
    FLOPS_BENCHMARKING = "benchmarking"

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def is_available(self) -> bool:
        """Return whether all packages that this capability needs are installed."""
        return all(_is_installed(name) for name in self.required_distributions())

    @contextmanager
    def required(self) -> Generator[None]:
        """Run the with-block only if this capability is available.

        The check comes before the block, so an ImportError inside the block is not mistaken for a missing
        extra.

        Raises:
            MissingCapabilityError: If a package of the extra is not installed; the message says what to
                install.
        """
        if not self.is_available():
            raise MissingCapabilityError(self.missing_message())

        yield

    def missing_message(self) -> str:
        """Return the message that says how to install the extra."""
        return f'This feature requires the "{self}" extra: pip install "{_DISTRIBUTION_NAME}[{self}]"'

    def required_distributions(self) -> frozenset[str]:
        """Return the names of the packages that the extra installs."""
        return _required_distributions(self)


# ==================================================================================================
#  Reading the installed metadata
# ==================================================================================================
@cache
def _declared_extras() -> frozenset[str]:
    """Return the names of all extras of this package."""
    return frozenset(metadata(_DISTRIBUTION_NAME).get_all("Provides-Extra") or ())


@cache
def _required_distributions(extra: str) -> frozenset[str]:
    """Return the names of the packages that an extra installs."""
    requirements = metadata(_DISTRIBUTION_NAME).get_all("Requires-Dist") or []
    return frozenset(
        name.group(1)
        for requirement in requirements
        if (marker := _EXTRA_MARKER.search(requirement)) and marker.group(1) == extra
        if (name := _REQUIREMENT_NAME.match(requirement))
    )


@cache
def _is_installed(distribution_name: str) -> bool:
    """Return whether a package is installed."""
    try:
        distribution(distribution_name)
    except PackageNotFoundError:
        return False
    return True
