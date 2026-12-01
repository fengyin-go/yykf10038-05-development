"""物种观测领域服务：审核流与成果取证标记联动。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.evidence import FLAG_DISPUTED, FLAG_NORMAL


class ObservationService(BaseModuleService):
    MODULE = "observation"
    ENTITY = "观测记录"
    OPERATION_TERM = "审核记录"
    LIST_FIELDS = ["观测物种", "观测数量", "发现位置", "生境描述", "观测时间", "观测人员", "观测状态", "备注说明"]
    REQUIRED_FIELDS = ["观测物种", "观测数量", "发现位置"]
    STATUS_ORDER = ["草稿", "待审核", "已确认", "存疑已复核"]
    ACTION_RULES = {"审核记录": "已确认", "标记存疑": "草稿", "复核确认": "存疑已复核"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry, message = super().run_action(entry_id, action)
        if entry is None:
            return entry, message
        # 标记存疑后新借阅申请不得领取；复核/审核确认后解除存疑标记。
        if action == "标记存疑":
            entry["evidence_flag"] = FLAG_DISPUTED
        elif action in {"复核确认", "审核记录"}:
            entry["evidence_flag"] = FLAG_NORMAL
        return entry, message

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is not None:
            entry.setdefault("evidence_flag", FLAG_NORMAL)
            entry.setdefault("record_version", values.get("record_version", "V1"))
            entry.setdefault("series_id", values.get("series_id"))
        return entry, missing
