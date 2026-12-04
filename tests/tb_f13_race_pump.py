"""tannbark-13 争用失败测：联锁计量锁双成须红。

同一加脂泵、同一联锁复位回执、两条并发计量请求：只许一笔进正式栏。
若锁未生效导致正式栏双成，本测必红。
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TMP = tempfile.NamedTemporaryFile(prefix="tb13_race_", suffix=".db", delete=False)
_TMP.close()
_DB = Path(_TMP.name)

import app as app_mod  # noqa: E402
from backend import fat_meter_flow, store  # noqa: E402


@pytest.fixture(scope="module")
def client():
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


def _login(client: TestClient) -> dict:
    r = client.post("/api/login", json={"username": "tanner", "password": "bark-demo"})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def test_lock_kind_is_interlock_meter_lock(client: TestClient):
    assert fat_meter_flow.LOCK_KIND == "联锁计量锁"


def test_concurrent_same_receipt_only_one_formal(client: TestClient, monkeypatch):
    h = _login(client)
    r = client.post(
        "/api/pumps",
        headers=h,
        json={"pump_code": "P-RACE-01", "batch_id": 2, "note": "并发双请求"},
    )
    assert r.status_code == 200, r.text
    pid = r.json()["item"]["id"]

    acquire_calls: list[tuple[str, int]] = []
    real_acquire = fat_meter_flow.mutex.acquire

    def spy_acquire(conn, kind, ref_id, holder, ttl_sec=900):
        acquire_calls.append((kind, int(ref_id)))
        return real_acquire(conn, kind, ref_id, holder, ttl_sec)

    monkeypatch.setattr(fat_meter_flow.mutex, "acquire", spy_acquire)

    rounds = 6
    for i in range(rounds):
        c = _raw()
        c.execute("DELETE FROM fatliquor_meter_formal WHERE pump_id=?", (pid,))
        c.execute("DELETE FROM fatliquor_meter_shadow WHERE pump_id=?", (pid,))
        c.execute("DELETE FROM fatliquor_pump_reset_receipts WHERE pump_id=?", (pid,))
        c.execute(
            "INSERT INTO fatliquor_pump_reset_receipts "
            "(pump_id, receipt_code, reset_by, reset_at, memo) "
            "VALUES (?, ?, '鞣制工', '2026-12-04T00:00:00+00:00', '并发演练')",
            (pid, f"RACE-RST-{i}"),
        )
        c.execute("UPDATE fatliquor_pumps SET interlock_state='已复位' WHERE id=?", (pid,))
        c.commit()
        c.close()

        results: list[dict] = []

        def worker(tag: str) -> None:
            r = client.post(
                f"/api/pumps/{pid}/meter",
                headers=h,
                json={"attempt_no": f"RACE-{i}-{tag}", "liters": 10.0},
            )
            results.append({"status": r.status_code, "body": r.json()})

        t1 = threading.Thread(target=worker, args=("A",))
        t2 = threading.Thread(target=worker, args=("B",))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        c = _raw()
        formal = c.execute(
            "SELECT COUNT(*) FROM fatliquor_meter_formal WHERE pump_id=?", (pid,)
        ).fetchone()[0]
        shadow = c.execute(
            "SELECT COUNT(*) FROM fatliquor_meter_shadow WHERE pump_id=?", (pid,)
        ).fetchone()[0]
        c.close()

        formal_ok = [
            x for x in results
            if x["status"] == 200 and x["body"]["item"]["stage"] == "formal"
        ]
        assert int(formal) <= 1, f"第{i}轮正式栏双成：{formal} 笔"
        assert len(formal_ok) <= 1, f"第{i}轮双请求均报正式：{results}"
        assert int(formal) + int(shadow) == 2, f"第{i}轮落账丢失：{formal}+{shadow}"
        assert len(results) == 2

    assert acquire_calls, "并发请求必须经过联锁计量锁"
    assert all(kind == "联锁计量锁" and ref == pid for kind, ref in acquire_calls)
    assert len(acquire_calls) == rounds * 2

    locks = client.get("/api/mutex/locks", headers=h).json()["items"]
    assert not [x for x in locks if x["kind"] == "联锁计量锁"], "演练结束锁须全部释放"
