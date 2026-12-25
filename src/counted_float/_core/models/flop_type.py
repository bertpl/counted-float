"""This module defines the flop types, and how dictionaries with a flop type per key are stored in files."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pydantic import FieldSerializationInfo


class FlopType(StrEnum):
    """A `FlopType` is a type of floating-point operation that is counted separately and has its own weight.

    docs/flop_types.md lists the operations that count as each type, and docs/analysis_methodology.md explains
    how the weights are derived.

    The value of a member equals its name, such as "ADD". Files with weights use these names as JSON keys, so
    a published name must not change. The label, such as "x+y", is only used for printing.
    """

    ABS = "ABS"
    MINUS = "MINUS"
    COPYSIGN = "COPYSIGN"
    COMP = "COMP"
    RND = "RND"
    F2I = "F2I"
    I2F = "I2F"
    ADD = "ADD"
    SUB = "SUB"
    MUL = "MUL"
    DIV = "DIV"
    FMA = "FMA"
    SQRT = "SQRT"
    CBRT = "CBRT"
    EXP = "EXP"
    EXP2 = "EXP2"
    EXP10 = "EXP10"
    LOG = "LOG"
    LOG2 = "LOG2"
    LOG10 = "LOG10"
    POW = "POW"
    SIN = "SIN"
    COS = "COS"
    TAN = "TAN"
    ASIN = "ASIN"
    ACOS = "ACOS"
    ATAN = "ATAN"
    ATAN2 = "ATAN2"
    HYPOT = "HYPOT"
    HYPOT_XARG = "HYPOT_XARG"
    EXPM1 = "EXPM1"
    LOG1P = "LOG1P"
    FMOD = "FMOD"
    REMAINDER = "REMAINDER"
    SINH = "SINH"
    COSH = "COSH"
    TANH = "TANH"
    ASINH = "ASINH"
    ACOSH = "ACOSH"
    ATANH = "ATANH"
    DIST = "DIST"
    DIST_XARG = "DIST_XARG"
    SUMPROD = "SUMPROD"
    SUMPROD_XELEM = "SUMPROD_XELEM"
    GAMMA = "GAMMA"
    LGAMMA = "LGAMMA"
    ERF = "ERF"
    ERFC = "ERFC"

    @property
    def label(self) -> str:
        """Return the label that is used for printing, such as "x+y"."""
        return _LABELS[self]

    def long_name(self) -> str:
        """Return a text with the name and the label, such as "FlopType.ADD            [x+y]".

        The name is padded to the length of the longest one, so that the labels line up when several texts are
        printed below each other.
        """
        return f"FlopType.{self.name:<{_NAME_PAD}}  [{self.label}]"

    @classmethod
    def from_serialized_key(cls, key: str) -> FlopType:
        """Return the flop type with the given name, which is a key in a file.

        Raises:
            ValueError: If no flop type has this name. If the key were ignored, its weight would be missing
                without notice. Files from before version 2.0.0 have labels as keys, so they have to be
                generated again.
        """
        try:
            return cls[key]
        except KeyError:
            raise ValueError(f"unrecognized flop-type key {key!r}: not a FlopType name") from None


# `long_name` pads each name to this width.
_NAME_PAD = max(len(member.name) for member in FlopType)


# ==================================================================================================
#  Labels and serialized keys
# ==================================================================================================
# A label may change, because files don't contain labels.
_LABELS: dict[FlopType, str] = {
    FlopType.ABS: "abs(x)",
    FlopType.MINUS: "-x",
    FlopType.COPYSIGN: "copysign(x,y)",
    FlopType.COMP: "x<=y",
    FlopType.RND: "round",
    FlopType.F2I: "float->int",
    FlopType.I2F: "int->float",
    FlopType.ADD: "x+y",
    FlopType.SUB: "x-y",
    FlopType.MUL: "x*y",
    FlopType.DIV: "x/y",
    FlopType.FMA: "x*y+z",
    FlopType.SQRT: "sqrt(x)",
    FlopType.CBRT: "cbrt(x)",
    FlopType.EXP: "e^x",
    FlopType.EXP2: "2^x",
    FlopType.EXP10: "10^x",
    FlopType.LOG: "log(x)",
    FlopType.LOG2: "log2(x)",
    FlopType.LOG10: "log10(x)",
    FlopType.POW: "x^y",
    FlopType.SIN: "sin(x)",
    FlopType.COS: "cos(x)",
    FlopType.TAN: "tan(x)",
    FlopType.ASIN: "asin(x)",
    FlopType.ACOS: "acos(x)",
    FlopType.ATAN: "atan(x)",
    FlopType.ATAN2: "atan2(y,x)",
    FlopType.HYPOT: "hypot(x,y)",
    FlopType.HYPOT_XARG: "hypot(+arg)",
    FlopType.EXPM1: "expm1(x)",
    FlopType.LOG1P: "log1p(x)",
    FlopType.FMOD: "fmod(x,y)",
    FlopType.REMAINDER: "remainder(x,y)",
    FlopType.SINH: "sinh(x)",
    FlopType.COSH: "cosh(x)",
    FlopType.TANH: "tanh(x)",
    FlopType.ASINH: "asinh(x)",
    FlopType.ACOSH: "acosh(x)",
    FlopType.ATANH: "atanh(x)",
    FlopType.DIST: "dist(p,q)",
    FlopType.DIST_XARG: "dist(+arg)",
    FlopType.SUMPROD: "sumprod(p,q)",
    FlopType.SUMPROD_XELEM: "sumprod(+elem)",
    FlopType.GAMMA: "gamma(x)",
    FlopType.LGAMMA: "lgamma(x)",
    FlopType.ERF: "erf(x)",
    FlopType.ERFC: "erfc(x)",
}


def normalize_flop_type_keyed_dict(v: object, *, null_to_nan: bool) -> object:
    """Replace the string keys of a dictionary from a file by flop types.

    The models with a `dict[FlopType, ...]` field call this function before pydantic validates the field.

    Args:
        v: The value of the field. Keys that are flop types already are kept. A value that is not a dict is
            returned unchanged, so that pydantic raises its own error for it.
        null_to_nan: When True, None becomes NaN, which marks a missing value in the models for weights. JSON
            has no NaN, so files hold null.

    Raises:
        ValueError: If a string key is not the name of a flop type.
    """
    if not isinstance(v, dict):
        return v
    resolved: dict[FlopType, object] = {}
    for key, value in v.items():
        if isinstance(key, FlopType):
            member = key
        else:
            member = FlopType.from_serialized_key(str(key))
        if null_to_nan and value is None:
            resolved[member] = math.nan
        else:
            resolved[member] = value
    return resolved


def serialize_flop_type_keyed_dict[V](d: Mapping[FlopType, V], info: FieldSerializationInfo) -> dict[str, V]:
    """Return the dictionary with a string per key: the name of the flop type, as used in files.

    With the serialization context `{"display": True}`, the keys are the labels. `str()` and `show()` of a
    model use that context.
    """
    display = bool((info.context or {}).get("display"))
    return {(flop_type.label if display else flop_type.name): value for flop_type, value in d.items()}
