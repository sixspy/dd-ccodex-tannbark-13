"""业务不变量与校验。"""
from __future__ import annotations


class RuleError(Exception):
    """可预期业务拒绝。"""


class PermError(PermissionError):
  pass


def require_text(value: str, label: str, min_len: int = 1, max_len: int = 120) -> str:
    v = (value or "").strip()
    if len(v) < min_len:
        raise RuleError(f"{label}不能为空")
    if len(v) > max_len:
        raise RuleError(f"{label}过长")
    return v


def require_positive(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x <= 0:
        raise RuleError(f"{label}须大于零")
    return x


def require_non_negative(n: float, label: str) -> float:
    try:
        x = float(n)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"{label}须为数字") from exc
    if x < 0:
        raise RuleError(f"{label}不能为负")
    return x


# 浸酸 pH 合理区间（演示口径）
PICKLE_PH_MIN = 1.8
PICKLE_PH_MAX = 3.2

# 厚度检选合格带（毫米）
GAUGE_THICK_MIN = 0.9
GAUGE_THICK_MAX = 1.6

# 未封存鞣液禁止正式结批
LIQUOR_MUST_SEAL_FOR_FORMAL = True

# 厚度不合格禁止裁样发运扣面积
GAUGE_MUST_PASS_FOR_CUT = True

# ---- tannbark-13 取舍段（写死，不得两路并用）----
# 正确性口径只能择一：甲 或 乙。
#   甲：联锁复位核验与正式计量写入同事务落库，失败则正式栏零新增。
#   乙：影子计量匣暂存，正式计量栏升正前零改，确认后原子升正。
# 本班择甲。乙路径的影子升正接口不得实现。
FAT_INTERLOCK_METER_PATH = "甲"
FAT_MUST_RESET_BEFORE_FORMAL = True
# 复位回执未落，计量只许进影子匣；影子匣不得升正。
FAT_RECEIPT_REQUIRED_FOR_FORMAL = True