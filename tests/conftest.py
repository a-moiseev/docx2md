import json
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.api import app

requires_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="нет pandoc")


TOKEN = "t" * 40


@pytest.fixture(autouse=True)
def tokens_file(tmp_path, monkeypatch):
    """Файл токенов как из Secret; все тесты по умолчанию с токеном клиента «test»."""
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"test": TOKEN}))
    monkeypatch.setattr("app.settings.API_TOKENS_FILE", str(path))
    return path


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Своя sqlite на каждый тест, схема — теми же миграциями, что в проде."""
    from app import db

    monkeypatch.setattr("app.settings.DATABASE_URL", f"sqlite:///{tmp_path / 'test.sqlite'}")
    db.upgrade()
    yield
    db.engine().dispose()


@pytest.fixture
def client():
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.fixture
def make_docx(tmp_path):
    """Собирает docx из markdown тем же pandoc."""

    def _make(md: str) -> bytes:
        out = tmp_path / "doc.docx"
        subprocess.run(["pandoc", "-f", "markdown", "-o", str(out)], input=md.encode(), check=True)
        return out.read_bytes()

    return _make


class FakeDescriber:
    """Вместо LLM: описание = первая строка контекста. Без сети и ключей."""

    provider = "fake"
    default_model = "fake-1"

    async def describe(self, image, media_type, prompt, context, model):
        from app.llm.base import Description

        return Description(f"**Тип:** тест\n\n**Суть:** {context.splitlines()[0]}", model, 10, 5)


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    monkeypatch.setattr("app.api.get_describer", lambda provider: FakeDescriber())
