import json
import logging

from fastapi.testclient import TestClient

from app.api import app
from app.logs import JsonFormatter, TextFormatter, request_id
from tests.conftest import requires_pandoc
from tests.test_convert import post


def record(msg="привет", level=logging.INFO, exc_info=None, **extra):
    r = logging.LogRecord("docx2md", level, __file__, 1, msg, None, exc_info)
    for k, v in extra.items():
        setattr(r, k, v)
    return r


def as_json(r):
    return json.loads(JsonFormatter().format(r))


def access_records(caplog):
    return [r for r in caplog.records if r.name == "docx2md" and hasattr(r, "ecs")]


def test_json_ecs_fields():
    doc = as_json(
        record(
            ecs={"http": {"response": {"status_code": 200}}},
            fields={"client": "n8n", "llm": {"input_tokens": 5}},
        )
    )
    assert doc["message"] == "привет"
    assert doc["log"] == {"level": "info", "logger": "docx2md"}
    assert doc["@timestamp"].endswith("+00:00")
    assert doc["http"]["response"]["status_code"] == 200
    assert doc["docx2md"] == {"client": "n8n", "llm": {"input_tokens": 5}}


def test_json_request_id_merged_with_http():
    token = request_id.set("abc")
    try:
        r = logging.getLogger("docx2md").makeRecord(
            "docx2md",
            logging.INFO,
            __file__,
            1,
            "x",
            None,
            None,
            extra={"ecs": {"http": {"request": {"method": "POST"}}}},
        )
    finally:
        request_id.reset(token)
    doc = as_json(r)  # formatted outside the request
    assert doc["http"]["request"] == {"id": "abc", "method": "POST"}


def test_json_exception():
    try:
        raise ValueError("сломалось")
    except ValueError:
        import sys

        doc = as_json(record(level=logging.ERROR, exc_info=sys.exc_info()))
    assert doc["error"]["type"] == "ValueError"
    assert doc["error"]["message"] == "сломалось"
    assert "Traceback" in doc["error"]["stack_trace"]


def test_text_format_one_line():
    line = TextFormatter().format(record(fields={"client": "n8n"}))
    assert "INFO" in line and "привет" in line and '"client": "n8n"' in line


def test_request_id_echoed_or_generated():
    c = TestClient(app)
    assert c.get("/health", headers={"X-Request-ID": "n8n-exec-42"}).headers["x-request-id"] == (
        "n8n-exec-42"
    )
    bad = c.get("/health", headers={"X-Request-ID": "x\ny" * 10}).headers["x-request-id"]
    assert len(bad) == 32 and "\n" not in bad  # garbage is rejected: our own id
    assert len(c.get("/health").headers["x-request-id"]) == 32


def test_health_not_logged(caplog):
    with caplog.at_level("INFO"):
        TestClient(app).get("/health")
    assert access_records(caplog) == []


def test_unauthorized_logged_without_token(caplog):
    with caplog.at_level("INFO"):
        r = TestClient(app).post("/v1/convert", headers={"Authorization": "Bearer " + "s" * 40})
    (rec,) = access_records(caplog)
    assert rec.levelno == logging.WARNING
    assert rec.ecs["http"]["response"]["status_code"] == 401
    assert rec.fields["error"].startswith("Authorization: Bearer")
    assert r.headers["x-request-id"]
    text = "\n".join(JsonFormatter().format(r) for r in caplog.records)
    assert "s" * 40 not in text


@requires_pandoc
def test_convert_summary(client, make_docx, caplog):
    with caplog.at_level("INFO"):
        r = post(client, make_docx("# Раздел\n\nтекст\n"), describe_images="false")
    assert r.status_code == 200
    (rec,) = access_records(caplog)
    doc = as_json(rec)
    assert doc["http"]["response"]["status_code"] == 200
    assert doc["http"]["request"]["id"] == r.headers["x-request-id"]
    assert doc["event"]["duration"] > 0
    f = doc["docx2md"]
    assert f["client"] == "test" and f["file"] == "tz.docx" and f["describe_images"] is False
    assert f["size_kb"] >= 0 and f["convert_ms"] >= 0 and f["md_chars"] > 0
    assert "Раздел" not in json.dumps(doc, ensure_ascii=False)  # content is never logged


@requires_pandoc
def test_convert_summary_with_llm(client, make_docx, tmp_path, caplog):
    from PIL import Image

    img = tmp_path / "a.png"
    Image.new("RGB", (200, 200), "red").save(img)
    data = make_docx(f"# Раздел\n\nтекст\n\n![]({img})\n")
    with caplog.at_level("INFO"):
        assert post(client, data).status_code == 200
    f = as_json(access_records(caplog)[0])["docx2md"]
    assert f["images"] == 1 and f["describe_ms"] >= 0
    assert f["llm"]["provider"] == "fake" and f["llm"]["input_tokens"] == 10


def test_error_detail_logged(client, caplog):
    with caplog.at_level("INFO"):
        assert post(client, b"hello").status_code == 415
    (rec,) = access_records(caplog)
    assert rec.fields["error"] == "File does not look like a .docx"
