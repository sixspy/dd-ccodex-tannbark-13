"""tannbark-13 并发双请求演练：同一加脂泵、同一联锁复位回执。

用法（独立临时库，不触碰正式库）：
    python scripts/race_tb_f13_pump.py

甲路径口径：联锁复位核验与正式计量写入同事务。并发双请求只许一笔进正式
栏；若正式栏双成即退出码 2（须红）。
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run(rounds: int = 5) -> dict:
    tmp = tempfile.NamedTemporaryFile(prefix="tb13_race_", suffix=".db", delete=False)
    tmp.close()
    os.environ["TANNBARK_DB"] = tmp.name

    import app as app_mod
    from backend import store
    from backend.fat_meter_flow import record_meter

    app_mod._conn = None
    store.bootstrap(app_mod.conn())
    conn = app_mod.conn()
    user = {"id": 1, "username": "tanner", "display_name": "鞣制工", "role": "工段长"}

    c = conn
    c.execute(
        "INSERT INTO fatliquor_pumps (pump_code, batch_id, interlock_state, note, updated_at) "
        "VALUES ('P-RACE-01', 2, '未复位', '并发演练', '2026-12-04T00:00:00+00:00')"
    )
    pump_id = c.execute(
        "SELECT id FROM fatliquor_pumps WHERE pump_code='P-RACE-01'"
    ).fetchone()["id"]

    doubles = 0
    for i in range(rounds):
        c.execute(
            "UPDATE fatliquor_pumps SET interlock_state='未复位' WHERE id=?", (pump_id,)
        )
        c.execute(
            "DELETE FROM fatliquor_meter_formal WHERE pump_id=?", (pump_id,)
        )
        c.execute(
            "DELETE FROM fatliquor_meter_shadow WHERE pump_id=?", (pump_id,)
        )
        c.execute(
            "DELETE FROM fatliquor_pump_reset_receipts WHERE pump_id=?", (pump_id,)
        )
        c.commit()
        c.execute(
            "INSERT INTO fatliquor_pump_reset_receipts "
            "(pump_id, receipt_code, reset_by, reset_at, memo) "
            "VALUES (?, ?, '鞣制工', '2026-12-04T00:00:00+00:00', '并发演练')",
            (pump_id, f"RACE-RST-{i}"),
        )
        c.execute(
            "UPDATE fatliquor_pumps SET interlock_state='已复位' WHERE id=?", (pump_id,)
        )
        c.commit()

        results: list[dict] = []

        def worker(tag: str) -> None:
            try:
                results.append(
                    record_meter(
                        conn, user, pump_id=int(pump_id),
                        attempt_no=f"RACE-{i}-{tag}", liters=10.0,
                    )
                )
            except Exception as exc:  # noqa: BLE001 并发演练记录异常即可
                results.append({"stage": "error", "error": str(exc)})

        t1 = threading.Thread(target=worker, args=("A",))
        t2 = threading.Thread(target=worker, args=("B",))
        t1.start(); t2.start()
        t1.join(); t2.join()

        formal = c.execute(
            "SELECT COUNT(*) FROM fatliquor_meter_formal WHERE pump_id=?",
            (pump_id,),
        ).fetchone()[0]
        shadow = c.execute(
            "SELECT COUNT(*) FROM fatliquor_meter_shadow WHERE pump_id=?",
            (pump_id,),
        ).fetchone()[0]
        formal_stages = [r for r in results if r.get("stage") == "formal"]
        if int(formal) > 1 or len(formal_stages) > 1:
            doubles += 1
        print(
            f"[round {i}] formal={formal} shadow={shadow} "
            f"stage={[r.get('stage') for r in results]} "
            f"err={[r.get('error','')[:120] for r in results if r.get('error')]}"
        )

    return {"rounds": rounds, "double_wins": doubles}


if __name__ == "__main__":
    summary = run()
    print(summary)
    # 正式栏双成即红。
    sys.exit(2 if summary["double_wins"] else 0)
