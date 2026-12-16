from tests.conftest import TOKEN


def body():
    yield b"x" * 1024
    raise AssertionError("the body must not be read")


def headers(**extra):
    return {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "multipart/form-data; boundary=b",
        **extra,
    }


def test_too_big_rejected_before_body_read(client, monkeypatch):
    monkeypatch.setattr("app.settings.MAX_UPLOAD_MB", 1)
    r = client.post(
        "/v1/convert", content=body(), headers=headers(**{"Content-Length": str(3 * 1024 * 1024)})
    )
    assert r.status_code == 413 and r.headers["x-request-id"]


def test_chunked_rejected(client):
    r = client.post("/v1/convert", content=body(), headers=headers())
    assert r.status_code == 411


def test_normal_size_passes(client):
    # with Content-Length within the limit the request reaches form validation
    assert client.post("/v1/convert", data={"describe_images": "false"}).status_code == 422
