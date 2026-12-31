from fastapi.testclient import TestClient


def test_ui_root_and_static_assets(client: TestClient) -> None:
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers["content-type"]
    assert "TraceLite" in home.text
    assert "Generate traffic" in home.text
    assert 'data-view="errors"' not in home.text

    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "--bg-canvas" in css.text

    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "/api/v1/metrics/services" in js.text
    assert "/api/v1/demo/generate" in js.text
