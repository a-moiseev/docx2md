from app.steps.highlight import _mark_part, render_marks

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def run(text="", hl=None, fill=None, extra=""):
    props = ""
    if hl:
        props += f'<w:highlight w:val="{hl}"/>'
    if fill:
        props += f'<w:shd w:val="clear" w:fill="{fill}"/>'
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    t = f'<w:t xml:space="preserve">{text}</w:t>' if text else ""
    return f"<w:r>{rpr}{t}{extra}</w:r>"


def marked(*runs: str) -> str:
    xml = f"<w:document {W}><w:body><w:p>{''.join(runs)}</w:p></w:body></w:document>"
    out, _ = _mark_part(xml.encode())
    texts = __import__("re").findall(r"<w:t[^>]*>([^<]*)</w:t>", out.decode())
    return render_marks("".join(texts))


def test_highlight_and_fill():
    assert marked(run("a "), run("b", hl="yellow"), run(" c", fill="FF9900")) == (
        'a <mark data-color="yellow">b</mark><mark data-color="#ff9900"> c</mark>'
    )


def test_same_color_runs_merged():
    assert marked(run("a", hl="cyan"), run("b", hl="cyan")) == '<mark data-color="cyan">ab</mark>'


def test_white_and_near_white_ignored():
    assert marked(run("a", hl="white"), run("b", fill="F3F3F3"), run("c", fill="auto")) == "abc"


def test_textless_runs_not_marked():
    br = run(hl="cyan", extra="<w:br/>")
    assert marked(br, run("a"), run(hl="green")) == "a"


def test_highlight_removed_from_run():
    xml = f"<w:document {W}><w:body><w:p>{run('a', hl='yellow')}</w:p></w:body></w:document>"
    out, n = _mark_part(xml.encode())
    assert n == 1 and b"highlight" not in out
