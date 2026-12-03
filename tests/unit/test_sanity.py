"""Sanity checks that the package is installed and importable."""

import importlib
import pkgutil

import reelvault


def test_package_exposes_version() -> None:
    assert isinstance(reelvault.__version__, str)
    assert reelvault.__version__


def test_all_subpackages_import() -> None:
    names = [m.name for m in pkgutil.walk_packages(reelvault.__path__, prefix="reelvault.")]
    assert "reelvault.domain" in names
    for name in names:
        importlib.import_module(name)
