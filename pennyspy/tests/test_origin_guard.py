"""Other websites can't use the API through the user's browser; the web UI and scripts can."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pennyspy.origin_guard import OriginGuard


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(OriginGuard)

    @app.get("/credentials")
    @app.post("/credentials")
    def credentials() -> str:
        return "logins"

    return TestClient(app)


@pytest.mark.parametrize(
    ("origin", "host"),
    [
        ("http://10.0.0.10:5056", "10.0.0.10:5056"),
        ("http://localhost:5056", "localhost:5056"),
        ("https://home.example.ts.net:5056", "home.example.ts.net:5056"),
        ("https://pennyspy.example.com", "pennyspy.example.com"),
        ("https://pennyspy.example.com", "PennySpy.example.com:443"),
        ("http://[::1]:5056", "[::1]:5056"),
    ],
)
def test_web_ui_is_allowed(client: TestClient, origin: str, host: str) -> None:
    response = client.post("/credentials", headers={"Origin": origin, "Host": host})
    assert response.status_code == 200


def test_client_without_origin_is_allowed(client: TestClient) -> None:
    assert client.post("/credentials").status_code == 200


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://10.0.0.10",
        "http://10.0.0.10:8080",
        "http://10.0.0.10.evil.example:5056",
        "http://evil.example@other:5056",
        "http://10.0.0.10:notaport",
        "chrome-extension://10.0.0.10:5056",
        "null",
        "",
    ],
)
@pytest.mark.parametrize("method", ["GET", "POST", "OPTIONS"])
def test_other_origins_are_refused(client: TestClient, origin: str, method: str) -> None:
    response = client.request(
        method,
        "/credentials",
        headers={"Origin": origin, "Host": "10.0.0.10:5056", "Access-Control-Request-Method": "POST"},
    )
    assert response.status_code == 403
    assert "logins" not in response.text
    assert not [name for name in response.headers if name.startswith("access-control-")]


def test_proxy_that_rewrites_host_is_allowed(client: TestClient) -> None:
    headers = {"Origin": "https://bank.example", "Host": "127.0.0.1:5056", "X-Forwarded-Host": "bank.example"}
    assert client.post("/credentials", headers=headers).status_code == 200


def test_the_real_app_is_guarded() -> None:
    from pennyspy.pennyspy_api import app

    refused = TestClient(app).get("/version", headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403
    assert "access-control-allow-origin" not in refused.headers
