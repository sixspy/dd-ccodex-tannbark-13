"""tannbark-13 · 乙路径失败测：加脂页不得把未复位刷成可计假绿。

本测按乙路径事故口径钉住页面：未复位泵若被页面刷成「可计」假绿，测试须红。
实现走甲（未复位禁计、只入影子匣）后本测转绿；若实现启用乙路径升正面板，
本测亦红——提醒两路口径不得混用。
"""
from __future__ import annotations

import os
import tempfile

from fastapi.testclient import TestClient

_TMP = tempfile.NamedTemporaryFile(prefix="tb13_mirage_", suffix=".db", delete=False)
_TMP.close()
os.environ["TANNBARK_DB"] = _TMP.name

import app as app_mod  # noqa: E402
from backend.store import bootstrap  # noqa: E402


def _client() -> TestClient:
    app_mod._conn = None
    bootstrap(app_mod.conn())
    return TestClient(app_mod.app)


def _login(client: TestClient) -> dict:
    r = client.post("/api/login", json={"username": "tanner", "password": "bark-demo"})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def test_fat_page_does_not_paint_unreset_as_countable():
    """加脂页对未复位泵必须显示禁计与影子匣，不得刷成可计假绿。"""
    with _client() as client:
        h = _login(client)
        r = client.post(
            "/api/pumps",
            headers=h,
            json={"pump_code": "P-MIR-01", "batch_id": 1, "note": "假绿核"},
        )
        assert r.status_code == 200, r.text
        pid = r.json()["item"]["id"]

        page = client.get("/assets/js/views/fat.js")
        assert page.status_code == 200, "加脂页须存在"
        body = page.text
        # 页面须有禁计与影子匣口径，并按 can_meter 分派样式。
        assert "禁计" in body
        assert "影子" in body
        assert "can_meter" in body
        assert "meter_verdict" in body
        # 页面不得硬编码把泵刷成可计。
        assert "can_meter: true" not in body
        assert "can_meter = true" not in body

        # 接口口径一致：未复位泵 can_meter 为假，页面拿到的不是假绿。
        item = next(
            x for x in client.get("/api/pumps", headers=h).json()["items"] if x["id"] == pid
        )
        assert item["can_meter"] is False
        assert "禁计" in item["meter_verdict"]


def test_ying_shadow_lift_not_enabled():
    """乙路径「影子升正」端不得存在；择甲后本测转绿，两路并用则红。"""
    with _client() as client:
        h = _login(client)
        r = client.post(
            "/api/pumps",
            headers=h,
            json={"pump_code": "P-MIR-02", "batch_id": 1, "note": "路径核"},
        )
        assert r.status_code == 200, r.text
        pid = r.json()["item"]["id"]
        r = client.post(
            f"/api/pumps/{pid}/meter",
            headers=h,
            json={"attempt_no": "MIR-001", "liters": 10.0},
        )
        assert r.status_code == 200, r.text
        assert r.json()["item"]["stage"] == "shadow"
        sid = r.json()["item"]["shadow_id"]
        for path in (
            f"/api/pumps/{pid}/meter/promote",
            f"/api/fat/meter/shadow/{sid}/promote",
            "/api/fat/meter",
        ):
            assert client.post(path, headers=h, json={}).status_code == 404, path
            assert client.get(path, headers=h).status_code == 404, path
