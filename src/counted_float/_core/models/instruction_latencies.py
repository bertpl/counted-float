"""This module defines the published instruction latencies of a CPU, and computes flop weights from them."""

from __future__ import annotations

import math
from typing import Annotated, Literal

from pydantic import Field

from .base import JsonReprModel
from .flop_type import FlopType
from .flop_weights import FlopWeights


# ==================================================================================================
#  Latency of 1 instruction
# ==================================================================================================
class Latency(JsonReprModel):
    """A `Latency` holds the published latency of 1 instruction, as a range in clock cycles.

    Either end of the range can be None. If both are None, the latency is not known.
    """

    note: str = ""
    min_cycles: float | None = None
    max_cycles: float | None = None

    def consensus(self) -> float:
        """Return the latency for the flop weights, or NaN if it is not known.

        This is the higher end of the range, because that agrees best with benchmark results. It is at least 1
        cycle.
        """
        match (self.min_cycles, self.max_cycles):
            case (None, None):
                return math.nan
            case (None, _):
                return max(1.0, self.max_cycles)  # ty: ignore[invalid-argument-type] -- non-None here
            case (_, None):
                return max(1.0, self.min_cycles)  # ty: ignore[invalid-argument-type] -- non-None per pattern
            case (_, _):
                return max(1.0, self.min_cycles, self.max_cycles)  # ty: ignore[invalid-argument-type] -- non-None


# ==================================================================================================
#  Instructions of x86 CPUs
# ==================================================================================================
class InstructionLatencies_SSE2(JsonReprModel):  # noqa: N801 -- established public API name
    """This model holds the latencies of the x86 instructions that a modern compiler uses for scalar floats.

    The name distinguishes them from the instructions of the old x87 FPU. Not all of them are part of SSE2:
    ROUNDSD is part of SSE4.1, and VFMADD213SD of FMA3.
    """

    # --------------------------------------------------------------------------
    #  Fields
    # --------------------------------------------------------------------------
    architecture: Literal["sse2"] = "sse2"

    ANDPD: Latency = Latency()  # abs(x)
    ROUNDSD: Latency = Latency()  # round        (float -> float)
    CVTSD2SI: Latency = Latency()  # double -> int
    CVTSI2SD: Latency = Latency()  # int -> double
    XORPD: Latency = Latency()  # -x
    UCOMISD: Latency = Latency()  # x < == > y, x < == > 0
    MAXSD: Latency = Latency()  # max(x,y)
    MINSD: Latency = Latency()  # min(x,y)
    ADDSD: Latency = Latency()  # x+y
    SUBSD: Latency = Latency()  # x-y
    MULSD: Latency = Latency()  # x*y
    DIVSD: Latency = Latency()  # x/y
    VFMADD213SD: Latency = Latency()  # x*y+z, fused
    SQRTSD: Latency = Latency()  # sqrt(x)

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def flop_weights(self) -> FlopWeights:
        """Return the flop weights that follow from the latencies.

        A flop type without an instruction, or with an unknown latency, has a missing weight.

        Raises:
            ValueError: If the latency of the instruction for ADD is not known.
        """
        return FlopWeights.from_abs_flop_costs(
            {
                FlopType.ABS: self.ANDPD.consensus(),
                FlopType.MINUS: self.XORPD.consensus(),
                FlopType.COMP: self.UCOMISD.consensus(),
                FlopType.RND: self.ROUNDSD.consensus(),
                FlopType.F2I: self.CVTSD2SI.consensus(),
                FlopType.I2F: self.CVTSI2SD.consensus(),
                FlopType.ADD: self.ADDSD.consensus(),
                FlopType.SUB: self.SUBSD.consensus(),
                FlopType.MUL: self.MULSD.consensus(),
                FlopType.DIV: self.DIVSD.consensus(),
                FlopType.FMA: self.VFMADD213SD.consensus(),
                FlopType.SQRT: self.SQRTSD.consensus(),
            }
        )


# ==================================================================================================
#  Instructions of ARM CPUs
# ==================================================================================================
class InstructionLatencies_ARM(JsonReprModel):  # noqa: N801 -- established public API name
    """This model holds the latencies of the ARM instructions that a compiler uses for scalar floats."""

    # --------------------------------------------------------------------------
    #  Fields
    # --------------------------------------------------------------------------
    architecture: Literal["arm"] = "arm"

    FABS: Latency = Latency()  # abs(x)
    FRINT: Latency = Latency()  # round        (float -> float)
    FCVTZS: Latency = Latency()  # double -> int
    SCVTF: Latency = Latency()  # int -> double
    FNEG: Latency = Latency()  # -x
    FCMP: Latency = Latency()  # x < == > y, x < == > 0
    FMAX: Latency = Latency()  # max(x,y)
    FMIN: Latency = Latency()  # min(x,y)
    FADD: Latency = Latency()  # x+y
    FSUB: Latency = Latency()  # x-y
    FMUL: Latency = Latency()  # x*y
    FDIV: Latency = Latency()  # x/y
    FMADD: Latency = Latency()  # x*y+z, fused
    FSQRT: Latency = Latency()  # sqrt(x)

    # --------------------------------------------------------------------------
    #  Main API
    # --------------------------------------------------------------------------
    def flop_weights(self) -> FlopWeights:
        """Return the flop weights that follow from the latencies.

        A flop type without an instruction, or with an unknown latency, has a missing weight.

        Raises:
            ValueError: If the latency of the instruction for ADD is not known.
        """
        return FlopWeights.from_abs_flop_costs(
            {
                FlopType.ABS: self.FABS.consensus(),
                FlopType.MINUS: self.FNEG.consensus(),
                FlopType.COMP: self.FCMP.consensus(),
                FlopType.RND: self.FRINT.consensus(),
                FlopType.F2I: self.FCVTZS.consensus(),
                FlopType.I2F: self.SCVTF.consensus(),
                FlopType.ADD: self.FADD.consensus(),
                FlopType.SUB: self.FSUB.consensus(),
                FlopType.MUL: self.FMUL.consensus(),
                FlopType.DIV: self.FDIV.consensus(),
                FlopType.FMA: self.FMADD.consensus(),
                FlopType.SQRT: self.FSQRT.consensus(),
            }
        )


# ==================================================================================================
#  InstructionLatencies
# ==================================================================================================
class InstructionLatencies(JsonReprModel):
    """An `InstructionLatencies` object holds the instruction latencies of 1 CPU, from 1 publisher.

    The field `architecture` of the latencies tells whether a file contains an `InstructionLatencies_SSE2` or
    an `InstructionLatencies_ARM`.
    """

    notes: list[str] | None = [""]  # noqa: RUF012 -- pydantic deep-copies field defaults per instance
    latencies: Annotated[
        InstructionLatencies_SSE2 | InstructionLatencies_ARM,
        Field(discriminator="architecture"),
    ]

    def flop_weights(self) -> FlopWeights:
        """Return the flop weights that follow from the latencies.

        A flop type without an instruction, or with an unknown latency, has a missing weight.

        Raises:
            ValueError: If the latency of the instruction for ADD is not known.
        """
        return self.latencies.flop_weights()
