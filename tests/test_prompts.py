import pytest

from app.prompts import DESCRIBE_IMAGE_VERSION, load_prompt


def test_default_prompt():
    p = load_prompt()
    assert DESCRIBE_IMAGE_VERSION == "v1"
    for section in ("**Тип:**", "**Текст:**", "**Пометки:**", "**Суть:**"):
        assert section in p
    assert "ЦЕЛИКОМ" in p


def test_unknown_version():
    with pytest.raises(FileNotFoundError):
        load_prompt(version="v999")
