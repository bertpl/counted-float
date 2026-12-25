# Where a new test belongs

In each table below, use the first line that describes what your test checks.

Before you write a new test, try to extend an existing one: add a parameter, or a row to the golden corpus, the table in `counting/golden/corpus/` that lists operations with their expected flop counts and result types.

## Folders of `tests/`

| What the test checks | Folder |
|---|---|
| Which flops an operation counts, what an operation on a `CountedFloat` returns, or how counting contexts, threads and verbosity levels work | `counting/`, see below |
| Other behavior that users rely on, compared with literal values: exported names, signatures, exit codes, stored data | `public_api/` |
| What an import loads, that each `__all__` is complete, and the version | `shared/` |
| That the generated parts of the documentation are up to date | `docs/` |
| The structure of the source, `pyproject.toml` and the scripts for development | `tooling/` |
| 1 module or package below `src/counted_float/_core/` | the folder with its name, such as `weights/` or `cli/` |

## Folders of `tests/counting/`

| What the test checks | Where |
|---|---|
| The flops, result type or error of an operation for given operands | a row in `golden/corpus/` |
| A rule that holds for any operand, such as "the value is that of a plain float" | `properties/`, written with the `hypothesis` library |
| That every member of `float` and `math` is either handled by the package or listed as deliberately left out | `surfaces/` |
| How a `CountedFloat` behaves with other number types, such as `Fraction` and numpy scalars | `surfaces/` |
| The `try`/`except` block that is written out in each counted operation and adds its flops to the counts of the current thread | `hot_path/` |
| The original functions that the `math` replacements call | `hot_path/` |
| What a verbosity level prints or raises | `verbosity/` |
| Anything else about 1 module, or about counting contexts and threads | a file directly in `counting/` |

- **A corpus row is the default for a counting rule.** `test_golden_counting.py` runs each row while counting, while paused and outside a counting context, and compares the results with those of plain floats. If they differ on purpose, set `plain_parity=False` in the row; if they differ only outside a counting context, set `unpatched_parity=False`.
- **Don't change an existing row,** unless the counting rule itself changes.
- **Write a property test** when the values matter more than the counts, because a row checks only 1 value. Add a `hypothesis` `@example` for each value that every run must test.

## Shared code

- **Fixtures** for all counting tests are in `counting/conftest.py`; those that read the printed messages are in `counting/verbosity/conftest.py`.
- **`counting/patched_math_names.py`** lists the `math` functions that a counting context replaces. Use it in every test over those functions, because a list of your own misses a function that is added later.
- **`needs` in `_capabilities.py`** skips a test when an optional extra is not installed.
- **Import** from another test folder by its full path, such as `from tests.counting.conftest import FakeCountedFloat`.

`make mutation` runs mutation testing, and skips the files and tests that its configuration lists by path. When you move or rename one of them, change its entry in `[tool.mutmut]` in `pyproject.toml` too.
