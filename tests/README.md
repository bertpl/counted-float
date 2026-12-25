# Where a new test belongs

In each table below, use the first line that describes what your test checks. Before you write a new test, try to extend an existing one: add a parameter, or a row to the golden corpus. The golden corpus, in `counting/golden/corpus/`, is a table of operations with their expected flop counts and result types.

## Folders of `tests/`

| What the test checks | Folder |
|---|---|
| Which flops an operation counts, or what an operation on a `CountedFloat` returns | `counting/`, see below |
| Behavior that users rely on, compared with literal values: names, signatures, exit codes, stored data | `public_api/` |
| What an import loads or exports, and the version | `shared/` |
| That the generated parts of the documentation are up to date | `docs/` |
| The structure of the source, `pyproject.toml` and the scripts for development | `tooling/` |
| 1 module below `src/counted_float/_core/` | the folder with the name of its package, such as `weights/` |

## Folders of `tests/counting/`

| What the test checks | Where |
|---|---|
| The flops, result type or error of an operation for given operands | a row in `golden/corpus/` |
| A rule that holds for any operand, such as "the value is that of a plain float" | `properties/`, written with the `hypothesis` library |
| That every member of `float` and `math` is either handled by the package or listed as deliberately left out, and how other number types, such as `Fraction` and numpy scalars, behave | `surfaces/` |
| The `try`/`except` code that each operation repeats to add to the counts of the current thread, and the original functions that the `math` replacements call | `hot_path/` |
| What a verbosity level prints or raises | `verbosity/` |
| Anything else about 1 module, or about contexts and threads | a file directly in `counting/` |

- **A corpus row is the default for a counting rule.** `test_golden_counting.py` runs each row once and repeatedly, in 3 states: while counting, while paused, and outside a context. It also runs the row with plain floats, and compares the results. For a few rows, the results differ on purpose, so the test leaves out the state outside a context, or also the comparison.
- **Don't change an existing row,** unless the counting rule itself changes.
- **Use a property** when the values matter more than the counts, because a row checks only 1 value. Add an `@example` for each value that must always run.

## Shared code

- **Fixtures** for all counting tests are in `counting/conftest.py`.
- **`counting/patched_math_names.py`** lists the `math` functions that a context replaces. Use it in every test over those functions, because a list of your own misses a function that is added later.
- **`needs` in `_capabilities.py`** skips a test when an optional extra is not installed.
- **Import** from another test folder by its full path, such as `from tests.counting.conftest import FakeCountedFloat`.

`make mutation` runs mutation testing, and skips the files and tests that its configuration lists by path. When you move or rename one of them, change its entry in `[tool.mutmut]` in `pyproject.toml` too.
