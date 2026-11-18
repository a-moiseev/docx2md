import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.api import app

requires_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="нет pandoc")


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_docx(tmp_path):
    """Собирает docx из markdown тем же pandoc."""

    def _make(md: str) -> bytes:
        out = tmp_path / "doc.docx"
        subprocess.run(["pandoc", "-f", "markdown", "-o", str(out)], input=md.encode(), check=True)
        return out.read_bytes()

    return _make
