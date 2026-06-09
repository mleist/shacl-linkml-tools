"""Shared pytest fixtures for the test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def simple_shacl_path() -> Path:
    """Path to the simplified SHACL fixture."""
    return FIXTURES / "equipment_simple.ttl"


@pytest.fixture
def simple_shacl_text(simple_shacl_path: Path) -> str:
    """Contents of the simplified SHACL fixture."""
    return simple_shacl_path.read_text(encoding="utf-8")
