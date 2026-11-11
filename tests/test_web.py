import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.web.server import create_app
from tests.conftest import blurred, scene

TOKEN = "test-token"


@pytest.fixture
def library(make_photo, tmp_path):
    a = make_photo("lib/IMG_1.jpg", scene(1))
    b = str(tmp_path / "lib" / "IMG_1(1).jpg")
    shutil.copy(a, b)
    blurry = make_photo("lib/blur.jpg", blurred(scene(2), 12))
    make_photo("lib/fine.jpg", scene(3))
    return tmp_path / "lib", a, b, blurry


@pytest.fixture
def client(tmp_path):
    trashed = []

    def fake_trash(p):
        trashed.append(p)
        Path(p).unlink()

    app = create_app(tmp_path / "state", token=TOKEN, trash=fake_trash, allowed_hosts=("testserver",))
    with TestClient(app, headers={"X-Token": TOKEN}) as c:
        c.trashed = trashed
        yield c


def scan(client, folder, **opts):
    r = client.post("/api/scan", json={"folder": str(folder), "documents": False, **opts})
    assert r.status_code == 200, r.text
    for _ in range(200):
        s = client.get("/api/status").json()
        if s["state"] != "scanning":
            break
        time.sleep(0.05)
    assert s["state"] == "ready", s
    return client.get("/api/findings").json()


def test_index_embeds_token(client):
    r = client.get("/")
    assert r.status_code == 200 and TOKEN in r.text


def test_api_requires_token(client):
    assert client.get("/api/status", headers={"X-Token": "wrong"}).status_code == 403
    assert client.get(f"/api/status?t={TOKEN}", headers={"X-Token": ""}).status_code == 200


def test_foreign_host_rejected(client):
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 403


def test_scan_rejects_missing_folder(client, tmp_path):
    assert client.post("/api/scan", json={"folder": str(tmp_path / "nope")}).status_code == 400


def test_scan_delete_and_keep_flow(client, library):
    folder, a, b, blurry = library
    data = scan(client, folder)

    assert data["photo_count"] == 4
    cats = {f["category"]: f for f in data["findings"]}
    assert set(cats) == {"duplicates", "quality"}
    dup = cats["duplicates"]
    assert [p["suggest_delete"] for p in dup["photos"]] == [False, True]
    assert dup["photos"][1]["path"] == b

    assert client.get("/api/thumb", params={"p": a}).headers["content-type"] == "image/jpeg"
    assert client.get("/api/photo", params={"p": a}).status_code == 200

    r = client.post("/api/delete", json={"paths": [b]}).json()
    assert r == {"deleted": [b], "failed": []}
    assert client.trashed == [b] and Path(a).exists()

    data = client.get("/api/findings").json()
    assert [f["category"] for f in data["findings"]] == ["quality"]  # group resolved
    assert data["deleted_count"] == 1 and Path(data["log_path"]).exists()

    client.post("/api/keep", json={"ids": [data["findings"][0]["id"]]})
    assert client.get("/api/findings").json()["findings"] == []

    assert scan(client, folder)["findings"] == []  # keep is remembered
    assert len(scan(client, folder, ask_again=True)["findings"]) == 1


def test_cannot_touch_files_outside_scan(client, library, tmp_path):
    folder, *_ = library
    scan(client, folder)
    outsider = tmp_path / "secret.jpg"
    outsider.write_bytes(b"x")
    assert client.post("/api/delete", json={"paths": [str(outsider)]}).status_code == 400
    assert client.get("/api/photo", params={"p": str(outsider)}).status_code == 404
    assert outsider.exists()
