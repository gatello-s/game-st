"""API/cookie integration tests."""

from __future__ import annotations

from app.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def _new_client(app) -> TestClient:
    return TestClient(app)


def test_create_join_cookie_auth_and_hidden_colors():
    app = create_app(Settings(store_backend="memory", history_backend="none"))
    host_client = _new_client(app)
    res = host_client.post("/api/rooms", json={"name": "Хост", "role": "master"})
    assert res.status_code == 200
    assert "gst_session" in res.cookies
    code = res.json()["state"]["code"]
    host_view = res.json()["state"]
    assert host_view["is_master_view"] is True

    agent_client = _new_client(app)
    res2 = agent_client.post(
        f"/api/rooms/{code}/join",
        json={"name": "Агент", "team": "red", "role": "agent"},
    )
    assert res2.status_code == 200
    agent_view = res2.json()["state"]
    assert agent_view["is_master_view"] is False
    assert all("color" not in cell for cell in agent_view["board"])

    # Host fills AI slots and starts the match.
    res3 = host_client.post(f"/api/rooms/{code}/action", json={"type": "fill_ai"})
    assert res3.status_code == 200
    res4 = host_client.post(f"/api/rooms/{code}/action", json={"type": "start_match"})
    assert res4.status_code == 200
    assert res4.json()["state"]["config"]["team_size"] == 3
    assert all("color" in cell for cell in res4.json()["state"]["board"])

    # Agent still never receives hidden colours.
    state_res = agent_client.get(f"/api/rooms/{code}/state")
    assert state_res.status_code == 200
    view = state_res.json()["state"]
    assert view["is_master_view"] is False
    assert all("color" not in cell for cell in view["board"])
    assert len(view["participants"]) == 6


def test_unauthenticated_access_is_rejected():
    app = create_app(Settings(store_backend="memory", history_backend="none"))
    res = _new_client(app).post("/api/rooms", json={"name": "Хост"})
    code = res.json()["state"]["code"]
    assert _new_client(app).get(f"/api/rooms/{code}/state").status_code == 401


def test_websocket_cookie_auth_and_live_projection():
    app = create_app(Settings(store_backend="memory", history_backend="none"))
    client = _new_client(app)
    res = client.post("/api/rooms", json={"name": "Хост", "role": "master"})
    code = res.json()["state"]["code"]
    session = res.cookies.get("gst_session")
    assert session

    with client.websocket_connect(f"/ws/rooms/{code}") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "state"
        assert msg["state"]["is_master_view"] is True
        assert all("color" in cell for cell in msg["state"]["board"])

        ws.send_json({"type": "fill_ai"})
        msg2 = ws.receive_json()
        assert msg2["type"] == "state"
        assert len(msg2["state"]["participants"]) == 6

        ws.send_json({"type": "start_match"})
        msg3 = ws.receive_json()
        assert msg3["type"] == "state"
        assert msg3["state"]["phase"] == "clue"

