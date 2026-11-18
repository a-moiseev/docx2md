from app.steps.images import find_images

MD = """# ТЗ

## 1.6. Обновление рендера сцены

> Первый абзац раздела.
>
> СЕЙЧАС:
>
> <img src="./media/a.png" style="width:1in" alt="Изображение выглядит как текст, снимок экрана" />
>
> Рисунок 3 — рендер до
>
> БУДЕТ:
>
> <img src="./media/b.png" />

Дальше текст.

| AS IS | TO BE |
|---|---|
| <img src="./media/a.png" /> | ![макет](embed1/media/c.png) |
"""


def test_find_images_and_context():
    imgs = find_images(MD)
    assert [(i.index, i.src) for i in imgs] == [
        (1, "./media/a.png"),
        (2, "./media/b.png"),
        (3, "embed1/media/c.png"),
    ]
    a, b, c = imgs
    assert a.lines == [8, 20]  # одна картинка в двух местах
    assert a.context.heading == "1.6. Обновление рендера сцены"
    assert a.context.before == ["Первый абзац раздела.", "СЕЙЧАС:"]
    assert a.context.caption == "Рисунок 3 — рендер до"  # автоматический alt Word отброшен
    assert a.context.after == ["БУДЕТ:"]

    assert b.context.before == ["Рисунок 3 — рендер до", "БУДЕТ:"]
    assert b.context.after == ["Дальше текст."]

    assert c.context.caption == "макет"  # осмысленный alt идёт в подпись
    assert c.context.before == ["Дальше текст.", "AS IS | TO BE"]  # без разделителя таблицы


def test_as_prompt():
    p = find_images(MD)[0].context.as_prompt()
    assert p.startswith("Раздел: 1.6. Обновление рендера сцены\n\nПодпись: Рисунок 3")
    assert "Текст до картинки:\nПервый абзац раздела.\nСЕЙЧАС:" in p


def test_no_images():
    assert find_images("# Пусто\n\nтекст") == []
