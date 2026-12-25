"""These tests pin the commands, options, exit codes and output streams of the `counted_float` command.

The command runs in a subprocess, as a shell runs it. The commands that measure take minutes, so only
their help is requested. The texts of `click` itself are not pinned, because they differ between its versions.
"""

import os
import re
import subprocess
import sys

import pytest

pytest.importorskip("click", reason="the command line needs click")

# This code loads the installed entry point as the generated `counted_float` script does.
_ENTRY_POINT_RUNNER_CODE = """
from importlib.metadata import entry_points
(entry_point,) = entry_points(group="console_scripts", name="counted_float")
entry_point.load()()
"""


def _run_command(*arguments: str) -> subprocess.CompletedProcess[str]:
    """Run `counted_float` with these arguments and return its exit code and output."""
    return subprocess.run(  # noqa: S603 -- fixed args, no user input
        [sys.executable, "-c", _ENTRY_POINT_RUNNER_CODE, *arguments],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )


def test_the_help_lists_the_commands() -> None:
    # --- act --------------------------
    result = _run_command("--help")

    # --- assert -----------------------
    assert (result.returncode, result.stderr) == (0, "")
    listed_commands = re.findall(r"^  ([a-z-]+)  ", result.stdout.partition("Commands:")[2], flags=re.MULTILINE)
    assert listed_commands == ["benchmark", "evaluate-overhead", "show-data"]


@pytest.mark.parametrize(
    ("command", "options"),
    [
        ("benchmark", {"--output"}),
        ("evaluate-overhead", set()),
        ("show-data", {"--key-filter", "--key_filter"}),
        ("benchmark-counted-float", set()),  # this command is deprecated, and not listed in the help
    ],
)
def test_a_command_takes_exactly_these_options(command: str, options: set[str]) -> None:
    # --- act --------------------------
    result = _run_command(command, "--help")

    # --- assert -----------------------
    assert (result.returncode, result.stderr) == (0, "")
    listed_options = re.findall(r"--[a-z][a-z_-]*", result.stdout.partition("Options:")[2])
    assert set(listed_options) == options | {"--help"}


@pytest.mark.parametrize("arguments", [["no-such-command"], ["show-data", "--no-such-option"]])
def test_a_wrong_argument_exits_with_2_and_reports_on_stderr(arguments: list[str]) -> None:
    # --- act --------------------------
    result = _run_command(*arguments)

    # --- assert -----------------------
    assert (result.returncode, result.stdout) == (2, "")
    assert result.stderr != ""


@pytest.mark.parametrize("option", ["--key-filter", "--key_filter"])
def test_show_data_prints_the_selected_weights_on_stdout(option: str) -> None:
    # --- act --------------------------
    result = _run_command("show-data", option, "arm")

    # --- assert -----------------------
    assert (result.returncode, result.stderr) == (0, "")
    assert "arm" in result.stdout
    assert "x86" not in result.stdout


def test_show_data_reports_a_key_filter_without_matches_on_stderr() -> None:
    # --- act --------------------------
    result = _run_command("show-data", "--key-filter", "no-such-cpu")

    # --- assert -----------------------
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr == "Error: No built-in flop weights found for key_filter='no-such-cpu'\n"
