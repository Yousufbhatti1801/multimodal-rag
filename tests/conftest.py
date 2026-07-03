from __future__ import annotations

from pathlib import Path

import pytest

# The tiny hand-built dataset mirroring all three real on-disk layouts.
MINI_DATA = Path(__file__).parent / "fixtures" / "mini_data"

# The real dataset under the repo root (present in dev, absent in CI-without-data).
REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA = REPO_ROOT / "data"


@pytest.fixture
def mini_data() -> Path:
    return MINI_DATA
