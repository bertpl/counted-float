"""This module defines what a benchmark result states about its settings and about the machine."""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version

from .base import JsonReprModel


# ==================================================================================================
#  Benchmark Settings
# ==================================================================================================
class BenchmarkSettings(JsonReprModel):
    """These are the settings of a run of the flops benchmark.

    Only `array_size` is required, and unknown keys are ignored. Files from older versions, which did not run
    the probes in turn, can therefore still be read: they lack some of these settings, and have others that
    this model doesn't define.
    """

    array_size: int
    t_slice_target_ms: float | None = None
    n_rounds_measure: int | None = None
    n_rounds_warmup: int | None = None
    input_pool_size: int | None = None
    order_shuffled: bool | None = None


# ==================================================================================================
#  System Info
# ==================================================================================================
class SystemInfo(JsonReprModel):
    """A `SystemInfo` describes the machine and the software on which a benchmark ran."""

    processor: ProcessorInfo
    os: OSInfo
    python: PythonInfo
    packages: PackagesInfo

    @classmethod
    def from_system(cls) -> SystemInfo:
        """Describe the machine and the software that run this code.

        Raises:
            MissingCapabilityError: If the `benchmarking` extra is not installed.
        """
        return SystemInfo(
            processor=ProcessorInfo.from_system(),
            os=OSInfo.from_system(),
            python=PythonInfo.from_system(),
            packages=PackagesInfo.from_system(),
        )


# ==================================================================================================
#  Parts of SystemInfo
# ==================================================================================================
class ProcessorInfo(JsonReprModel):
    """A `ProcessorInfo` describes the processor; a number that can't be determined is None."""

    description: str
    architecture: str
    n_logical_core_count: int | None
    n_physical_core_count: int | None
    min_freq_mhz: int | None
    max_freq_mhz: int | None

    @classmethod
    def from_system(cls) -> ProcessorInfo:
        """Describe the processor of this machine.

        Raises:
            MissingCapabilityError: If the `benchmarking` extra is not installed.
        """
        # These packages come with the `benchmarking` extra. They are imported here, because reading a stored
        # benchmark result also imports this module, and must work without the extra. If the extra is missing,
        # `required()` raises an error that says what to install.
        #
        # `benchmarking` imports `models`, so an import of `benchmarking` at module level would be circular.
        from counted_float._core.compatibility import Capability

        with Capability.FLOPS_BENCHMARKING.required():
            import cpuinfo
            import psutil

            from counted_float._core.benchmarking.flops.cpu_freq import (
                get_cpu_frequency_mhz_max,
                get_cpu_frequency_mhz_min,
            )

        cpu_info_dict = cpuinfo.get_cpu_info()
        return ProcessorInfo(
            description=cpu_info_dict.get("brand_raw", ""),
            architecture=" - ".join(
                [
                    s
                    for s in [
                        cpu_info_dict.get("arch_string_raw"),
                        cpu_info_dict.get("arch"),
                        f"{cpu_info_dict.get('bits')}-bits" if cpu_info_dict.get("bits") else None,
                    ]
                    if s
                ]
            ),
            n_logical_core_count=psutil.cpu_count(logical=True),
            n_physical_core_count=psutil.cpu_count(logical=False),
            min_freq_mhz=int(get_cpu_frequency_mhz_min() or 0.0) or None,
            max_freq_mhz=int(get_cpu_frequency_mhz_max() or 0.0) or None,
        )


class OSInfo(JsonReprModel):
    """An `OSInfo` describes the operating system."""

    platform: str
    system: str
    release: str
    version: str

    @classmethod
    def from_system(cls) -> OSInfo:
        """Describe the operating system of this machine."""
        return OSInfo(
            platform=platform.platform(),
            system=platform.system(),
            release=platform.release(),
            version=platform.version(),
        )


class PythonInfo(JsonReprModel):
    """A `PythonInfo` describes the Python interpreter."""

    version: str
    implementation: str
    compiler: str

    @classmethod
    def from_system(cls) -> PythonInfo:
        """Describe the interpreter that runs this code."""
        return PythonInfo(
            version=platform.python_version(),
            implementation=platform.python_implementation(),
            compiler=platform.python_compiler(),
        )


class PackagesInfo(JsonReprModel):
    """A `PackagesInfo` holds the versions of the packages that can affect a benchmark, or "<not_installed>"."""

    counted_float: str
    llvmlite: str
    numba: str
    numpy: str
    psutil: str
    py_cpuinfo: str

    @classmethod
    def from_system(cls) -> PackagesInfo:
        """Look up the versions of the installed packages."""

        def get_package_version(_package: str) -> str:
            """Return the version of a package, or a text that says that it is not installed."""
            try:
                return version(_package)
            except PackageNotFoundError:
                return "<not_installed>"

        return PackagesInfo(
            counted_float=get_package_version("counted-float"),
            llvmlite=get_package_version("llvmlite"),
            numba=get_package_version("numba"),
            numpy=get_package_version("numpy"),
            psutil=get_package_version("psutil"),
            py_cpuinfo=get_package_version("py-cpuinfo"),
        )
