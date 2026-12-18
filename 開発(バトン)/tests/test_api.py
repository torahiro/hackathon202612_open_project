"""APIの基本的な動きを確かめるテスト。実行: python -m pytest"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from config import TestConfig  # noqa: E402
from services.similarity import similarity  # noqa: E402


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        yield c


def test_state_has_sample_data(client):
    d = client.get("/api/state").get_json()
    assert len(d["members"]) == 4
    assert any(i["k"] == "block" and i["open"] for i in d["items"])
    assert any("提出担当" in a["text"] for a in d["alerts"])


def test_resolve_blocker_goes_to_dict(client):
    d = client.get("/api/state").get_json()
    blocker = next(i for i in d["items"] if i["k"] == "block" and i["open"])
    r = client.post(f"/api/blockers/{blocker['id']}/resolve", json={"sol": "L.featureGroupでまとめて追加", "helper": "sato"})
    assert r.status_code == 200
    found = client.get("/api/dict?q=featureGroup").get_json()
    assert any(e["id"] == blocker["id"] for e in found)


def test_hints_suggest_technology(client):
    r = client.post("/api/items", json={"k": "block", "tx": "デプロイしたらDBが消える", "who": "ken"})
    hints = client.get(f"/api/hints/{r.get_json()['id']}").get_json()
    names = [t["tech"] for t in hints["tech"]]
    assert "gunicorn" in names or "Render / Railway" in names


def test_meeting_end_moves_notes_to_items(client):
    client.post("/api/notes", json={"k": "decide", "tx": "発表は3分", "why": "持ち時間が5分"})
    client.post("/api/notes", json={"k": "todo", "tx": "デモ台本を書く", "who": "tora"})
    assert client.post("/api/meeting/end").status_code == 200
    d = client.get("/api/state").get_json()
    assert d["notes"] == []
    assert any(i["k"] == "decide" and i["why"] == "持ち時間が5分" for i in d["items"])


def test_duty_and_member_update(client):
    assert client.put("/api/duties/submit", json={"member": "ken"}).status_code == 200
    assert client.patch("/api/members/mina", json={"state": "ok"}).status_code == 200
    d = client.get("/api/state").get_json()
    assert not any(a.get("red") for a in d["alerts"])


def test_validation(client):
    assert client.post("/api/items", json={"k": "todo", "tx": ""}).status_code == 400
    assert client.patch("/api/members/mina", json={"state": "angry"}).status_code == 400
    assert client.get("/api/hints/99999").status_code == 404


def test_similarity_japanese():
    assert similarity("CORSエラーが出る", "フロントからPOSTするとCORSエラーになる") > 0.25
    assert similarity("デモ動画を撮る", "CORSエラー") < 0.25


def test_to_revive_prefills_post_form(client):
    from urllib.parse import parse_qs, urlparse

    res = client.get("/to-revive")
    assert res.status_code == 302
    url = urlparse(res.headers["Location"])
    assert url.path == "/apps/new"
    q = parse_qs(url.query)
    assert q["title"] == ["共有アプリ"]
    assert q["hackathon"] == ["ハッカソン"]
    assert "【チーム】" in q["description"][0]
    assert q["baton_url"][0].startswith("http://localhost/")
