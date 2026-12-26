from pathlib import Path
from unittest.mock import Mock

import click
import pytest
from click.testing import CliRunner

from counted_float import BuiltInData
from counted_float._core import cli
from counted_float._core.cli import benchmark, benchmark_counted_float, evaluate_overhead, show_data
from counted_float._core.models import FlopsBenchmarkResults


def test_show_data():
    runner = CliRunner()
    runner.invoke(show_data)


def test_show_data_prints_model_relative_footer():
    """`show-data` closes with a caveat naming the weights as model-relative and linking the docs."""
    result = CliRunner().invoke(show_data)
    assert result.exit_code == 0
    assert "model-relative" in result.output
    assert "counted-float.readthedocs.io/en/latest/cost_model_rules/" in result.output


@pytest.mark.parametrize("flag", ["--key-filter", "--key_filter"])
def test_show_data_key_filter_spellings(flag: str, monkeypatch) -> None:
    """Both the kebab-case flag and its underscore alias forward the same filter value."""

    # --- arrange ----------------------
    seen: list[str] = []
    monkeypatch.setattr(BuiltInData, "show", classmethod(lambda cls, key_filter="": seen.append(key_filter)))

    # --- act --------------------------
    result = CliRunner().invoke(show_data, [flag, "arm"])

    # --- assert -----------------------
    assert result.exit_code == 0
    assert seen == ["arm"]


def test_show_data_reports_a_key_filter_without_matches():
    """`show-data` ends with a 1-line error and exit code 1 when its key filter matches nothing."""
    # --- act --------------------------
    result = CliRunner().invoke(show_data, ["--key-filter", "no-such-cpu"])

    # --- assert -----------------------
    assert result.exit_code == 1
    assert result.output == "Error: No built-in flop weights found for key_filter='no-such-cpu'\n"


def test_evaluate_overhead_invokes_the_evaluation(monkeypatch):
    """`evaluate-overhead` runs the counting-overhead evaluation and shows its result."""

    # --- arrange ----------------------
    # replace the real (slow) evaluation with a fast fake, and prove the command actually calls it
    calls: list[bool] = []

    class _FakeResult:
        def show(self) -> None:
            click.echo("fake evaluation shown")

    def _fake_evaluation() -> _FakeResult:
        calls.append(True)
        return _FakeResult()

    monkeypatch.setattr(cli, "evaluate_counting_overhead", _fake_evaluation)

    # --- act --------------------------
    result = CliRunner().invoke(evaluate_overhead)

    # --- assert -----------------------
    assert result.exit_code == 0
    assert calls == [True]  # the command invoked the (patched) evaluation exactly once
    assert "fake evaluation shown" in result.output  # and rendered its result via .show()


def test_the_old_command_name_still_runs_and_warns(monkeypatch, capsys):
    """`benchmark-counted-float` still does the work, and says on stderr what to move to."""

    # --- arrange ----------------------
    class _FakeResult:
        def show(self) -> None:
            click.echo("fake evaluation shown")

    monkeypatch.setattr(cli, "evaluate_counting_overhead", _FakeResult)

    # --- act --------------------------
    # capsys keeps stdout and stderr apart, which CliRunner can't do on the oldest supported click version
    benchmark_counted_float.main([], standalone_mode=False)

    # --- assert -----------------------
    captured = capsys.readouterr()
    assert captured.out == "fake evaluation shown\n"  # the alias still does the work, without a notice in the report
    assert "deprecated" in captured.err
    assert "evaluate-overhead" in captured.err  # the notice names the replacement


def test_a_subcommand_dispatches_through_the_group():
    """Invoking via the group covers the dispatch path a real `counted_float <cmd>` call takes."""
    result = CliRunner().invoke(cli.cli, ["show-data"])
    assert result.exit_code == 0


@pytest.mark.parametrize("command", [cli.cli, *cli.cli.commands.values()], ids=lambda command: command.name)
def test_the_help_of_every_command_starts_with_a_description(command: click.Command):
    # --- act --------------------------
    result = CliRunner().invoke(command, ["--help"])

    # --- assert -----------------------
    first_paragraph_of_description = result.output.split("\n\n")[1]
    assert first_paragraph_of_description.split() == command.help.split("\n\n")[0].split()


def test_the_old_command_name_is_hidden_from_help():
    """The alias exists for install strings already in use, not for new readers to discover."""
    result = CliRunner().invoke(cli.cli, ["--help"])
    assert result.exit_code == 0
    assert "evaluate-overhead" in result.output
    assert "benchmark-counted-float" not in result.output


def test_benchmark_output_round_trip(tmp_path: Path, monkeypatch):
    """`benchmark --output` writes indented JSON that loads back through the built-in-data path unchanged."""

    # --- arrange ----------------------
    # patch out the actual benchmark run (slow) with a realistic built-in result
    results = list(BuiltInData.benchmarks().values()).pop()
    monkeypatch.setattr(cli, "run_flops_benchmark", lambda: results)
    output_path = tmp_path / "benchmark_results.json"

    # --- act --------------------------
    result = CliRunner().invoke(benchmark, ["--output", str(output_path)])

    # --- assert -----------------------
    assert result.exit_code == 0
    written = output_path.read_text(encoding="utf-8")
    assert written == results.model_dump_json(indent=4) + "\n"
    assert FlopsBenchmarkResults.model_validate_json(written) == results


def test_benchmark_echoes_the_output_path(tmp_path: Path, monkeypatch):
    """`benchmark --output` confirms the write with a 'Results written to' line naming the path."""

    # --- arrange ----------------------
    results = list(BuiltInData.benchmarks().values()).pop()
    monkeypatch.setattr(cli, "run_flops_benchmark", lambda: results)
    output_path = tmp_path / "benchmark_results.json"

    # --- act --------------------------
    result = CliRunner().invoke(benchmark, ["--output", str(output_path)])

    # --- assert -----------------------
    assert result.exit_code == 0
    assert f"Results written to '{output_path}'." in result.output


def test_benchmark_refuses_a_missing_output_folder_before_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`benchmark --output` with a folder that doesn't exist ends with a usage error, and measures nothing."""
    # --- arrange ----------------------
    fake_run_flops_benchmark = Mock()
    monkeypatch.setattr(cli, "run_flops_benchmark", fake_run_flops_benchmark)

    # --- act --------------------------
    result = CliRunner().invoke(benchmark, ["--output", str(tmp_path / "missing" / "results.json")])

    # --- assert -----------------------
    assert result.exit_code == 2
    assert "Invalid value for '--output'" in result.output
    assert "does not exist" in " ".join(result.output.split())
    fake_run_flops_benchmark.assert_not_called()


def test_benchmark_without_output_writes_nothing_and_stays_silent(monkeypatch):
    """With no --output the command shows results but skips the file write and its confirmation."""

    # --- arrange ----------------------
    results = list(BuiltInData.benchmarks().values()).pop()
    monkeypatch.setattr(cli, "run_flops_benchmark", lambda: results)

    # --- act --------------------------
    result = CliRunner().invoke(benchmark)

    # --- assert -----------------------
    assert result.exit_code == 0
    assert "Results written to" not in result.output  # no write happened, so no confirmation line
