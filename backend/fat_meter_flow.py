"""加脂计量：甲路径——复位核验与正式写入同事务落库（tannbark-13）。

正确性口径（写死）：联锁复位核验与正式计量写入同事务落库，失败则正式栏
零新增。复位回执未落，计量只许进影子匣；影子匣不得升正（乙路径不启用）。
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone

from backend import identity, mutex, policy
from backend.fat_pump_flow import LOCK_KIND

SHADOW = "shadow"
FORMAL = "formal"
STAGE_LABEL = {"shadow": "影子匣", "formal": "正式栏"}

# 进程内互斥：同一连接上的 BEGIN IMMEDIATE 需先串行，库内联锁计量锁留痕可断言。
_GUARD = threading.Lock()
_PUMP_GUARDS: dict[int, threading.Lock] = {}
_PUMP_GUARDS_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _guard_for(pump_id: int) -> threading.Lock:
    with _PUMP_GUARDS_LOCK:
        lock = _PUMP_GUARDS.get(pump_id)
        if lock is None:
            lock = threading.Lock()
            _PUMP_GUARDS[pump_id] = lock
        return lock


def _has_attempt(conn: sqlite3.Connection, attempt_no: str) -> bool:
    if conn.execute(
        "SELECT id FROM fatliquor_meter_formal WHERE attempt_no=?", (attempt_no,)
    ).fetchone():
        return True
    return bool(
        conn.execute(
            "SELECT id FROM fatliquor_meter_shadow WHERE attempt_no=?", (attempt_no,)
        ).fetchone()
    )


def _live_receipt(conn: sqlite3.Connection, pump_id: int) -> sqlite3.Row | None:
    """在案、未作废、未核销的复位回执才算数。"""
    return conn.execute(
        """
        SELECT * FROM fatliquor_pump_reset_receipts
        WHERE pump_id=? AND voided_at='' AND consumed_at=''
        ORDER BY id DESC LIMIT 1
        """,
        (pump_id,),
    ).fetchone()


def _pump_row(conn: sqlite3.Connection, pump_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM fatliquor_pumps WHERE id=?", (pump_id,)).fetchone()
    if not row:
        raise policy.RuleError("加脂泵不存在")
    return row


def record_meter(
    conn: sqlite3.Connection,
    user: dict,
    *,
    pump_id: int,
    attempt_no: str,
    liters: float,
    note: str = "",
) -> dict:
    attempt_no = policy.require_text(attempt_no, "计量单号")
    liters = policy.require_positive(liters, "计量升数")

    with _guard_for(int(pump_id)):
        mutex.acquire(conn, LOCK_KIND, pump_id, user["username"])
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                pump = _pump_row(conn, int(pump_id))
                if _has_attempt(conn, attempt_no):
                    raise policy.RuleError("计量单号已存在，禁重复落账")
                receipt = _live_receipt(conn, int(pump_id))
                reset_ok = pump["interlock_state"] == "已复位"

                if reset_ok and receipt is not None:
                    conn.execute(
                        """
                        INSERT INTO fatliquor_meter_formal
                        (pump_id, batch_id, attempt_no, liters, reset_receipt_id,
                         recorded_at, operator, note)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            int(pump["id"]),
                            pump["batch_id"],
                            attempt_no,
                            liters,
                            int(receipt["id"]),
                            _now(),
                            user["display_name"],
                            note or "",
                        ),
                    )
                    meter_id = int(
                        conn.execute(
                            "SELECT id FROM fatliquor_meter_formal WHERE attempt_no=?",
                            (attempt_no,),
                        ).fetchone()["id"]
                    )
                    conn.execute(
                        """
                        UPDATE fatliquor_pump_reset_receipts
                        SET consumed_meter_id=?, consumed_at=?
                        WHERE id=? AND consumed_at='' AND voided_at=''
                        """,
                        (meter_id, _now(), int(receipt["id"])),
                    )
                    conn.commit()
                    stage = FORMAL
                    receipt_code = receipt["receipt_code"]
                else:
                    # 复位核验失败：正式栏零新增，回滚后只落影子匣。
                    conn.rollback()
                    reason = "联锁未复位" if not reset_ok else "复位回执未落"
                    conn.execute(
                        """
                        INSERT INTO fatliquor_meter_shadow
                        (pump_id, batch_id, attempt_no, liters, reason,
                         created_at, operator, note)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            int(pump_id),
                            pump["batch_id"],
                            attempt_no,
                            liters,
                            reason,
                            _now(),
                            user["display_name"],
                            note or "",
                        ),
                    )
                    conn.commit()
                    meter_id = int(
                        conn.execute(
                            "SELECT id FROM fatliquor_meter_shadow WHERE attempt_no=?",
                            (attempt_no,),
                        ).fetchone()["id"]
                    )
                    stage = SHADOW
                    receipt_code = None
            except Exception:
                conn.rollback()
                raise
            # 审计留痕仍在本泵互斥内，避免与同连接上的 BEGIN IMMEDIATE 抢提交。
            identity.audit(
                conn,
                user["username"],
                "加脂计量落正式" if stage == FORMAL else "加脂计量入影子匣",
                f"pump_id={pump_id} attempt={attempt_no}",
            )
        finally:
            mutex.release(conn, LOCK_KIND, pump_id, user["username"])

    return {
        "stage": stage,
        "formal_new": 1 if stage == FORMAL else 0,
        "shadow_new": 1 if stage == SHADOW else 0,
        "meter_id": meter_id,
        "shadow_id": meter_id if stage == SHADOW else None,
        "attempt_no": attempt_no,
        "liters": liters,
        "reset_receipt": receipt_code,
    }


def unreceipted_formal_count(conn: sqlite3.Connection) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM fatliquor_meter_formal WHERE reset_receipt_id IS NULL"
        ).fetchone()[0]
    )


def unreceipted_pump_codes(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        """
        SELECT DISTINCT p.pump_code
        FROM fatliquor_meter_formal m
        JOIN fatliquor_pumps p ON p.id = m.pump_id
        WHERE m.reset_receipt_id IS NULL
        ORDER BY p.pump_code
        """
    ).fetchall()
    return [r["pump_code"] for r in rows]
