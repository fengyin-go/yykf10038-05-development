"""成果取证台 API 路由。

前缀 /api/evidence，必须在通用资源路由 /api/{module} 之前注册，
否则会被动态模块路由抢先匹配（见 routers/__init__.py）。
所有接口统一返回 {ok, message, data?}，业务校验全部在 services/evidence.py。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services import evidence

router = APIRouter(prefix="/api/evidence", tags=["成果取证台"])


class LoanApplyPayload(BaseModel):
    project_id: int
    observation_id: int
    applicant: str
    remark: str | None = None


class LoanNoPayload(BaseModel):
    loan_no: str
    issuer: str = "观测审核员周明"
    operator: str | None = None
    reason: str | None = None


class ObjectionPayload(BaseModel):
    observation_id: int
    recorder: str = "观测审核员周明"
    reason: str
    related_version: str | None = None


class ObjectionReviewPayload(BaseModel):
    reviewer: str = "复核员郑洁"
    uphold: bool = True
    note: str = ""


class RetentionPayload(BaseModel):
    loan_no: str
    reviewer: str = "复核员郑洁"
    reason: str
    source_loan_no: str | None = None


class RetentionLiftPayload(BaseModel):
    reviewer: str = "复核员郑洁"
    note: str = ""


class DeliverySubmitPayload(BaseModel):
    project_id: int
    loan_nos: list[str] = Field(default_factory=list)
    operator: str = "项目成员"
    remark: str | None = None


class IdOperatorPayload(BaseModel):
    operator: str = "审定人"
    receiver: str | None = None


class CorrectionPayload(BaseModel):
    delivery_id: int
    observation_id: int
    corrected_position: str
    operator: str = "观测审核员周明"
    note: str = ""


def _wrap(result: tuple[dict[str, Any] | None, str]) -> dict[str, Any]:
    entry, message = result
    return {"ok": entry is not None, "message": message, "data": entry}


@router.get("/desk")
def get_desk() -> dict[str, Any]:
    """取证台视图：已领用记录 + 待复核异议 + 留卷/结题/补正汇总。"""
    return {"ok": True, "message": "成果取证台数据就绪", "data": evidence.evidence_desk()}


# ---------------- 借阅联 ----------------

@router.post("/loans/apply")
def loan_apply(payload: LoanApplyPayload) -> dict[str, Any]:
    return _wrap(evidence.apply_loan(
        payload.project_id, payload.observation_id, payload.applicant, payload.remark))


@router.post("/loans/issue")
def loan_issue(payload: LoanNoPayload) -> dict[str, Any]:
    return _wrap(evidence.issue_loan(payload.loan_no, payload.issuer))


@router.post("/loans/renew")
def loan_renew(payload: LoanNoPayload) -> dict[str, Any]:
    operator = payload.operator or payload.issuer
    return _wrap(evidence.renew_loan(payload.loan_no, operator))


@router.post("/loans/reject")
def loan_reject(payload: LoanNoPayload) -> dict[str, Any]:
    return _wrap(evidence.reject_loan(
        payload.loan_no, payload.issuer, payload.reason or "未通过审核"))


@router.post("/loans/terminate")
def loan_terminate(payload: LoanNoPayload) -> dict[str, Any]:
    return _wrap(evidence.terminate_loan(
        payload.loan_no, payload.operator or payload.issuer, payload.reason or "结题归档"))


@router.get("/loans/{loan_no}/review")
def loan_review(loan_no: str) -> dict[str, Any]:
    """复查已签发借阅联当时冻结的记录版本。"""
    return _wrap(evidence.review_loan_record(loan_no))


# ---------------- 异议 ----------------

@router.post("/objections")
def objection_register(payload: ObjectionPayload) -> dict[str, Any]:
    return _wrap(evidence.register_objection(
        payload.observation_id, payload.recorder, payload.reason, payload.related_version))


@router.post("/objections/{objection_id}/review")
def objection_review(objection_id: int, payload: ObjectionReviewPayload) -> dict[str, Any]:
    return _wrap(evidence.review_objection(
        objection_id, payload.reviewer, payload.uphold, payload.note))


# ---------------- 留卷核查 ----------------

@router.post("/retentions")
def retention_request(payload: RetentionPayload) -> dict[str, Any]:
    return _wrap(evidence.request_retention(
        payload.loan_no, payload.reviewer, payload.reason, payload.source_loan_no))


@router.post("/retentions/{retention_id}/lift")
def retention_lift(retention_id: int, payload: RetentionLiftPayload) -> dict[str, Any]:
    return _wrap(evidence.lift_retention(retention_id, payload.reviewer, payload.note))


# ---------------- 结题件 ----------------

@router.post("/deliveries/submit")
def delivery_submit(payload: DeliverySubmitPayload) -> dict[str, Any]:
    return _wrap(evidence.submit_delivery(
        payload.project_id, payload.loan_nos, payload.operator, payload.remark))


@router.post("/deliveries/{delivery_id}/receive")
def delivery_receive(delivery_id: int, payload: IdOperatorPayload) -> dict[str, Any]:
    return _wrap(evidence.receive_delivery(
        delivery_id, payload.receiver or payload.operator))


@router.post("/deliveries/{delivery_id}/approve")
def delivery_approve(delivery_id: int, payload: IdOperatorPayload) -> dict[str, Any]:
    return _wrap(evidence.approve_delivery(delivery_id, payload.operator))


# ---------------- 补正与溯源 ----------------

@router.post("/corrections/issue")
def correction_issue(payload: CorrectionPayload) -> dict[str, Any]:
    return _wrap(evidence.issue_correction(
        payload.delivery_id, payload.observation_id, payload.corrected_position,
        payload.operator, payload.note))


@router.post("/corrections/{correction_id}/sign")
def correction_sign(correction_id: int, payload: IdOperatorPayload) -> dict[str, Any]:
    return _wrap(evidence.sign_correction(
        correction_id, payload.receiver or payload.operator))


@router.get("/trace/{series_id}")
def trace_sample(series_id: str) -> dict[str, Any]:
    """凭留卷记录或补正签收，反查样点实际被哪份成果采用、最终标位在哪。"""
    return _wrap(evidence.trace_adopted_sample(series_id))
