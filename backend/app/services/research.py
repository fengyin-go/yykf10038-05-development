"""科研合作领域服务：结题归档必须凭证据借阅联在成果取证台核验办理。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ResearchService(BaseModuleService):
    MODULE = "research"
    ENTITY = "合作项目"
    OPERATION_TERM = "跟踪进度"
    LIST_FIELDS = ["项目名称", "合作单位", "研究方向", "起止时间", "阶段成果", "研究人员", "项目状态", "备注说明"]
    REQUIRED_FIELDS = ["项目名称", "合作单位", "研究方向"]
    STATUS_ORDER = ["草稿", "待跟踪", "进行中", "已结题"]
    ACTION_RULES = {"跟踪进度": "进行中", "调整计划": "待跟踪", "结题归档": "已结题"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "结题归档":
            entry = self.get_entry(entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            # 状态流转只允许在 services 内改；结题归档改由成果取证台凭借阅联核验后落状态。
            return None, (
                "结题归档须凭证据借阅联在成果取证台办理：先确认项目当前可办理资格，"
                "再由 /api/evidence/deliveries/submit 送审结题件"
            )
        return super().run_action(entry_id, action)
