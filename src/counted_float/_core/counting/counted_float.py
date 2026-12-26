"""This module defines `CountedFloat`, the float type whose operators count flops.

An operator of `CountedFloat` does 3 things:

1. It lets `float` compute the result. This comes before the counting, because an operation that raises an
   error or returns `NotImplemented` counts nothing. An operator that refuses numpy operands checks for them
   only after `NotImplemented`, so that the check costs nothing when both operands are floats.
2. It adds the flops to the counts of the calling thread. Each operator writes out the `try`/`except` that
   finds these counts, because a shared helper would slow down every counted operation; see `thread_counter`.
3. It returns the result, as a `CountedFloat` when the result is a float that depends on a
   `CountedFloat` operand.

The cost model prices Python code as an imaginary C translation of it, the compiled port. An operand that is
not a `CountedFloat` is a constant: the compiled port knows its value at build time. Some constants make an
operation cheaper, or free. `constant_folding` counts most of these cases.

The rules are in docs/cost_model_rules.md. A citation such as "rule 1 - identity-folds-are-sign-exact" names a
rule from that page and an entry of docs/cost_model_interpretations.md.
"""

from __future__ import annotations

import operator
from math import copysign as _copysign  # a FlopCountingContext replaces math.copysign, so this keeps the original
from typing import TYPE_CHECKING, SupportsIndex, final

from counted_float._core.utils import get_imported_numpy

from .constant_folding import (
    count_div_with_constant_divisor,
    count_mod_with_constant_divisor,
    count_mul_with_identity_multiplier,
    count_pow_with_constant_base,
    count_pow_with_constant_exponent,
)
from .thread_counter import _TLS, _create_thread_state, thread_reporting_level
from .verbosity import report_uncounted_operation

if TYPE_CHECKING:
    from .thread_counter import CountsTarget


@final
class CountedFloat(float):
    """A `CountedFloat` is a float that counts the flops of the operations on it.

    It calculates like a plain float. When an operator returns a float that depends on the value, that float is
    a `CountedFloat` too. Code is therefore counted from its input values onward:

        with FlopCountingContext() as ctx:
            x = CountedFloat(2.0)
            y = x * x + 3.0
        ctx.flop_counts()  # 1 MUL and 1 ADD

    - **Constants:** a plain number, such as 3.0 above, is a constant that a compiler would know. Make each
      value that varies while the code runs a `CountedFloat`, because some constants make an operation
      cheaper, or free.
    - **Most `math` functions,** such as `math.sqrt`, count only while a `FlopCountingContext` is open. Otherwise,
      they return plain floats. Only `math.prod` and `math.sumprod` then still return a `CountedFloat`, because
      they use its operators.
    - **To stop counting a value,** convert it with `float(x)`.

    docs/known_limitations.md lists what is not counted.
    """

    # With empty slots, an instance has no `__dict__`. Setting an attribute or creating a weak reference then
    # raises the same error as for a plain float, and an instance takes less memory than with a `__dict__`.
    __slots__ = ()

    # `CountedFloat` can't be subclassed: `@final` tells this to type checkers, and this method enforces it at
    # runtime. Having no subclasses makes counting faster in 2 ways:
    # - An operator can test `type(other) is CountedFloat`, which is faster than `isinstance` for a plain
    #   float.
    # - An operator can create its result as a `CountedFloat`, without looking up the type of its operand.
    def __init_subclass__(cls, **kwargs: object) -> None:
        """Raise a TypeError, because `CountedFloat` can't be subclassed."""
        raise TypeError(
            "CountedFloat does not support subclassing: its operators trade that away for exact-type "
            "operand tests on the counting hot path.  Hold a CountedFloat in your own type instead."
        )

    # Counting numpy operations is not a goal of this package. This attribute makes numpy refuse a
    # `CountedFloat` as an operand, with 2 effects:
    # - `np.float64` is a subclass of `float`. When it is the left operand, numpy leaves the operation to the
    #   reflected operator of `CountedFloat`, which counts it.
    # - With an array, or with a numpy scalar that is not a `float`, such as `np.float32`, arithmetic and
    #   ordering comparisons raise a TypeError. Otherwise they would return an uncounted result, and
    #   converting that to `CountedFloat` later would hide the missing flops.
    #
    # Some numpy types ignore this attribute, so an operator with a `CountedFloat` as its left operand raises the
    # TypeError itself; see `_require_non_numpy_operand`. Only `==` and `!=` don't, because Python code expects
    # them to work between objects of any 2 types. docs/known_limitations.md lists the operations that don't
    # raise, and count nothing.
    __array_ufunc__ = None

    # --------------------------------------------------------------------------
    #  Constructor
    # --------------------------------------------------------------------------
    def __new__(cls, value: float | int) -> CountedFloat:
        """Create a `CountedFloat` from a number.

        An int counts I2F, because the compiled port has to convert it. Any other number counts nothing: a
        float needs no conversion, and the conversion of a `Decimal` or a `Fraction` has no flop type.

        A string works too, and counts nothing, because `float(value)` accepts it. The type hint leaves it
        out, because counted code is expected to convert numbers, not to parse text.

        Args:
            value: The number to convert; a bool is an int.
        """
        instance = super().__new__(cls, float(value))  # an int that is too large raises an error
        if isinstance(value, int):
            try:
                _TLS.flop_counts.I2F += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().I2F += 1
        return instance

    # --------------------------------------------------------------------------
    #  Text and hash
    # --------------------------------------------------------------------------
    def __repr__(self) -> str:
        """Return `CountedFloat(<value>)`, so that printed output shows whether a value is still counted.

        `str(x)`, `print(x)`, `f"{x}"` and `format(x, "")` use this method too, because `float` has no
        `__str__` of its own. Any other format, such as `f"{x:.2f}"` or `f"{x:>10}"`, prints the plain value.
        """
        return f"CountedFloat({float.__repr__(self)})"

    def __hash__(self) -> int:
        """Return the hash of the plain float; without this method, a class that defines `__eq__` has no hash."""
        return float.__hash__(self)

    # --------------------------------------------------------------------------
    #  Other methods of float
    # --------------------------------------------------------------------------
    # `imag` is not overridden. It is +0.0 for every value, so it is a constant for the compiled port, and a
    # plain float is the right result (docs/cost_model_rules.md, "How the port is built").
    @property
    def real(self) -> CountedFloat:
        """Return the value itself, which is the real part of any real number.

        This counts nothing, because the compiled port needs no instruction for it. The result is a
        `CountedFloat`, so that later operations on it are counted.
        """
        return self  # a copy would behave the same, because the value can't change

    def conjugate(self) -> CountedFloat:
        """Return the value itself, and count nothing, as for `real`."""
        return self

    def is_integer(self) -> bool:
        """Return whether the value is a whole number, counted as RND + COMP.

        CPython computes `floor(x) == x`, and so does the compiled port. The floor counts RND, not F2I,
        because its result is a float.

        For infinity and NaN, CPython returns before it computes anything. The count is still the same,
        because the price of a call doesn't depend on the value (docs/cost_model_rules.md, "The rules").
        """
        result = float.is_integer(self)
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.RND += 1
        cnt.COMP += 1
        return result

    def as_integer_ratio(self) -> tuple[int, int]:
        """Return the value as a ratio of 2 integers, and report that the call is not counted.

        Decomposing a float is integer work, which the cost model doesn't price. But dividing the 2 integers
        gives a plain float, whose operations are not counted either.

        The call is therefore reported like a call of `math.frexp`: at the verbosity level of the calling
        thread, and not at all while its counting is paused.

        Raises:
            UncountedOperationError: If the thread's verbosity level is ERROR, and its counting is not paused.
        """
        report_uncounted_operation(
            thread_reporting_level(), "float.as_integer_ratio", "its integer parts re-enter float math uncounted"
        )
        return float.as_integer_ratio(self)

    # --------------------------------------------------------------------------
    #  Operators with 1 operand
    # --------------------------------------------------------------------------
    # In the docstrings of the operators, x is the `CountedFloat` itself, and other is the other operand.
    def __abs__(self) -> CountedFloat:
        """Return `abs(x)`, counted as ABS."""
        result = float.__abs__(self)
        try:
            _TLS.flop_counts.ABS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ABS += 1
        return float.__new__(CountedFloat, result)

    def __neg__(self) -> CountedFloat:
        """Return `-x`, counted as MINUS."""
        result = float.__neg__(self)
        try:
            _TLS.flop_counts.MINUS += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MINUS += 1
        return float.__new__(CountedFloat, result)

    def __pos__(self) -> CountedFloat:
        """Return `+x`, which counts nothing, because the compiled port needs no instruction for it."""
        return float.__new__(CountedFloat, float.__pos__(self))

    # --------------------------------------------------------------------------
    #  Comparisons
    # --------------------------------------------------------------------------
    def __eq__(self, other: object) -> bool:
        """Return `x == other`, counted as COMP; Python also calls this method for `other == x`."""
        result = float.__eq__(self, other)
        if result is NotImplemented:
            return NotImplemented  # Python then tries the method of the other operand
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    def __ne__(self, other: object) -> bool:
        """Return `x != other`, counted as COMP; Python also calls this method for `other != x`."""
        result = float.__ne__(self, other)
        if result is NotImplemented:
            return NotImplemented
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    def __lt__(self, other: float) -> bool:
        """Return `x < other`, counted as COMP."""
        result = float.__lt__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    def __le__(self, other: float) -> bool:
        """Return `x <= other`, counted as COMP."""
        result = float.__le__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    def __gt__(self, other: float) -> bool:
        """Return `x > other`, counted as COMP."""
        result = float.__gt__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    def __ge__(self, other: float) -> bool:
        """Return `x >= other`, counted as COMP."""
        result = float.__ge__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        try:
            _TLS.flop_counts.COMP += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().COMP += 1
        return result

    # --------------------------------------------------------------------------
    #  Rounding and conversion to int
    # --------------------------------------------------------------------------
    def __round__(  # ty: ignore[incompatible-method-override] -- float's stub narrows return per overload; this is the union
        self, n: SupportsIndex | None = None
    ) -> int | float:
        """Return `round(x, n)`, counted by the value of n.

        - None, the default: F2I, and the result is an int
        - 0: RND, and the result is a `CountedFloat`
        - any other value: MUL + RND + DIV, and the result is a `CountedFloat`

        For any other value, the compiled port multiplies by a power of 10, rounds, and divides by the same
        power of 10. The division doesn't become a multiplication, because a power of 10 has no exact
        reciprocal.

        CPython itself rounds with a decimal conversion. The cost of that conversion depends on the value, so
        the cost model leaves it out (docs/cost_model_pricing.md, "Decomposed operations").
        """
        result = float.__round__(self, n)  # infinity and NaN raise an error when n is None
        if n is None:
            try:
                _TLS.flop_counts.F2I += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().F2I += 1
            return result
        if operator.index(n) == 0:
            try:
                _TLS.flop_counts.RND += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().RND += 1
        else:
            try:
                cnt: CountsTarget = _TLS.flop_counts
            except AttributeError:  # first counted op on this thread
                cnt: CountsTarget = _create_thread_state()
            cnt.note("nonzero ndigits -> scale, round, unscale")
            cnt.MUL += 1
            cnt.RND += 1
            cnt.DIV += 1

        return float.__new__(CountedFloat, result)

    def __floor__(self) -> int:
        """Return `math.floor(x)`, counted as F2I."""
        result = float.__floor__(self)  # infinity and NaN raise an error
        try:
            _TLS.flop_counts.F2I += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().F2I += 1
        return result

    def __ceil__(self) -> int:
        """Return `math.ceil(x)`, counted as F2I."""
        result = float.__ceil__(self)  # infinity and NaN raise an error
        try:
            _TLS.flop_counts.F2I += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().F2I += 1
        return result

    def __int__(self) -> int:
        """Return `int(x)`, counted as F2I."""
        result = float.__int__(self)  # infinity and NaN raise an error
        try:
            _TLS.flop_counts.F2I += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().F2I += 1
        return result

    def __trunc__(self) -> int:
        """Return `math.trunc(x)`, counted as F2I."""
        result = float.__trunc__(self)  # infinity and NaN raise an error
        try:
            _TLS.flop_counts.F2I += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().F2I += 1
        return result

    # --------------------------------------------------------------------------
    #  Arithmetic
    # --------------------------------------------------------------------------
    def __add__(self, other: float) -> CountedFloat:
        """Return `x + other`, counted as ADD.

        A constant -0.0 counts nothing, because adding it never changes x. A constant +0.0 does count, because
        adding it turns -0.0 into +0.0 (rule 1 - identity-folds-are-sign-exact).
        """
        result = float.__add__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is not CountedFloat and other == 0.0 and _copysign(1.0, other) < 0.0:
            return float.__new__(CountedFloat, result)  # adding the constant -0.0 counts nothing
        try:
            _TLS.flop_counts.ADD += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ADD += 1
        return float.__new__(CountedFloat, result)

    def __radd__(self, other: float) -> CountedFloat:
        """Return `other + x`, counted as in `__add__`."""
        result = float.__radd__(self, other)
        if result is NotImplemented:
            return NotImplemented
        if type(other) is not CountedFloat and other == 0.0 and _copysign(1.0, other) < 0.0:
            return float.__new__(CountedFloat, result)  # adding the constant -0.0 counts nothing
        try:
            _TLS.flop_counts.ADD += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().ADD += 1
        return float.__new__(CountedFloat, result)

    def __sub__(self, other: float) -> CountedFloat:
        """Return `x - other`, counted as SUB.

        A constant +0.0 counts nothing, because subtracting it never changes x. A constant -0.0 does count,
        because subtracting it turns -0.0 into +0.0 (rule 1 - identity-folds-are-sign-exact).
        """
        result = float.__sub__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is not CountedFloat and other == 0.0 and _copysign(1.0, other) > 0.0:
            return float.__new__(CountedFloat, result)  # subtracting the constant +0.0 counts nothing
        try:
            _TLS.flop_counts.SUB += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SUB += 1
        return float.__new__(CountedFloat, result)

    def __rsub__(self, other: float) -> CountedFloat:
        """Return `other - x`, counted as SUB.

        A constant -0.0 counts MINUS, because `-0.0 - x` equals `-x` for every x. A constant +0.0 still counts
        SUB, because `0.0 - x` differs from `-x` when x is +0.0 (rule 1 - identity-folds-are-sign-exact).
        """
        result = float.__rsub__(self, other)
        if result is NotImplemented:
            return NotImplemented
        if type(other) is not CountedFloat and other == 0.0 and _copysign(1.0, other) < 0.0:
            try:
                cnt: CountsTarget = _TLS.flop_counts
            except AttributeError:  # first counted op on this thread
                cnt: CountsTarget = _create_thread_state()
            cnt.note("constant minuend -0.0 -> sign flip")
            cnt.MINUS += 1
            return float.__new__(CountedFloat, result)
        try:
            _TLS.flop_counts.SUB += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().SUB += 1
        return float.__new__(CountedFloat, result)

    def __mul__(self, other: float) -> CountedFloat:
        """Return `x * other`, counted as MUL.

        A constant 1.0 counts nothing, and a constant -1.0 counts MINUS
        (rule 1 - identity-folds-are-sign-exact).
        """
        result = float.__mul__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        # The type test comes first, so that the 2 comparisons never run on a `CountedFloat`: its `==` would
        # count a COMP.
        if type(other) is not CountedFloat and (other == 1.0 or other == -1.0):
            count_mul_with_identity_multiplier(other)
            return float.__new__(CountedFloat, result)
        try:
            _TLS.flop_counts.MUL += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)

    def __rmul__(self, other: float) -> CountedFloat:
        """Return `other * x`, counted as in `__mul__`."""
        result = float.__rmul__(self, other)
        if result is NotImplemented:
            return NotImplemented
        if type(other) is not CountedFloat and (other == 1.0 or other == -1.0):
            count_mul_with_identity_multiplier(other)
            return float.__new__(CountedFloat, result)
        try:
            _TLS.flop_counts.MUL += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().MUL += 1
        return float.__new__(CountedFloat, result)

    def __truediv__(self, other: float) -> CountedFloat:
        """Return `x / other`, counted as DIV.

        Some constant divisors make the division cheaper, or free; see `count_div_with_constant_divisor`.
        """
        result = float.__truediv__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is CountedFloat:
            try:
                _TLS.flop_counts.DIV += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().DIV += 1
        else:
            count_div_with_constant_divisor(other)
        return float.__new__(CountedFloat, result)

    def __rtruediv__(self, other: float) -> CountedFloat:
        """Return `other / x`, always counted as DIV, because the divisor x is not a constant."""
        result = float.__rtruediv__(self, other)
        if result is NotImplemented:
            return NotImplemented
        try:
            _TLS.flop_counts.DIV += 1
        except AttributeError:  # first counted op on this thread
            _create_thread_state().DIV += 1
        return float.__new__(CountedFloat, result)

    def __floordiv__(self, other: float) -> CountedFloat:
        """Return `x // other`, counted as DIV + RND.

        The compiled port divides, and then rounds the quotient down. The rounding counts RND, not F2I,
        because its result is a float. A constant divisor can make the division cheaper, or free, as in
        `__truediv__`.
        """
        result = float.__floordiv__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is CountedFloat:
            try:
                cnt: CountsTarget = _TLS.flop_counts
            except AttributeError:  # first counted op on this thread
                cnt: CountsTarget = _create_thread_state()
            cnt.DIV += 1
            cnt.RND += 1
        else:
            count_div_with_constant_divisor(other)
            try:
                _TLS.flop_counts.RND += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().RND += 1
        return float.__new__(CountedFloat, result)

    def __rfloordiv__(self, other: float) -> CountedFloat:
        """Return `other // x`, always counted as DIV + RND, because the divisor x is not a constant."""
        result = float.__rfloordiv__(self, other)
        if result is NotImplemented:
            return NotImplemented
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.DIV += 1
        cnt.RND += 1
        return float.__new__(CountedFloat, result)

    def __mod__(self, other: float) -> CountedFloat:
        """Return `x % other`, counted as DIV + RND + MUL + SUB.

        The compiled port computes `x - other * floor(x / other)`. This remainder differs from that of
        `math.fmod`, which rounds the quotient toward 0 and has a flop type of its own. A constant divisor can
        make the division and the multiplication cheaper, or free; see `count_mod_with_constant_divisor`.
        """
        result = float.__mod__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is CountedFloat:
            try:
                cnt: CountsTarget = _TLS.flop_counts
            except AttributeError:  # first counted op on this thread
                cnt: CountsTarget = _create_thread_state()
            cnt.DIV += 1
            cnt.MUL += 1
            cnt.RND += 1
            cnt.SUB += 1
        else:
            count_mod_with_constant_divisor(other)
        return float.__new__(CountedFloat, result)

    def __rmod__(self, other: float) -> CountedFloat:
        """Return `other % x`, always counted as DIV + RND + MUL + SUB, because the divisor x is not a constant."""
        result = float.__rmod__(self, other)
        if result is NotImplemented:
            return NotImplemented
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.DIV += 1
        cnt.RND += 1
        cnt.MUL += 1
        cnt.SUB += 1
        return float.__new__(CountedFloat, result)

    def __divmod__(self, other: float) -> tuple[CountedFloat, CountedFloat]:
        """Return `divmod(x, other)`, counted as the same flops as `x % other`.

        The quotient `x // other` adds no flops, because computing the remainder already computes it.
        """
        result = float.__divmod__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if type(other) is CountedFloat:
            try:
                cnt: CountsTarget = _TLS.flop_counts
            except AttributeError:  # first counted op on this thread
                cnt: CountsTarget = _create_thread_state()
            cnt.DIV += 1
            cnt.MUL += 1
            cnt.RND += 1
            cnt.SUB += 1
        else:
            count_mod_with_constant_divisor(other)
        quotient, remainder = result
        return float.__new__(CountedFloat, quotient), float.__new__(CountedFloat, remainder)

    def __rdivmod__(self, other: float) -> tuple[CountedFloat, CountedFloat]:
        """Return `divmod(other, x)`, counted as the same flops as `other % x`."""
        result = float.__rdivmod__(self, other)
        if result is NotImplemented:
            return NotImplemented
        try:
            cnt: CountsTarget = _TLS.flop_counts
        except AttributeError:  # first counted op on this thread
            cnt: CountsTarget = _create_thread_state()
        cnt.DIV += 1
        cnt.RND += 1
        cnt.MUL += 1
        cnt.SUB += 1
        quotient, remainder = result
        return float.__new__(CountedFloat, quotient), float.__new__(CountedFloat, remainder)

    def __pow__(self, other: float) -> CountedFloat:  # ty: ignore[incompatible-method-override] -- no `mod` param; float.__pow__'s mod is None-only and unused here
        """Return `x ** other`, counted as POW.

        - **Constant exponents:** many of them count cheaper flops; see `count_pow_with_constant_exponent`.
        - **A constant exponent of 0** counts nothing, and the result is a plain float. It is 1.0 for every x,
          NaN included, so it is a constant for the compiled port too.
        - **A negative finite x with a fractional exponent** gives a complex number. That is outside the cost
          model, so it counts nothing and is returned as it is.

        An exponent that is a `CountedFloat` counts POW, also when its value is 0.
        """
        result = float.__pow__(self, other)
        if result is NotImplemented:
            self._require_non_numpy_operand(other)
            return NotImplemented
        if not isinstance(result, float):
            return result  # the result is a complex number
        if type(other) is CountedFloat:
            try:
                _TLS.flop_counts.POW += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().POW += 1
        else:
            if float(other) == 0.0:
                return result  # the result is the constant 1.0
            count_pow_with_constant_exponent(other)
        return float.__new__(CountedFloat, result)

    def __rpow__(self, other: float) -> CountedFloat:  # ty: ignore[incompatible-method-override] -- no `mod` param; float.__rpow__'s mod is None-only and unused here
        """Return `other ** x`, counted as POW.

        - **Constant bases:** some of them count another flop type; see `count_pow_with_constant_base`.
        - **A constant base of 1** counts nothing, and the result is a plain float. It is 1.0 for every x, NaN
          included, so it is a constant for the compiled port too.
        - **A negative finite base with a fractional x** gives a complex number. That is outside the cost model,
          so it counts nothing and is returned as it is.
        """
        result = float.__rpow__(self, other)
        if result is NotImplemented:
            return NotImplemented
        if not isinstance(result, float):
            return result  # the result is a complex number
        if type(other) is CountedFloat:
            try:
                _TLS.flop_counts.POW += 1
            except AttributeError:  # first counted op on this thread
                _create_thread_state().POW += 1
        else:
            if float(other) == 1.0:
                return result  # the result is the constant 1.0
            count_pow_with_constant_base(other)
        return float.__new__(CountedFloat, result)

    # --------------------------------------------------------------------------
    #  Helpers
    # --------------------------------------------------------------------------
    @staticmethod
    def _require_non_numpy_operand(operand: object) -> None:
        """Raise a TypeError for a numpy operand.

        Without this error, the operator returns `NotImplemented`, and Python then calls the reflected operator
        of the numpy operand, which returns an uncounted result for some numpy types.

        Call this method only for an operand for which the float operation returned `NotImplemented`. It would
        also refuse an `np.float64`, which the operators support.
        """
        numpy = get_imported_numpy()
        # `isinstance` would also look at `operand.__class__`, which a class can fake
        if numpy is not None and issubclass(type(operand), (numpy.ndarray, numpy.generic)):
            raise TypeError(f"CountedFloat does not support an operand of the numpy type {type(operand).__name__}")

    # --------------------------------------------------------------------------
    #  Factory methods
    # --------------------------------------------------------------------------
    if hasattr(float, "from_number"):
        # `float.from_number` exists since Python 3.14. `CountedFloat` has it only where `float` has it, so
        # that a test can compare the 2 classes without a check of the Python version.
        @classmethod
        def from_number(cls, number: object) -> CountedFloat:
            """Create a `CountedFloat` from a number, counted as in the constructor.

            The inherited method would return a `CountedFloat` too, but it wouldn't count I2F for an int.
            Unlike the constructor, this method raises a TypeError for a string.
            """
            # The name is looked up at runtime, because the type stubs of older Python versions don't have it.
            float_from_number = getattr(float, "from_number")  # noqa: B009
            result = float_from_number(number)  # a string or a complex number raises an error
            if isinstance(number, int):
                try:
                    _TLS.flop_counts.I2F += 1
                except AttributeError:  # first counted op on this thread
                    _create_thread_state().I2F += 1
            return float.__new__(CountedFloat, result)
