"""加脂泵联锁：状态、复位回执与联锁计量锁（tannbark-13）。"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from backend import identity, policy

LOCK_KIND = "联锁计量锁"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_pumps(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT p.*, b.batch_code
        FROM fatliquor_pumps p
        LEFT JOIN tan_batches b ON b.id = p.batch_id
        ORDER BY p.pump_code
        """
    ).fetchall()
    return [_shape(conn, r) for r in rows]


def get_pump(conn: sqlite3.Connection, pump_id: int) -> dict:
    row = conn.execute(
        """
        SELECT p.*, b.batch_code
        FROM fatliquor_pumps p
        LEFT JOIN tan_batches b ON b.id = p.batch_id
        WHERE p.id=?
        """,
        (pump_id,),
    ).fetchone()
    if not row:
        raise policy.RuleError("加脂泵不存在")
    return _shape(conn, row)


def create_pump(
    conn: sqlite3.Connection, user: dict, *, pump_code: str, batch_id: int | None, note: str = ""
) -> dict:
    pump_code = policy.require_text(pump_code, "泵编号")
    if conn.execute(
        "SELECT id FROM fatliquor_pumps WHERE pump_code=?", (pump_code,)
    ).fetchone():
        raise policy.RuleError("泵编号已存在")
    if batch_id is not None:
        if not conn.execute("SELECT id FROM tan_batches WHERE id=?", (batch_id,)).fetchone():
            raise policy.RuleError("鞣制场次不存在")
    conn.execute(
        """
        INSERT INTO fatliquor_pumps
        (pump_code, batch_id, interlock_state, note, updated_at)
        VALUES (?, ?, '未复位', ?, ?)
        """,
        (pump_code, batch_id, note or "", _now()),
    )
    conn.commit()
    identity.audit(conn, user["username"], "登记加脂泵", pump_code)
    pid = conn.execute(
        "SELECT id FROM fatliquor_pumps WHERE pump_code=?", (pump_code,)
    ).fetchone()["id"]
    return get_pump(conn, int(pid))


def _shape(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    """泵态 + 最新有效复位回执 + 未核销正式计数 + 可计判词。"""
    latest = conn.execute(
        """
        SELECT * FROM fatliquor_pump_reset_receipts
        WHERE pump_id=? AND voided_at='' AND consumed_at=''
        ORDER BY id DESC LIMIT 1
        """,
        (row["id"],),
    ).fetchone()
    unreceipted = conn.execute(
        """
        SELECT COUNT(*) FROM fatliquor_meter_formal
        WHERE pump_id=? AND reset_receipt_id IS NULL
        """,
        (row["id"],),
    ).fetchone()[0]
    reset_ok = row["interlock_state"] == "已复位"
    can_meter = bool(reset_ok and latest is not None)
    if not reset_ok:
        verdict = "联锁未复位，禁计；计量只入影子匣，正式栏零新增"
    elif latest is None:
        verdict = "复位回执未落，禁计；计量只入影子匣"
    else:
        verdict = "联锁已复位且回执在案，可计并原子落正式栏"
    data = dict(row)
    data["latest_reset"] = dict(latest) if latest else None
    data["unreceipted_formal"] = int(unreceipted)
    data["can_meter"] = can_meter
    data["meter_verdict"] = verdict
    return data


def reset_pump(
    conn: sqlite3.Connection, user: dict, *, pump_id: int, receipt_code: str, memo: str = ""
) -> dict:
    """复位并落回执：回执是正式计量的唯一凭据。"""
    receipt_code = policy.require_text(receipt_code, "复位回执号")
    pump = get_pump(conn, pump_id)
    if conn.execute(
        "SELECT id FROM fatliquor_pump_reset_receipts WHERE receipt_code=?",
        (receipt_code,),
    ).fetchone():
        raise policy.RuleError("复位回执号已存在")
    conn.execute(
        """
        INSERT INTO fatliquor_pump_reset_receipts
        (pump_id, receipt_code, reset_by, reset_at, memo)
        VALUES (?, ?, ?, ?, ?)
        """,
        (pump_id, receipt_code, user["display_name"], _now(), memo or ""),
    )
    conn.execute(
        "UPDATE fatliquor_pumps SET interlock_state='已复位', updated_at=? WHERE id=?",
        (_now(), pump_id),
    )
    conn.commit()
    identity.audit(conn, user["username"], "加脂泵联锁复位", f"{pump['pump_code']} {receipt_code}")
    return get_pump(conn, pump_id)


def trip_pump(conn: sqlite3.Connection, user: dict, *, pump_id: int, reason: str = "") -> dict:
    """联锁断开：泵态回未复位，在案未核销回执作废。"""
    pump = get_pump(conn, pump_id)
    conn.execute(
        "UPDATE fatliquor_pumps SET interlock_state='未复位', updated_at=? WHERE id=?",
        (_now(), pump_id),
    )
    conn.execute(
        """
        UPDATE fatliquor_pump_reset_receipts SET voided_at=?
        WHERE pump_id=? AND voided_at='' AND consumed_at=''
        """,
        (_now(), pump_id),
    )
    conn.commit()
    identity.audit(
        conn, user["username"], "加脂泵联锁断开",
        f"{pump['pump_code']} {policy.require_text(reason, '断开原因', min_len=1)}",
    )
    return get_pump(conn, pump_id)


def meter_state(conn: sqlite3.Connection, pump_id: int) -> dict:
    pump = get_pump(conn, pump_id)
    formal = conn.execute(
        "SELECT * FROM fatliquor_meter_formal WHERE pump_id=? ORDER BY id", (pump_id,)
    ).fetchall()
    shadow = conn.execute(
        "SELECT * FROM fatliquor_meter_shadow WHERE pump_id=? ORDER BY id", (pump_id,)
    ).fetchall()
    receipt_map = {
        int(r["id"]): r["receipt_code"]
        for r in conn.execute(
            "SELECT id, receipt_code FROM fatliquor_pump_reset_receipts WHERE pump_id=?",
            (pump_id,),
        ).fetchall()
    }
    formal_rows = []
    for r in formal:
        d = dict(r)
        rid = d.get("reset_receipt_id")
        d["reset_receipt_code"] = receipt_map.get(int(rid)) if rid else None
        formal_rows.append(d)
    return {
        "pump": pump,
        "formal": formal_rows,
        "shadow": [dict(r) for r in shadow],
        "formal_count": len(formal_rows),
        "shadow_count": len(shadow),
    }
