import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.api import app

requires_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="no pandoc")


TOKEN = "d2m_" + "t" * 64  # token of the "test" client, added to the DB of every test


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """A fresh sqlite per test; the schema comes from the same migrations as in production."""
    from app import db

    monkeypatch.setattr("app.settings.DATABASE_URL", f"sqlite:///{tmp_path / 'test.sqlite'}")
    db.upgrade()
    from app.auth import token_hash
    from app.models import ApiToken

    with db.session() as s:
        s.add(ApiToken(name="test", token_hash=token_hash(TOKEN), prefix=TOKEN[:12]))
        s.commit()
    yield
    db.engine().dispose()


@pytest.fixture
def client():
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.fixture
def make_docx(tmp_path):
    """Builds a docx from markdown with the same pandoc."""

    def _make(md: str) -> bytes:
        out = tmp_path / "doc.docx"
        subprocess.run(["pandoc", "-f", "markdown", "-o", str(out)], input=md.encode(), check=True)
        return out.read_bytes()

    return _make


class FakeDescriber:
    """Instead of an LLM: description = first context line. No network, no keys."""

    provider = "fake"
    default_model = "fake-1"

    async def describe(self, image, media_type, prompt, context, model):
        from app.llm.base import Description

        return Description(
            f"**Type:** test\n\n**Summary:** {context.splitlines()[0]}", model, 10, 5
        )


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    monkeypatch.setattr("app.api.get_describer", lambda provider: FakeDescriber())
