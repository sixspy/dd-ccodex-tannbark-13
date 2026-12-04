"""tannbark-13 · 加脂泵联锁未复位禁计量落账（甲路径失败测 · 先红）。

现场事故（寅班）：加脂泵联锁未复位、复位回执未落，计量却已落正式栏。
夹具「联锁未复位却落账」按事故快照布置：泵态未复位、无回执，且正式计量
栏已有一条历史落账（receipt 为空）。

本测固定甲路径口径：联锁复位核验与正式计量写入同事务落库，失败则正式栏
零新增；复位回执未落，计量只许进影子匣，影子匣不得升正。修复前以下断言
必须为红。
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TMP = tempfile.NamedTemporaryFile(prefix="tb13_interlock_", suffix=".db", delete=False)
_TMP.close()
_DB = Path(_TMP.name)

import app as app_mod  # noqa: E402
from backend import store  # noqa: E402

_FORMAL = "fatliquor_meter_formal"
_SHADOW = "fatliquor_meter_shadow"


@pytest.fixture(scope="module")
def client():
    """本班独核：独立临时库，不借邻题夹具。"""
    prev = os.environ.get("TANNBARK_DB")
    app_mod._conn = None
    os.environ["TANNBARK_DB"] = str(_DB)
    store.bootstrap(app_mod.conn())
    with TestClient(app_mod.app) as c:
        yield c
    app_mod._conn.close()
    app_mod._conn = None
    if prev is None:
        os.environ.pop("TANNBARK_DB", None)
    else:
        os.environ["TANNBARK_DB"] = prev


def _raw() -> sqlite3.Connection:
    c = sqlite3.connect(str(_DB))
    c.row_factory = sqlite3.Row
    return c


def _counts(pump_id: int) -> tuple[int, int]:
    c = _raw()
    formal = c.execute(
        f"SELECT COUNT(*) FROM {_FORMAL} WHERE pump_id=?", (pump_id,)
    ).fetchone()[0]
    shadow = c.execute(
        f"SELECT COUNT(*) FROM {_SHADOW} WHERE pump_id=?", (pump_id,)
    ).fetchone()[0]
    c.close()
    return int(formal), int(shadow)


def _login(client: TestClient) -> dict:
    r = client.post("/api/login", json={"username": "tanner", "password": "bark-demo"})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def _fixture_accident(client: TestClient, headers: dict, code: str, batch_id: int = 2) -> int:
    """夹具「联锁未复位却落账」：泵未复位、无回执、正式栏已有历史落账。"""
    r = client.post(
        "/api/pumps",
        headers=headers,
        json={"pump_code": code, "batch_id": batch_id, "note": "寅班加脂泵"},
    )
    assert r.status_code == 200, r.text
    pid = int(r.json()["item"]["id"])
    c = _raw()
    c.execute(
        f"""
        INSERT INTO {_FORMAL}
        (pump_id, batch_id, attempt_no, liters, reset_receipt_id,
         recorded_at, operator, note)
        VALUES (?, ?, ?, 12.0, NULL, '2026-12-04T06:00:00+00:00',
                '鞣制工', '寅班联锁未复位却计量落账')
        """,
        (pid, batch_id, f"{code}-LEGACY-001"),
    )
    c.commit()
    c.close()
    return pid


def _pump(client: TestClient, headers: dict, pump_id: int) -> dict:
    r = client.get("/api/pumps", headers=headers)
    assert r.status_code == 200, r.text
    for item in r.json()["items"]:
        if item["id"] == pump_id:
            return item
    raise AssertionError(f"泵 {pump_id} 不在联锁台账")


def _meter_state(client: TestClient, headers: dict, pump_id: int) -> dict:
    r = client.get(f"/api/pumps/{pump_id}/meter", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_accident_snapshot_is_unreceipted_formal(client: TestClient):
    """夹具先复现事故：未复位、无回执、正式栏已有落账。"""
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-01")
    item = _pump(client, h, pid)
    assert item["interlock_state"] == "未复位"
    assert item["latest_reset"] is None
    assert item["can_meter"] is False
    assert item["unreceipted_formal"] == 1
    formal, shadow = _counts(pid)
    assert (formal, shadow) == (1, 0)


def test_unreset_pump_cannot_grow_formal_column(client: TestClient):
    """失败测甲：未复位仍增正式计量。"""
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-02")
    before = _meter_state(client, h, pid)
    assert before["formal_count"] == 1
    assert before["shadow_count"] == 0

    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-02-A", "liters": 11.5, "note": "联锁未复位试落账"},
    )
    assert r.status_code == 200, r.text
    body = r.json()["item"]
    assert body["stage"] == "shadow"
    assert body["formal_new"] == 0
    assert body["shadow_new"] == 1

    after = _meter_state(client, h, pid)
    assert after["formal_count"] == before["formal_count"], "正式计量栏必须零新增"
    assert after["shadow_count"] == before["shadow_count"] + 1
    assert [x["attempt_no"] for x in after["shadow"]] == ["YIN-02-A"]
    formal, shadow = _counts(pid)  # 落库边界直查，不经接口口径
    assert formal == 1 and shadow == 1


def test_unreset_pump_page_verdict_is_forbidden(client: TestClient):
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-03")
    item = _pump(client, h, pid)
    assert item["interlock_state"] == "未复位"
    assert item["latest_reset"] is None
    assert item["can_meter"] is False
    assert "禁计" in item["meter_verdict"]
    assert "影子" in item["meter_verdict"]


def test_joint_inspection_flags_unreceipted_posting(client: TestClient):
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-04")
    r = client.get("/api/peripherals/joint-check", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["unreceipted_formal"] >= 1
    assert "P-YIN-04" in body["interlock_faults"]
    assert body["live_ready"] is False, "外设空桩不得伪装在线"
    assert body["correctness_path"] == "甲"
    assert any(
        x["device"] == "加脂泵联锁装置" and x["live"]["stub"] is True
        for x in body["items"]
    )
    formal, _ = _counts(pid)
    assert formal == 1


def test_reset_receipt_then_formal_in_one_transaction(client: TestClient):
    """甲路径：复位核验与正式写入同事务；回执落库后才许进正式栏。"""
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-05")
    r = client.post(
        f"/api/pumps/{pid}/reset",
        headers=h,
        json={"receipt_code": "ILK-RST-YIN-0001", "memo": "寅班联锁复位复核"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["item"]["interlock_state"] == "已复位"
    assert r.json()["item"]["can_meter"] is True

    before = _meter_state(client, h, pid)
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-05-A", "liters": 9.8, "note": "复位回执已落"},
    )
    assert r.status_code == 200, r.text
    body = r.json()["item"]
    assert body["stage"] == "formal"
    assert body["formal_new"] == 1
    assert body["shadow_new"] == 0
    assert body["reset_receipt"] == "ILK-RST-YIN-0001"

    after = _meter_state(client, h, pid)
    assert after["formal_count"] == before["formal_count"] + 1
    assert after["shadow_count"] == before["shadow_count"]

    c = _raw()
    formal_row = c.execute(
        f"""
        SELECT * FROM {_FORMAL}
        WHERE pump_id=? AND attempt_no='YIN-05-A'
        """,
        (pid,),
    ).fetchone()
    assert formal_row is not None
    receipt = c.execute(
        """
        SELECT * FROM fatliquor_pump_reset_receipts
        WHERE pump_id=? AND receipt_code='ILK-RST-YIN-0001'
        """,
        (pid,),
    ).fetchone()
    assert receipt is not None
    assert int(formal_row["reset_receipt_id"]) == int(receipt["id"]), "正式计量须绑定复位回执"
    assert int(receipt["consumed_meter_id"]) == int(formal_row["id"]), "回执与正式写入同事务核销"
    assert receipt["consumed_at"] != ""
    locks = c.execute(
        "SELECT COUNT(*) FROM mutex_locks WHERE kind='联锁计量锁' AND ref_id=?", (pid,)
    ).fetchone()[0]
    c.close()
    assert int(locks) == 0, "计量结束后联锁计量锁须释放"
    assert c is not None


def test_trip_after_reset_returns_to_shadow_only(client: TestClient):
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-06")
    client.post(
        f"/api/pumps/{pid}/reset",
        headers=h,
        json={"receipt_code": "ILK-RST-YIN-0002", "memo": "复位"},
    )
    r = client.post(
        f"/api/pumps/{pid}/trip", headers=h, json={"reason": "联锁点检断开"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["item"]["interlock_state"] == "未复位"
    assert r.json()["item"]["can_meter"] is False

    before = _meter_state(client, h, pid)
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-06-A", "liters": 8.6, "note": "复位后再次断开"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["item"]["stage"] == "shadow"
    assert r.json()["item"]["formal_new"] == 0
    after = _meter_state(client, h, pid)
    assert after["formal_count"] == before["formal_count"]
    assert after["shadow_count"] == before["shadow_count"] + 1
    formal, shadow = _counts(pid)
    assert formal == 1 and shadow == 1


def test_duplicate_attempt_is_rejected_without_formal_growth(client: TestClient):
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-07")
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-07-S", "liters": 7.0, "note": "先入影子匣"},
    )
    assert r.status_code == 200, r.text
    client.post(
        f"/api/pumps/{pid}/reset",
        headers=h,
        json={"receipt_code": "ILK-RST-YIN-0003", "memo": "复核再复位"},
    )
    before = _meter_state(client, h, pid)
    # 影子匣序号复用，禁升正。
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-07-S", "liters": 6.5, "note": "复用影子序号"},
    )
    assert r.status_code == 400, r.text
    # 正式栏重号，亦须拒。
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "P-YIN-07-LEGACY-001", "liters": 6.0, "note": "复用事故序号"},
    )
    assert r.status_code == 400, r.text
    after = _meter_state(client, h, pid)
    assert after["formal_count"] == before["formal_count"]
    assert after["shadow_count"] == before["shadow_count"]
    formal, shadow = _counts(pid)
    assert formal == 1 and shadow == 1


def test_no_mirage_promotion_endpoint(client: TestClient):
    """择甲：乙路径的影子升正接口不得存在，禁两路并用。"""
    h = _login(client)
    pid = _fixture_accident(client, h, "P-YIN-08")
    r = client.post(
        f"/api/pumps/{pid}/meter",
        headers=h,
        json={"attempt_no": "YIN-08-S", "liters": 5.0, "note": "影子匣留痕"},
    )
    assert r.status_code == 200, r.text
    sid = r.json()["item"]["shadow_id"]
    for path in (
        f"/api/pumps/{pid}/meter/promote",
        f"/api/fat/meter/shadow/{sid}/promote",
    ):
        r = client.post(path, headers=h, json={"receipt_code": "ILK-RST-YIN-9999"})
        assert r.status_code == 404, f"乙路径接口 {path} 不得存在"
