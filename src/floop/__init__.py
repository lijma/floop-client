"""floop-client package metadata."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

try:
    __version__ = version("floop")
except PackageNotFoundError:  # pragma: no cover - source tree fallback depends on install mode.
    try:
        from setuptools_scm import get_version

        __version__ = get_version(root=Path(__file__).resolve().parents[2])
    except Exception:
        __version__ = "0+unknown"
