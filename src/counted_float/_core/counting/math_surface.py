"""This module lists the public `math` functions that need no replacement, each with the reason.

All other public `math` functions have a replacement that counts or reports. A test checks that every
function belongs to exactly 1 of these groups. So when a new Python version adds a function to `math`, that
test fails until someone decides how to count the function.
"""

_NOT_PATCHED_DUNDER = "counted already, through the CountedFloat dunder it dispatches to"
_NOT_PATCHED_INTEGER_DOMAIN = "integer domain: never operates on floats"
_MATH_NOT_PATCHED: dict[str, str] = {
    "floor": _NOT_PATCHED_DUNDER,
    "ceil": _NOT_PATCHED_DUNDER,
    "trunc": _NOT_PATCHED_DUNDER,
    "comb": _NOT_PATCHED_INTEGER_DOMAIN,
    "factorial": _NOT_PATCHED_INTEGER_DOMAIN,
    "gcd": _NOT_PATCHED_INTEGER_DOMAIN,
    "isqrt": _NOT_PATCHED_INTEGER_DOMAIN,
    "lcm": _NOT_PATCHED_INTEGER_DOMAIN,
    "perm": _NOT_PATCHED_INTEGER_DOMAIN,
}
