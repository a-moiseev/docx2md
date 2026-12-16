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
    assert a.lines == [8, 20]  # one image in two places
    assert a.context.heading == "1.6. Обновление рендера сцены"
    assert a.context.before == ["Первый абзац раздела.", "СЕЙЧАС:"]
    assert a.context.caption == "Рисунок 3 — рендер до"  # Word's automatic alt is dropped
    assert a.context.after == ["БУДЕТ:"]

    assert b.context.before == ["Рисунок 3 — рендер до", "БУДЕТ:"]
    assert b.context.after == ["Дальше текст."]

    assert c.context.caption == "макет"  # a meaningful alt becomes the caption
    assert c.context.before == ["Дальше текст.", "AS IS | TO BE"]  # no table separator


def test_as_prompt():
    p = find_images(MD)[0].context.as_prompt()
    assert p.startswith("Section: 1.6. Обновление рендера сцены\n\nCaption: Рисунок 3")
    assert "Text before the image:\nПервый абзац раздела.\nСЕЙЧАС:" in p


def test_no_images():
    assert find_images("# Пусто\n\nтекст") == []
