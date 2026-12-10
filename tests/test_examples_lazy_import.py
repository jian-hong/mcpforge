"""Lazy import and package export tests for example servers."""

from __future__ import annotations

import importlib

import pytest


def test_examples_lazy_getattr_exports() -> None:
    mod = importlib.import_module("mcpforge.examples")
    assert callable(mod.create_filesystem_server)
    assert callable(mod.create_http_fetch_server)
    assert callable(mod.create_sqlite_server)
    assert callable(mod.seed_toy_sqlite_db)


def test_examples_invalid_getattr_raises() -> None:
    mod = importlib.import_module("mcpforge.examples")
    with pytest.raises(AttributeError):
        _ = mod.not_a_real_export
