# Where a new test belongs

Take the first line of a table that fits. Extend an existing test, by a parameter or a corpus row, before you write a new one.

## Folders of `tests/`

| What the test checks | Folder |
|---|---|
| What counts, or what an operation on a `CountedFloat` returns | `counting/`, see below |
| Behavior that users rely on, compared with literal values: names, signatures, exit codes, stored data | `public_api/` |
| What an import loads or exports, and the version | `shared/` |
| That the generated parts of the documentation are up to date | `docs/` |
| The structure of the source, `pyproject.toml` and the scripts for development | `tooling/` |
| 1 module below `src/counted_float/_core/` | the folder with the name of its package, such as `weights/` |

## Folders of `tests/counting/`

| What the test checks | Where |
|---|---|
| The flops, result type or error of an operation for given operands | a row in `golden/corpus/` |
| A rule that holds for any operand, such as "the value is that of a plain float" | `properties/`, with hypothesis |
| That no member of `float` or `math` is forgotten, and how other number types, such as `Fraction` and numpy scalars, behave | `surfaces/` |
| The counting code that each operation repeats, and the original functions that the `math` replacements call | `hot_path/` |
| What a verbosity level prints or raises | `verbosity/` |
| Anything else about 1 module, or about contexts and threads | a file directly in `counting/` |

- **A corpus row is the default for a counting rule.** `test_golden_counting.py` runs each row 1, 2 and 5 times: while counting, while paused, and outside a context. It also runs the row with plain floats.
- **Rows are only added.** Change an existing row only when the counting rule itself changes.
- **Use a property** when the values matter more than the counts, because a row checks only 1 value. Add an `@example` for each value that must always run.

## Shared code

- **Fixtures** for all counting tests are in `counting/conftest.py`.
- **`counting/patched_math_names.py`** lists the `math` functions that a context replaces. Use it instead of a list of your own.
- **`needs` in `_capabilities.py`** skips a test when an optional extra is not installed.
- **Import** from another test folder by its full path, such as `from tests.counting.conftest import FakeCountedFloat`.

`make mutation` leaves some files and tests out by path. When you move or rename one of them, change its entry in `[tool.mutmut]` in `pyproject.toml` too.
