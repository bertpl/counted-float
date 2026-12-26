import gc
import inspect
import math
import subprocess
import sys
import threading
import weakref
from collections.abc import Callable
from types import ModuleType, SimpleNamespace

import pytest

from counted_float import FlopCountingContext, Verbosity
from counted_float._core.counting import math_originals, math_patching
from counted_float._core.counting.counted_float import CountedFloat
from counted_float._core.counting.math_patching import COUNTING_PATCHES, MathPatchSet
from counted_float._core.counting.thread_counter import ThreadLocalFlopCounter

from .conftest import STDLIB_MATH_FUNCTIONS, FakeCountedFloat
from .patched_math_names import PATCHED_FUNCTION_NAMES


# ==================================================================================================
#  Patch lifecycle - math module untouched outside contexts, patched inside
# ==================================================================================================
def test_import_does_not_patch_math():
    # run in a fresh interpreter, so this test is independent of any context activity in this one
    code = (
        "import math; before = math.sqrt; import counted_float; "
        "assert math.sqrt is before, 'math.sqrt was patched at import time'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)  # noqa: S603 -- fixed interpreter, literal code


@pytest.mark.parametrize("fname", PATCHED_FUNCTION_NAMES)
def test_math_module_patched_inside_context_only(fname):
    original = STDLIB_MATH_FUNCTIONS[fname]
    replacement = COUNTING_PATCHES.replacements[fname]

    # --- before any context ---------------------
    assert getattr(math, fname) is original

    # --- inside (nested) contexts ---------------
    with FlopCountingContext():
        assert getattr(math, fname) is replacement
        with FlopCountingContext():
            assert getattr(math, fname) is replacement
        # still patched after the inner context exits
        assert getattr(math, fname) is replacement

    # --- after all contexts have exited ---------
    assert getattr(math, fname) is original


# ==================================================================================================
#  Playing nice with third-party math patches
# ==================================================================================================
def test_third_party_math_patches_are_delegated_through_and_restored():
    # a third party patches math.sqrt AFTER counted_float was imported; our patching must
    # delegate through that patch while active and restore it (not the stdlib) afterwards
    # --- arrange ----------------------
    stdlib_sqrt = STDLIB_MATH_FUNCTIONS["sqrt"]
    third_party_calls = []

    def third_party_sqrt(x):
        third_party_calls.append(float(x))
        return stdlib_sqrt(x)

    math.sqrt = third_party_sqrt
    try:
        # --- act / assert -------------
        with FlopCountingContext() as ctx:
            result = math.sqrt(CountedFloat(4.0))

        assert isinstance(result, CountedFloat)
        assert result == 2.0
        assert ctx.flop_counts().SQRT == 1
        assert third_party_calls == [4.0]  # our replacement delegated through the 3rd-party patch
        assert math.sqrt is third_party_sqrt  # ...and restored it, not the stdlib function
    finally:
        math.sqrt = stdlib_sqrt


@pytest.mark.parametrize("fname", ["sqrt", "ulp"])
def test_third_party_math_patch_applied_between_two_contexts(monkeypatch: pytest.MonkeyPatch, fname: str) -> None:
    """The second context calls a patch that was applied after the first one, and restores that patch."""
    # --- arrange ----------------------
    stdlib_function = getattr(math, fname)
    third_party_calls = []

    def third_party_function(x: float) -> float:
        third_party_calls.append(float(x))
        return stdlib_function(x)

    # --- act --------------------------
    # at this verbosity, a context replaces both the counted and the uncounted functions
    with FlopCountingContext(Verbosity.WARNING):
        getattr(math, fname)(4.0)
    monkeypatch.setattr(math, fname, third_party_function)
    with FlopCountingContext(Verbosity.WARNING):
        result = getattr(math, fname)(9.0)

    # --- assert -----------------------
    assert result == stdlib_function(9.0)
    assert third_party_calls == [9.0]
    assert getattr(math, fname) is third_party_function


# ==================================================================================================
#  Behavior outside a counting context
# ==================================================================================================
def test_math_functions_do_not_count_outside_context():
    # no context active here: math.* functions are the stdlib originals, so a CountedFloat input
    # produces a plain float and no counts (operator-based contagion is unaffected by this)
    # --- arrange ----------------------
    cf = CountedFloat(4.0)

    # --- act --------------------------
    result = math.sqrt(cf)

    # --- assert -----------------------
    assert result == 2.0
    assert not isinstance(result, CountedFloat)


# ==================================================================================================
#  MathPatchSet
# ==================================================================================================
# These tests build a MathPatchSet of their own, so that mutation testing links its constructor to them.
# Mutation testing links code only to the tests that run it, and COUNTING_PATCHES and REPORTING_PATCHES are
# built before any test starts, when the package is imported.
REPLACED_NAMES = ["sqrt", "erf", "exp"]


class FakeMath(SimpleNamespace):
    """This stand-in for `math` can receive a signal when one of its functions is about to be replaced.

    The signal calls `signal_handler`, or raises a KeyboardInterrupt if there is none.
    """

    n_functions_until_signal: int | None = None
    signal_handler: Callable[[], None] | None = None

    def __setattr__(self, name: str, value: object) -> None:
        """Set an attribute; if it replaces a function and `n_functions_until_signal` is 0, handle the signal first."""
        if name in REPLACED_NAMES and self.n_functions_until_signal is not None:
            if self.n_functions_until_signal > 0:
                self.n_functions_until_signal -= 1
            else:
                self.n_functions_until_signal = None
                if self.signal_handler is None:
                    raise KeyboardInterrupt
                self.signal_handler()
        super().__setattr__(name, value)


def _original_function(x: float) -> float:
    """Stand in for each original `math` function."""
    return x


def _replacement(x: float) -> float:
    """Stand in for each replacement, with another result than the original."""
    return -x


@pytest.fixture
def fake_math(monkeypatch: pytest.MonkeyPatch) -> FakeMath:
    """Replace `math` with a stand-in inside `math_patching`, and restore `math_originals` afterward."""
    fake_math = FakeMath(**dict.fromkeys(REPLACED_NAMES, _original_function))
    monkeypatch.setattr(math_patching, "math", fake_math)
    for name in REPLACED_NAMES:
        monkeypatch.setattr(math_originals, name, getattr(math_originals, name))
    return fake_math


@pytest.fixture
def patch_set(fake_math: FakeMath) -> MathPatchSet:
    """Build a patch set that replaces the functions of the stand-in for `math`."""
    return MathPatchSet(dict.fromkeys(REPLACED_NAMES, _replacement))


def _functions_in(namespace: object) -> list[Callable]:
    """Return what `math`, `math_originals` or the stand-in holds for the replaced names."""
    return [getattr(namespace, name) for name in REPLACED_NAMES]


ORIGINALS = [_original_function] * len(REPLACED_NAMES)
REPLACEMENTS = [_replacement] * len(REPLACED_NAMES)


def test_patch_set_installs_for_the_first_context_and_restores_after_the_last(
    fake_math: FakeMath, patch_set: MathPatchSet
) -> None:
    """The replacements stay installed from the first added context until the last one is removed."""
    # --- arrange ----------------------
    first, second = object(), object()
    functions_over_time = [_functions_in(fake_math)]

    # --- act --------------------------
    for action, context in [
        (patch_set.add_context, first),
        (patch_set.add_context, second),
        (patch_set.remove_context, first),
        (patch_set.remove_context, second),
    ]:
        action(context)
        functions_over_time.append(_functions_in(fake_math))

    # --- assert -----------------------
    assert functions_over_time == [ORIGINALS, REPLACEMENTS, REPLACEMENTS, REPLACEMENTS, ORIGINALS]
    assert _functions_in(math_originals) == ORIGINALS


def test_patch_set_remembers_contexts_by_identity(fake_math: FakeMath, patch_set: MathPatchSet) -> None:
    """Adding or removing a context twice, or removing an unknown one, has no effect on the other contexts."""
    # --- arrange ----------------------
    first, second = [], []  # these are equal and unhashable, but not the same object
    patch_set.add_context(first)
    patch_set.add_context(first)
    patch_set.add_context(second)

    # --- act / assert -----------------
    patch_set.remove_context([])
    patch_set.remove_context(first)
    patch_set.remove_context(first)
    assert _functions_in(fake_math) == REPLACEMENTS
    patch_set.remove_context(second)
    assert _functions_in(fake_math) == ORIGINALS


def test_patch_set_keeps_its_contexts_alive(patch_set: MathPatchSet) -> None:
    """The set keeps each context alive, because Python could give the id of a deleted context to a new one."""

    # --- arrange ----------------------
    class Context:
        """This stand-in for a context supports weak references, which a plain `object()` doesn't."""

    context = Context()
    context_ref = weakref.ref(context)

    # --- act --------------------------
    patch_set.add_context(context)
    del context
    gc.collect()

    # --- assert -----------------------
    assert context_ref() is not None


@pytest.mark.parametrize("was_installed_before", [False, True])
def test_patch_set_changes_nothing_when_a_context_is_removed_while_not_installed(
    fake_math: FakeMath, patch_set: MathPatchSet, was_installed_before: bool
) -> None:
    """An unmatched removal must not undo a patch that another package applied in the meantime."""
    # --- arrange ----------------------
    context = object()
    if was_installed_before:
        patch_set.add_context(context)
        patch_set.remove_context(context)
    fake_math.sqrt = third_party_function = lambda x: x

    # --- act --------------------------
    patch_set.remove_context(context)

    # --- assert -----------------------
    assert fake_math.sqrt is third_party_function


def test_patch_set_never_saves_its_own_replacement_as_an_original(fake_math: FakeMath, patch_set: MathPatchSet) -> None:
    """A replacement that is put back into `math` is not saved as its own original, because it would call itself."""
    # --- arrange ----------------------
    context = object()
    patch_set.add_context(context)
    patch_set.remove_context(context)
    fake_math.sqrt = _replacement

    # --- act --------------------------
    patch_set.add_context(context)
    originals_while_installed = _functions_in(math_originals)
    patch_set.remove_context(context)

    # --- assert -----------------------
    assert originals_while_installed == ORIGINALS
    assert _functions_in(fake_math) == ORIGINALS


def test_patch_set_saves_all_originals_before_it_installs_a_replacement(
    fake_math: FakeMath, patch_set: MathPatchSet
) -> None:
    """An interrupt at the first replacement leaves `math` unchanged and all originals saved."""
    # --- act --------------------------
    fake_math.n_functions_until_signal = 0
    with pytest.raises(KeyboardInterrupt):
        patch_set.add_context(object())

    # --- assert -----------------------
    assert _functions_in(fake_math) == ORIGINALS
    assert _functions_in(math_originals) == ORIGINALS


@pytest.mark.parametrize("n_functions_before_interrupt", range(len(REPLACED_NAMES)))
@pytest.mark.parametrize("interrupted_method", ["add_context", "remove_context"])
def test_patch_set_recovers_from_an_interrupt(
    fake_math: FakeMath, patch_set: MathPatchSet, interrupted_method: str, n_functions_before_interrupt: int
) -> None:
    """After an interrupt, `remove_context` restores all originals, and another context can still install."""
    # --- arrange ----------------------
    context, other_context = object(), object()
    if interrupted_method == "remove_context":
        patch_set.add_context(context)

    # --- act --------------------------
    fake_math.n_functions_until_signal = n_functions_before_interrupt
    with pytest.raises(KeyboardInterrupt):
        getattr(patch_set, interrupted_method)(context)

    # another thread gets the lock now, and opens a context before the interrupted one is removed
    thread = threading.Thread(target=patch_set.add_context, args=(other_context,), daemon=True)
    thread.start()
    thread.join(timeout=10)
    has_lock_been_released = not thread.is_alive()
    functions_with_other_context = _functions_in(fake_math)
    patch_set.remove_context(context)
    functions_after_removing_context = _functions_in(fake_math)
    patch_set.remove_context(other_context)

    # --- assert -----------------------
    assert has_lock_been_released
    assert functions_with_other_context == REPLACEMENTS
    assert functions_after_removing_context == REPLACEMENTS
    assert _functions_in(fake_math) == ORIGINALS
    assert _functions_in(math_originals) == ORIGINALS


@pytest.mark.parametrize("interrupted_method", ["add_context", "remove_context"])
@pytest.mark.parametrize("n_functions_before_interrupt", range(len(REPLACED_NAMES)))
def test_patch_set_completes_the_restore_after_an_interrupt(
    fake_math: FakeMath, patch_set: MathPatchSet, interrupted_method: str, n_functions_before_interrupt: int
) -> None:
    """After an interrupt, `remove_context` restores all originals when no other context is open."""
    # --- arrange ----------------------
    context = object()
    if interrupted_method == "remove_context":
        patch_set.add_context(context)
    fake_math.n_functions_until_signal = n_functions_before_interrupt
    with pytest.raises(KeyboardInterrupt):
        getattr(patch_set, interrupted_method)(context)

    # --- act --------------------------
    patch_set.remove_context(context)

    # --- assert -----------------------
    assert _functions_in(fake_math) == ORIGINALS


@pytest.mark.parametrize("n_functions_before_signal", range(len(REPLACED_NAMES)))
def test_patch_set_installs_everything_when_a_signal_handler_opens_and_closes_a_context(
    fake_math: FakeMath, patch_set: MathPatchSet, n_functions_before_signal: int
) -> None:
    """A context that opens and closes during the installation doesn't leave the originals in `math`."""
    # --- arrange ----------------------
    context, context_of_handler = object(), object()

    def open_and_close_a_context() -> None:
        """Add and remove a context of the signal handler."""
        patch_set.add_context(context_of_handler)
        patch_set.remove_context(context_of_handler)

    fake_math.signal_handler = open_and_close_a_context
    fake_math.n_functions_until_signal = n_functions_before_signal

    # --- act --------------------------
    patch_set.add_context(context)
    functions_while_open = _functions_in(fake_math)
    patch_set.remove_context(context)

    # --- assert -----------------------
    assert functions_while_open == REPLACEMENTS
    assert _functions_in(fake_math) == ORIGINALS
    assert _functions_in(math_originals) == ORIGINALS


def test_patch_set_passes_on_an_interrupt_that_arrives_before_it_has_the_lock(
    monkeypatch: pytest.MonkeyPatch, patch_set: MathPatchSet
) -> None:
    """The caller must get the interrupt itself, not the error about releasing a lock that is not held."""

    # --- arrange ----------------------
    class InterruptedLock:
        """This stand-in for the lock is interrupted before the thread acquires it."""

        def acquire(self) -> None:
            raise KeyboardInterrupt

        def release(self) -> None:
            threading.RLock().release()  # this raises the RuntimeError of a lock that is not held

    monkeypatch.setattr(patch_set, "_lock", InterruptedLock())

    # --- act / assert -----------------
    with pytest.raises(KeyboardInterrupt):
        patch_set.add_context(object())


def test_patch_set_passes_on_a_runtime_error_that_a_signal_handler_raises_at_the_release(
    monkeypatch: pytest.MonkeyPatch, patch_set: MathPatchSet
) -> None:
    """Only the error about releasing a lock that is not held is ignored."""

    # --- arrange ----------------------
    class LockWithSignal:
        """This stand-in for the lock runs a signal handler that raises an error, right after the release."""

        def acquire(self) -> None:
            pass

        def release(self) -> None:
            raise RuntimeError("time limit reached")

    monkeypatch.setattr(patch_set, "_lock", LockWithSignal())

    # --- act / assert -----------------
    with pytest.raises(RuntimeError, match="time limit reached"):
        patch_set.add_context(object())


# ==================================================================================================
#  Patched math functions - stdlib contract for plain floats
# ==================================================================================================
@pytest.mark.parametrize(
    ("fname", "args"),
    [
        ("sqrt", (2.0,)),
        ("cbrt", (2.0,)),
        ("log", (2.0,)),
        ("log", (8.0, 2.0)),
        ("log2", (2.0,)),
        ("log10", (2.0,)),
        ("exp", (2.0,)),
        ("exp2", (2.0,)),
        ("pow", (2.0, 3.0)),
        ("pow", (2, 3)),
        ("sin", (2.0,)),
        ("cos", (2.0,)),
        ("tan", (2.0,)),
        ("asin", (0.5,)),
        ("acos", (0.5,)),
        ("atan", (0.5,)),
        ("atan2", (1.0, 2.0)),
        ("hypot", (3.0, 4.0)),
        ("expm1", (0.5,)),
        ("log1p", (0.5,)),
        ("fmod", (5.0, 3.0)),
        ("fabs", (-2.0,)),
        ("sinh", (0.5,)),
        ("cosh", (0.5,)),
        ("tanh", (0.5,)),
        ("asinh", (0.5,)),
        ("acosh", (2.0,)),
        ("atanh", (0.5,)),
        ("degrees", (2.0,)),
        ("radians", (90.0,)),
        ("dist", ((1.0, 2.0), (4.0, 6.0))),
        ("prod", ([2.0, 3.0, 4.0],)),
        ("prod", ([2, 3, 4],)),  # the original returns an int for ints, so the patched function must too
        ("fsum", ([0.1] * 10,)),
        ("copysign", (3.0, -2.0)),
        ("hypot", (1.0, 2.0, 2.0)),
        ("hypot", (-3.0,)),
        ("gamma", (2.0,)),
        ("lgamma", (2.0,)),
        ("erf", (0.5,)),
        ("erfc", (0.5,)),
        ("remainder", (5.0, 3.0)),
    ],
)
def test_patched_math_functions_match_stdlib_for_plain_floats(thread_counter, fname, args):
    """A patched function returns the same value and type as the original for plain arguments, not a `CountedFloat`."""
    # --- arrange ----------------------
    patched = getattr(math, fname)  # fixture keeps a context active, so this is the replacement
    original = STDLIB_MATH_FUNCTIONS[fname]
    assert patched is not original

    # --- act --------------------------
    result = patched(*args)
    expected = original(*args)

    # --- assert -----------------------
    assert result == expected
    assert type(result) is type(expected)
    assert not isinstance(result, CountedFloat)


# ==================================================================================================
#  Patched math functions - delegation that the corpus cannot observe
# ==================================================================================================
def test_prod_without_counted_values_forwards_a_non_default_start(thread_counter):
    """`math.prod` without counted values passes `start` on to the original function, and counts nothing."""
    # --- act / assert -----------------
    result = math.prod([2, 3, 4], start=10)
    assert result == 240  # 10 * 2 * 3 * 4; without `start`, the result is 24
    assert thread_counter.total_count() == 0


def test_math_isclose_negative_tolerance_counts_nothing(thread_counter):
    """`math.isclose` with a negative tolerance raises the error of the original function, and counts nothing."""
    # --- act / assert -----------------
    with pytest.raises(ValueError, match="tolerances must be non-negative"):
        math.isclose(CountedFloat(2.0), 2.5, rel_tol=-1.0)
    assert thread_counter.total_count() == 0


_FAKE_COUNTED_FLOAT = FakeCountedFloat(0.5)
_FAKE_COUNTED_FLOAT_PAIR = [_FAKE_COUNTED_FLOAT, _FAKE_COUNTED_FLOAT]
# `test_math_function_does_not_count_an_object_that_fakes_its_class` calls a function with 1 argument,
# _FAKE_COUNTED_FLOAT, unless this dict gives other arguments.
_FAKE_COUNTED_FLOAT_ARGS = {
    "acosh": (FakeCountedFloat(2.0),),
    "fma": (_FAKE_COUNTED_FLOAT, _FAKE_COUNTED_FLOAT, _FAKE_COUNTED_FLOAT),
    **dict.fromkeys(["fsum", "prod"], (_FAKE_COUNTED_FLOAT_PAIR,)),
    **dict.fromkeys(["dist", "sumprod"], (_FAKE_COUNTED_FLOAT_PAIR, _FAKE_COUNTED_FLOAT_PAIR)),
    **dict.fromkeys(
        ["atan2", "copysign", "fmax", "fmin", "fmod", "hypot", "isclose", "pow", "remainder"],
        (_FAKE_COUNTED_FLOAT, _FAKE_COUNTED_FLOAT),
    ),
}


@pytest.mark.parametrize(
    ("fname", "args", "kwargs"),
    [
        *[(fname, _FAKE_COUNTED_FLOAT_ARGS.get(fname, (_FAKE_COUNTED_FLOAT,)), {}) for fname in PATCHED_FUNCTION_NAMES],
        # these cases pass an optional argument
        ("isclose", (0.5, 0.75), {"rel_tol": _FAKE_COUNTED_FLOAT}),
        ("log", (_FAKE_COUNTED_FLOAT, _FAKE_COUNTED_FLOAT), {}),
        ("prod", ([0.5, 0.5],), {"start": _FAKE_COUNTED_FLOAT}),
    ],
)
def test_math_function_does_not_count_an_object_that_fakes_its_class(thread_counter, fname, args, kwargs):
    """Like the operators, a patched function counts only a real `CountedFloat`, not an object that fakes its class."""
    # --- arrange ----------------------
    expected = STDLIB_MATH_FUNCTIONS[fname](*args, **kwargs)

    # --- act --------------------------
    result = getattr(math, fname)(*args, **kwargs)

    # --- assert -----------------------
    assert result == expected
    assert type(result) is type(expected)
    assert thread_counter.total_count() == 0


@pytest.mark.parametrize("fname", PATCHED_FUNCTION_NAMES)
def test_replacement_accepts_the_same_keywords_as_the_original(fname: str) -> None:
    """A replacement rejects a call with keywords exactly when the original function rejects it."""
    # --- arrange ----------------------
    signature = inspect.signature(COUNTING_PATCHES.replacements[fname])
    parameter_names = [
        name for name, parameter in signature.parameters.items() if parameter.kind is not parameter.VAR_KEYWORD
    ]
    kwargs = dict.fromkeys(parameter_names, 0.5)

    def raises_type_error(call: Callable[..., object]) -> bool:
        """Return whether `call` raises a TypeError for these keyword arguments."""
        try:
            call(**kwargs)
        except TypeError:
            return True
        else:
            return False

    # --- act / assert -----------------
    # The original is called, because some functions of `math`, such as `math.log`, have no signature to inspect.
    # The replacement's signature is checked without calling the replacement, because a call could also raise a
    # TypeError for the values of the arguments.
    assert raises_type_error(signature.bind) == raises_type_error(STDLIB_MATH_FUNCTIONS[fname])


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda constant_type: math.log(CountedFloat(8.0), constant_type(2.0)), id="log base"),
        pytest.param(lambda constant_type: math.log(constant_type(8.0), CountedFloat(2.0)), id="log operand"),
        pytest.param(lambda constant_type: math.pow(CountedFloat(3.0), constant_type(2.0)), id="pow exponent"),
        pytest.param(lambda constant_type: math.pow(constant_type(2.0), CountedFloat(3.0)), id="pow base"),
        pytest.param(
            lambda constant_type: math.prod([CountedFloat(3.0)] * 2, start=constant_type(1.0)), id="prod start"
        ),
        pytest.param(
            lambda constant_type: math.fma(constant_type(2.0), constant_type(3.0), CountedFloat(4.0)),
            id="fma factors",
            marks=pytest.mark.skipif(not hasattr(math, "fma"), reason="math.fma exists from Python 3.13"),
        ),
    ],
)
def test_an_object_that_fakes_its_class_is_a_constant_beside_a_counted_float(thread_counter, call):
    """In a call that also takes a `CountedFloat`, an object that fakes its class is counted as a plain float."""
    # --- arrange ----------------------
    call(float)
    expected = thread_counter.flop_counts()
    thread_counter.reset()

    # --- act --------------------------
    call(FakeCountedFloat)

    # --- assert -----------------------
    assert expected.total_count() > 0
    assert thread_counter.flop_counts() == expected


class NumberWithoutEquality:
    """An instance converts to a float, but raises an error when it is compared with `==`."""

    __hash__ = None

    def __init__(self, value: float) -> None:
        """Store the float that the instance converts to."""
        self._value = value

    def __float__(self) -> float:
        """Return the stored float."""
        return self._value

    def __eq__(self, other: object) -> bool:
        """Raise a TypeError."""
        raise TypeError("this number does not support ==")


@pytest.mark.parametrize("base", [2.0, 10.0, math.e, 3.0])
def test_math_log_does_not_use_the_equality_operator_of_its_base(
    thread_counter: ThreadLocalFlopCounter, base: float
) -> None:
    """A base with a `==` that raises gives the result and the counts of the float that it converts to."""
    # --- arrange ----------------------
    expected_result = math.log(CountedFloat(8.0), base)
    expected_counts = thread_counter.flop_counts()
    thread_counter.reset()

    # --- act --------------------------
    result = math.log(CountedFloat(8.0), NumberWithoutEquality(base))

    # --- assert -----------------------
    # The counts are checked first, because comparing the results counts a COMP.
    assert thread_counter.flop_counts() == expected_counts
    assert result == expected_result


class NumberWithFixedProduct:
    """An instance returns the same object for each multiplication."""

    # numpy arrays have this attribute too. It is set here to test that an object with this attribute is not
    # mistaken for a numpy array.
    __array_ufunc__ = None

    def __init__(self, product: object) -> None:
        """Store the fixed product of every multiplication."""
        self._product = product

    def __rmul__(self, other: object) -> object:
        """Return the stored object."""
        return self._product


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda x, y: math.prod([x, y]), id="prod"),
        pytest.param(lambda x, y: math.sumprod([x], [y]), id="sumprod"),
    ],
)
def test_product_functions_count_nothing_when_the_result_does_not_fit_in_a_float(
    thread_counter: ThreadLocalFlopCounter, call: Callable[[float, object], object]
) -> None:
    """`math.prod` and `math.sumprod` count nothing when the conversion of their result raises an error."""
    # --- act / assert -----------------
    with pytest.raises(OverflowError):
        call(CountedFloat(3.0), NumberWithFixedProduct(10**400))
    assert thread_counter.total_count() == 0


@pytest.mark.parametrize(
    "numpy_module",
    [
        pytest.param(None, id="not imported"),
        # while a thread imports a package, the other threads see a module without its attributes
        pytest.param(ModuleType("numpy"), id="partially imported"),
    ],
)
def test_math_prod_returns_a_complex_result_without_a_complete_numpy(
    thread_counter: ThreadLocalFlopCounter, monkeypatch: pytest.MonkeyPatch, numpy_module: ModuleType | None
) -> None:
    """`math.prod` returns a complex result uncounted when numpy is not imported, or only partially."""
    # --- arrange ----------------------
    if numpy_module is None:
        monkeypatch.delitem(sys.modules, "numpy", raising=False)
    else:
        monkeypatch.setitem(sys.modules, "numpy", numpy_module)

    # --- act --------------------------
    result = math.prod([CountedFloat(3.0), 1j])

    # --- assert -----------------------
    assert result == 3j
    assert thread_counter.total_count() == 0


def test_math_prod_does_not_mistake_an_object_with_array_ufunc_for_an_array(
    thread_counter: ThreadLocalFlopCounter,
) -> None:
    """`math.prod` returns a result that has `__array_ufunc__` but is not a numpy array, and counts nothing."""
    # --- arrange ----------------------
    product = NumberWithFixedProduct(None)

    # --- act --------------------------
    result = math.prod([CountedFloat(3.0), NumberWithFixedProduct(product)])

    # --- assert -----------------------
    assert result is product
    assert thread_counter.total_count() == 0


# ==================================================================================================
#  Version-gated stand-ins
# ==================================================================================================
@pytest.mark.parametrize("fname", ["fma", "fmax", "fmin", "isnormal", "issubnormal", "signbit"])
def test_version_gated_stand_in_raises(fname: str) -> None:
    # the stand-ins exist so that every name in math_originals is callable on a Python version whose `math`
    # lacks the function; calling one must raise NotImplementedError, because a silently returned value would
    # be wrong
    # --- arrange ----------------------
    stand_in = getattr(math_originals, f"_math_{fname}_unavailable")

    # --- act / assert -----------------
    with pytest.raises(NotImplementedError, match=rf"math\.{fname}"):
        stand_in(1.0, 2.0, 3.0)


# ==================================================================================================
#  Patched math functions - functions that only some Python versions have
# ==================================================================================================
def test_math_fma_registered_only_where_available():
    """`math.fma` is patched if and only if the running Python version has it."""
    # --- act / assert -----------------
    assert ("fma" in COUNTING_PATCHES.replacements) == hasattr(math, "fma")


_PY315_NAMES = ["fmax", "fmin", "isnormal", "issubnormal", "signbit"]


@pytest.mark.parametrize("fname", _PY315_NAMES)
def test_py315_math_functions_registered_only_where_available(fname):
    """Each `math` function added in Python 3.15 is patched if and only if the running Python version has it."""
    # --- act / assert -----------------
    assert (fname in COUNTING_PATCHES.replacements) == hasattr(math, fname)
