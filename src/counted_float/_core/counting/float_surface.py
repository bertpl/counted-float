"""This module lists the members of `float` that `CountedFloat` doesn't override, each with the reason.

A test checks that every name in `dir(float)` is either overridden in `CountedFloat` or listed here, and that
nothing else is listed. It therefore fails when a new Python version adds a member to `float`, which would
otherwise go uncounted without notice.

`math_surface` does the same for the functions of `math`.

The members are in 2 tables, by the class that defines them, because a new Python version can change both
classes, with different effects:

- A member that `float` defines may compute a value, so a change can affect the counting.
- A member that `object` defines computes no float value, so a change doesn't affect the counting.

The test also checks which class defines each member. For example, if `float` got a `__str__` of its own,
`str(x)` would print something else for a `CountedFloat`.
"""

# These members are defined by `float`. The reasons also help to decide about a new member that is similar to
# one of them.
_FLOAT_DEFINED_UNPATCHED: dict[str, str] = {
    "imag": (
        "plain +0.0 for every receiver, signs and nan payloads included: a compile-time constant "
        "of the port, per the cost model's constant-result convention (the receiver-dependent "
        "real / conjugate preserve countedness instead)"
    ),
    "hex": (
        "produces a str that leaves the algorithm; the hex digits are the mantissa's own nibbles, "
        "so the port emits no floating-point instruction -- the remaining work is integer/bit "
        "manipulation, which this library counts nowhere"
    ),
    "fromhex": (
        "preserves countedness: CPython wraps the parsed double through the subclass constructor, "
        "so the result is a CountedFloat; the strtod-shaped parse itself has no FlopType -- a "
        "stated gap (CountedFloat(3) costs I2F where fromhex('0x1.8p+1') costs nothing)"
    ),
    "__float__": (
        "the documented escape hatch: an explicit, uncounted exit from the counting model -- "
        "double->double identity, no instruction in the port. Safe because it is explicit at the "
        "call site, which is exactly what the implicit property access real lacks"
    ),
    "__bool__": (
        "truthiness is deliberately uncounted bookkeeping: the interpreter inserts it implicitly "
        "at every if/while/and/or/not/assert with no opt-out, and python -O elides assert "
        "entirely, so a count here would vary with interpreter flags; the algorithmic spelling "
        "x != 0.0 counts COMP"
    ),
    "__format__": (
        "formatting produces a str that leaves the algorithm; correctly-rounded decimal "
        "conversion is the machinery round(x, n) declares unmodeled -- except the '%' "
        "presentation type, which scales by 100 in binary64 first: one MUL, a labeled uncounted "
        "exception (unobservable from Python, and the result cannot re-enter the algorithm)"
    ),
    "__getnewargs__": (
        "pickling (protocol 2+) and copy/deepcopy: hands __new__ a plain-float 1-tuple, so "
        "round-trips rebuild a CountedFloat at zero count -- deserialization is not the "
        "algorithm converting an integer"
    ),
}
if hasattr(float, "__getformat__"):
    # The docstring of this helper tells users not to use it, so CPython may remove it. It is therefore listed
    # only where it exists.
    _FLOAT_DEFINED_UNPATCHED["__getformat__"] = (
        "structurally not a float operation: binds to the type and reads no value (its return "
        "string is endianness-dependent, so only existence is pinned)"
    )

# These members are defined by `object`. None of them computes a float value.
_OBJECT_PLUMBING = "object plumbing: computes no float value"

# For the members in this set, the test accepts either `float` or `object` as the class that defines them.
# `float` defines a `__getattribute__` of its own up to Python 3.12.4, and inherits that of `object` from
# 3.12.5 on (CPython gh-117482). Both behave the same.
_PROVENANCE_VARIES_BY_VERSION = frozenset({"__getattribute__"})
_OBJECT_DEFINED_UNPATCHED: dict[str, str] = {
    "__class__": _OBJECT_PLUMBING,
    "__dir__": _OBJECT_PLUMBING,
    "__getattribute__": _OBJECT_PLUMBING,
    "__init__": (
        "object.__init__ no-op: the narrowed __new__ is the sole arity gate, so "
        "CountedFloat(1.0, 2.0) fails in __new__ before this ever runs"
    ),
    "__setattr__": "refuses attribute mutation (empty __slots__), matching plain float",
    "__delattr__": "refuses attribute mutation (empty __slots__), matching plain float",
    "__sizeof__": (
        "reports memory, computes no float value (the byte count is build-dependent -- 3.14t "
        "differs -- so only existence is pinned)"
    ),
    "__subclasshook__": _OBJECT_PLUMBING,
    "__str__": (
        "presentation: float defines no __str__ of its own, so str(x) falls through "
        "object.__str__ to the loud CountedFloat.__repr__ -- the single presentation mechanism; "
        "provenance is pinned because a future float-defined __str__ would silently change what "
        "str(x) prints"
    ),
    "__getstate__": (
        "pickling: returns None because __slots__ is empty -- no instance state exists to "
        "serialize; pinned because it guards the __slots__ decision"
    ),
    "__reduce__": (
        "pickling: delegates through copyreg and rebuilds a CountedFloat at zero count; "
        "reachable only by direct call (pickle routes through __reduce_ex__)"
    ),
    "__reduce_ex__": (
        "pickling (protocols 0-1): routes through copyreg and float(), rebuilding a CountedFloat "
        "at zero count with no CountedFloat override participating -- pinned because that route "
        "is pure CPython machinery"
    ),
}
