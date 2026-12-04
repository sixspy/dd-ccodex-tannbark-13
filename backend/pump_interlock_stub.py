"""加脂泵联锁装置空桩：接口保留，暂无设备驱动。"""
from __future__ import annotations

from typing import Any

STUB_STATUS = "未对接"


def meta() -> dict[str, Any]:
    return {
        "name": "加脂泵联锁装置",
        "status": STUB_STATUS,
        "capabilities": [],
        "note": "题面预留空桩，生产环境需对接联锁触点与复位回执串口",
    }


def probe_live(_pump_code: str = "") -> dict[str, Any]:
    return {
        "ok": False,
        "error": "加脂泵联锁装置空桩，无法读取实时联锁触点",
        "stub": True,
        "pump_code": _pump_code,
    }
