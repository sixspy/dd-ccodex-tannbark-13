"""外设联检：空桩在线性 + 未回执正式计量齐查（tannbark-13）。"""
from __future__ import annotations

import sqlite3

from backend import (
    bath_temp_stub,
    fat_meter_flow,
    fat_pump_flow,
    ph_stub,
    pump_interlock_stub,
)


def joint_check(conn: sqlite3.Connection) -> dict:
    pumps = fat_pump_flow.list_pumps(conn)
    interlock_faults = [
        p["pump_code"]
        for p in pumps
        if (not p["can_meter"]) or p["unreceipted_formal"] > 0
    ]
    return {
        "correctness_path": "甲",
        "items": [
            {
                "device": "加脂泵联锁装置",
                "meta": pump_interlock_stub.meta(),
                "live": pump_interlock_stub.probe_live(),
            },
            {
                "device": "外置浸酸 pH 计",
                "meta": ph_stub.meta(),
                "live": ph_stub.probe_live(),
            },
            {
                "device": "鞣槽浴温探头",
                "meta": bath_temp_stub.meta(),
                "live": bath_temp_stub.read_vat_temp(""),
            },
        ],
        "live_ready": False,
        "unreceipted_formal": fat_meter_flow.unreceipted_formal_count(conn),
        "interlock_faults": interlock_faults,
        "pumps": pumps,
    }
