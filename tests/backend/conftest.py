"""Рабочая папка теста в проекте, без обращения к общей папке pytest в Windows."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def workdir():
    root = Path(".runtime/tests")
    root.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=root) as folder:
        yield Path(folder)
