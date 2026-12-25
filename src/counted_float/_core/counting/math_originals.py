"""This module holds the original `math` functions that our replacements call.

While a counting context is open, `math.sqrt` is a replacement that counts flops. It calls
`math_originals.sqrt` to compute the result.

At import, each name gets the function that `math` holds at that moment, or a stand-in when this Python version
lacks the function.

Each time that `math_patching` installs replacements, it first saves the current functions of `math` under the
same names in this module, because another package may have patched `math` in the meantime. `math_patching`
restores `math` from these names afterward.

The names are written out, because a type checker can't resolve a name that is created at runtime. A test
checks that they match the replacements in `math_patching`. The functions are not stored in a dict, because
reading a module attribute is faster.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Never

if TYPE_CHECKING:
    from collections.abc import Callable


# ==================================================================================================
#  Stand-ins for functions that this Python version lacks
# ==================================================================================================
def _unavailable_stand_in(name: str, minimum_version: str) -> Callable[..., Never]:
    """Build the stand-in for a `math` function that the running Python version lacks.

    No counting context ever calls a stand-in: the tables of replacements list a function only
    where `math` has it. The stand-ins exist so that every name in this module is callable on
    every supported Python version. A `None` would fail type checking where a replacement calls it.

    A stand-in is declared to return `Never`, because a type checker accepts a `Never` value both
    where a replacement returns `float` and where one returns `bool`.

    Args:
        name: Name of the `math` function that is missing here.
        minimum_version: First Python version providing it, for the raised message.

    Returns:
        A stand-in that raises `NotImplementedError` for any arguments.
    """

    def stand_in(*args: object, **kwargs: object) -> Never:
        """Raise the error that names the missing function."""
        raise NotImplementedError(f"math.{name} requires Python {minimum_version} or newer")

    return stand_in


_math_fma_unavailable = _unavailable_stand_in("fma", "3.13")
_math_fmax_unavailable = _unavailable_stand_in("fmax", "3.15")
_math_fmin_unavailable = _unavailable_stand_in("fmin", "3.15")
_math_isnormal_unavailable = _unavailable_stand_in("isnormal", "3.15")
_math_issubnormal_unavailable = _unavailable_stand_in("issubnormal", "3.15")
_math_signbit_unavailable = _unavailable_stand_in("signbit", "3.15")


# ==================================================================================================
#  Original functions
# ==================================================================================================
sqrt = math.sqrt
cbrt = math.cbrt
log = math.log
log2 = math.log2
log10 = math.log10
exp = math.exp
exp2 = math.exp2
pow = math.pow  # noqa: A001 -- the names in this module are those of the `math` functions
fma = getattr(math, "fma", _math_fma_unavailable)
sin = math.sin
cos = math.cos
tan = math.tan
asin = math.asin
acos = math.acos
atan = math.atan
atan2 = math.atan2
hypot = math.hypot
expm1 = math.expm1
log1p = math.log1p
fmod = math.fmod
fabs = math.fabs
sinh = math.sinh
cosh = math.cosh
tanh = math.tanh
asinh = math.asinh
acosh = math.acosh
atanh = math.atanh
degrees = math.degrees
radians = math.radians
dist = math.dist
prod = math.prod
fsum = math.fsum
copysign = math.copysign
isnan = math.isnan
isinf = math.isinf
isfinite = math.isfinite
isclose = math.isclose
gamma = math.gamma
lgamma = math.lgamma
erf = math.erf
erfc = math.erfc
remainder = math.remainder
sumprod = math.sumprod
fmax = getattr(math, "fmax", _math_fmax_unavailable)
fmin = getattr(math, "fmin", _math_fmin_unavailable)
isnormal = getattr(math, "isnormal", _math_isnormal_unavailable)
issubnormal = getattr(math, "issubnormal", _math_issubnormal_unavailable)
signbit = getattr(math, "signbit", _math_signbit_unavailable)

# These functions can't be counted; their replacements only report the call.
frexp = math.frexp
ldexp = math.ldexp
modf = math.modf
nextafter = math.nextafter
ulp = math.ulp
