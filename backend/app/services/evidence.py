"""成果取证领域服务。

围绕科研合作结题归档的取证流程，管理五类证据单据：

1. 证据借阅联（evidence_loan）：项目成员办理观测记录借阅，观测审核员签发；
   签发时冻结当时的记录版本快照，事后标记存疑/复核确认仍可复查当时记录。
2. 异议（evidence_objection）：同一样点出现多版本现场说明时登记，复核员核对样点图。
3. 留卷核查（evidence_retention）：复核员在签发前提请留卷，或凭原借阅号申请暂缓封卷。
4. 结题件（evidence_delivery）：项目凭借阅联送审结题，合作单位收件登记后审定归档；
   结题单必须说明使用的版本以及是否仍有异议。
5. 补正（evidence_correction）：已归档版本只能另发补正，位置更正后凭留卷记录或补正
   签收反查成果实际采用的样点。

规则要点（与业务口径一致）：
- 新申请不能领取被标记存疑的观测记录；
- 未获准的合作项目不能借阅，更不能拿别的项目的借阅联办结；
- 同一项目对同一条观测的同一版本重复提交借阅，只留一张可续办的申请；
- 已签发的原准用联不因异议/复核失效，凭快照始终可复查当时记录；
- 已审定归档的版本不再改动，更正只能另发补正。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

# 观测记录的存疑标记字段：normal 正常 / disputed 已标记存疑
FLAG_NORMAL = "normal"
FLAG_DISPUTED = "disputed"

# 借阅联状态
LOAN_PENDING = "待签发"
LOAN_ISSUED = "已签发"
LOAN_REJECTED = "已拒签"
LOAN_TERMINATED = "已终止"

# 异议状态
OBJ_OPEN = "待复核"
OBJ_UPHELD = "异议成立"
OBJ_DISMISSED = "异议驳回"

# 留卷状态
RET_OPEN = "留卷核查中"
RET_LIFTED = "已解除留卷"

# 结题件状态
DEL_SUBMITTED = "已送审"
DEL_RECEIVED = "合作单位已收件"
DEL_ARCHIVED = "已审定归档"

# 补正状态
COR_ISSUED = "补正已发出"
COR_SIGNED = "补正已签收"

# 可办理结题归档的项目状态
ELIGIBLE_PROJECT_STATUS = {"待跟踪", "进行中"}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _err(message: str) -> tuple[None, str]:
    return None, message


def _ok(message: str, entry: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    return (entry or {}), message


def _get_observation(observation_id: int) -> dict[str, Any] | None:
    return store.find("observation", observation_id)


def _get_project(project_id: int) -> dict[str, Any] | None:
    return store.find("research", project_id)


def _observation_snapshot(obs: dict[str, Any]) -> dict[str, Any]:
    """冻结签发当时的记录版本，后续记录再变更也不影响借阅联复查。"""
    return {
        "观测物种": obs.get("观测物种"),
        "观测数量": obs.get("观测数量"),
        "发现位置": obs.get("发现位置"),
        "生境描述": obs.get("生境描述"),
        "观测时间": obs.get("观测时间"),
        "观测人员": obs.get("观测人员"),
        "series_id": obs.get("series_id"),
        "record_version": obs.get("record_version", "V1"),
        "frozen_at": _now(),
    }


def _loans_for(observation_id: int) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("evidence_loan")
        if row.get("observation_id") == observation_id
    ]


def _active_objection(observation_id: int) -> dict[str, Any] | None:
    for row in store.rows("evidence_objection"):
        if row.get("observation_id") == observation_id and row.get("status") == OBJ_OPEN:
            return row
    return None


def _open_retention_for_loan(loan_no: str) -> dict[str, Any] | None:
    for row in store.rows("evidence_retention"):
        if row.get("loan_no") == loan_no and row.get("status") == RET_OPEN:
            return row
    return None


# --------------------------------------------------------------------------- #
# 证据借阅联
# --------------------------------------------------------------------------- #

def apply_loan(
    project_id: int,
    observation_id: int,
    applicant: str,
    remark: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """项目成员提交证据借阅申请。

    校验：项目存在且具备合作资格、观测存在且未被标记存疑；
    同一项目对同一观测同一版本重复提交时只保留一张可续办申请。
    """
    project = _get_project(project_id)
    if project is None:
        return _err(f"合作项目 {project_id} 不存在，无法办理借阅")
    if project.get("status") not in ELIGIBLE_PROJECT_STATUS:
        return _err(f"项目「{project.get('项目名称')}」未获准合作（当前状态：{project.get('status')}），不能借阅站内资料")

    obs = _get_observation(observation_id)
    if obs is None:
        return _err(f"观测记录 {observation_id} 不存在，无法办理借阅")
    if obs.get("evidence_flag") == FLAG_DISPUTED:
        return _err(
            f"观测记录 {observation_id}（{obs.get('观测物种')}·{obs.get('record_version', 'V1')}）"
            "已被标记存疑，新申请不能领取，请先完成异议复核"
        )

    version = obs.get("record_version", "V1")
    # 同一项目 + 同一条观测 + 同一版本：去重，只留一张可续办的申请。
    for loan in _loans_for(observation_id):
        same_application = (
            loan.get("project_id") == project_id
            and loan.get("record_version") == version
            and loan.get("status") in {LOAN_PENDING, LOAN_ISSUED}
        )
        if same_application:
            return _ok(
                "同一项目对该观测同一版本的借阅申请已存在，重复提交不再另开新联，"
                f"请凭原借阅号 {loan['loan_no']} 续办",
                loan,
            )

    loan_no = f"JZ-{datetime.now().year}-{store.next_id('evidence_loan'):03d}"
    loan = {
        "loan_no": loan_no,
        "project_id": project_id,
        "project_name": project.get("项目名称"),
        "observation_id": observation_id,
        "record_version": version,
        "series_id": obs.get("series_id"),
        "applicant": applicant,
        "status": LOAN_PENDING,
        "renewable": True,
        "created_at": _now(),
        "issued_at": None,
        "issued_by": None,
        "valid": False,
        "snapshot": None,
        "retention": None,
        "remark": remark,
        "history": [
            {"at": _now(), "action": "提交借阅申请", "by": applicant, "remark": remark or ""},
        ],
    }
    store.append("evidence_loan", loan)
    return _ok(f"借阅申请已登记，借阅号 {loan_no}，等待观测审核员签发", loan)


def issue_loan(loan_no: str, issuer: str) -> tuple[dict[str, Any] | None, str]:
    """观测审核员签发证据借阅联，冻结要引用的版本快照。"""
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if loan["status"] != LOAN_PENDING:
        return _err(f"借阅联 {loan_no} 当前状态为「{loan['status']}」，不能签发")

    # 复核员可在签发前提请留卷核查；留卷未解除前不得签发。
    retention = _open_retention_for_loan(loan_no)
    if retention is not None:
        return _err(
            f"借阅联 {loan_no} 已被复核员提请留卷核查（{retention.get('reason')}），"
            "解除留卷前不得签发"
        )

    obs = _get_observation(loan["observation_id"])
    if obs is None:
        return _err("借阅联对应的观测记录已不存在，无法签发")
    if obs.get("evidence_flag") == FLAG_DISPUTED:
        return _err("对应观测记录已被标记存疑，不能签发借阅联，请先完成异议复核")

    project = _get_project(loan["project_id"])
    if project is None or project.get("status") not in ELIGIBLE_PROJECT_STATUS:
        return _err("申请项目已不具备合作资格，不能签发借阅联")

    loan["status"] = LOAN_ISSUED
    loan["valid"] = True
    loan["issued_at"] = _now()
    loan["issued_by"] = issuer
    loan["snapshot"] = _observation_snapshot(obs)
    loan["history"].append({"at": _now(), "action": "签发证据借阅联", "by": issuer})
    return _ok(f"借阅联 {loan_no} 已签发，冻结版本 {loan['record_version']}", loan)


def renew_loan(loan_no: str, operator: str) -> tuple[dict[str, Any] | None, str]:
    """续办已签发或待签发的借阅联（重复申请合并后的那张申请可继续办）。"""
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if loan["status"] not in {LOAN_PENDING, LOAN_ISSUED}:
        return _err(f"借阅联 {loan_no} 状态为「{loan['status']}」，不可续办")
    loan["history"].append({"at": _now(), "action": "续办借阅联", "by": operator})
    return _ok(f"借阅联 {loan_no} 已续办，原准用联继续有效", loan)


def reject_loan(loan_no: str, issuer: str, reason: str) -> tuple[dict[str, Any] | None, str]:
    """拒签待签发的借阅联。"""
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if loan["status"] != LOAN_PENDING:
        return _err(f"借阅联 {loan_no} 当前状态为「{loan['status']}」，不能拒签")
    loan["status"] = LOAN_REJECTED
    loan["valid"] = False
    loan["history"].append({"at": _now(), "action": "拒签借阅联", "by": issuer, "remark": reason})
    return _ok(f"借阅联 {loan_no} 已拒签：{reason}", loan)


def terminate_loan(loan_no: str, operator: str, reason: str) -> tuple[dict[str, Any] | None, str]:
    """终止借阅联（仅已签发联可终止，结题完成后调用）。"""
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if loan["status"] != LOAN_ISSUED:
        return _err(f"借阅联 {loan_no} 状态为「{loan['status']}」，不能终止")
    loan["status"] = LOAN_TERMINATED
    loan["valid"] = False
    loan["history"].append({"at": _now(), "action": "终止借阅联", "by": operator, "remark": reason})
    return _ok(f"借阅联 {loan_no} 已终止", loan)


def review_loan_record(loan_no: str) -> tuple[dict[str, Any] | None, str]:
    """复查借阅联签发当时的记录版本（标记存疑或复核确认后仍可复查）。"""
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if not loan.get("snapshot"):
        return _err(f"借阅联 {loan_no} 尚未签发，没有可复查的版本快照")
    current = _get_observation(loan["observation_id"])
    return _ok(
        f"借阅联 {loan_no} 签发时冻结的 {loan['record_version']} 版本可复查",
        {
            "loan_no": loan_no,
            "issued_at": loan.get("issued_at"),
            "issued_by": loan.get("issued_by"),
            "snapshot": loan["snapshot"],
            "current_flag": (current or {}).get("evidence_flag"),
            "current_position": (current or {}).get("发现位置"),
        },
    )


# --------------------------------------------------------------------------- #
# 异议登记与复核
# --------------------------------------------------------------------------- #

def register_objection(
    observation_id: int,
    recorder: str,
    reason: str,
    related_version: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """观测审核员登记异议：同一样点出现两份标位不同的现场说明。

    登记后该观测即被标记存疑，新借阅申请不得领取；已签发的原准用联仍然有效。
    """
    obs = _get_observation(observation_id)
    if obs is None:
        return _err(f"观测记录 {observation_id} 不存在，无法登记异议")

    if _active_objection(observation_id) is not None:
        return _err(f"观测记录 {observation_id} 已有待复核异议，请勿重复登记")

    objection = {
        "id": store.next_id("evidence_objection"),
        "observation_id": observation_id,
        "series_id": obs.get("series_id"),
        "record_version": related_version or obs.get("record_version", "V1"),
        "position": obs.get("发现位置"),
        "reason": reason,
        "status": OBJ_OPEN,
        "registered_by": recorder,
        "registered_at": _now(),
        "reviewed_by": None,
        "reviewed_at": None,
        "review_note": None,
        "result": None,
    }
    store.append("evidence_objection", objection)
    obs["evidence_flag"] = FLAG_DISPUTED
    obs["abnormal"] = True
    return _ok(
        f"观测记录 {observation_id} 异议已登记并标记存疑，已签发借阅联仍有效，新申请暂停领取",
        objection,
    )


def review_objection(
    objection_id: int,
    reviewer: str,
    uphold: bool,
    note: str,
) -> tuple[dict[str, Any] | None, str]:
    """复核员核对样点图后复核异议。

    成立：维持存疑，等待位置更正补正；驳回：解除存疑标记。
    无论结论如何，已签发借阅联的版本快照都保留可复查。
    """
    objection = store.find("evidence_objection", objection_id)
    if objection is None:
        return _err(f"异议 {objection_id} 不存在")
    if objection["status"] != OBJ_OPEN:
        return _err(f"异议 {objection_id} 已复核，结论为「{objection['status']}」")

    obs = _get_observation(objection["observation_id"])
    objection["status"] = OBJ_UPHELD if uphold else OBJ_DISMISSED
    objection["reviewed_by"] = reviewer
    objection["reviewed_at"] = _now()
    objection["review_note"] = note
    objection["result"] = "样点标位以更正后版本为准" if uphold else "两份说明不构成标位冲突"

    if obs is not None:
        if uphold:
            obs["evidence_flag"] = FLAG_DISPUTED
            obs["abnormal"] = True
        else:
            obs["evidence_flag"] = FLAG_NORMAL
            obs["abnormal"] = False
    return _ok(
        f"异议 {objection_id} 复核完成：{objection['status']}",
        objection,
    )


# --------------------------------------------------------------------------- #
# 留卷核查
# --------------------------------------------------------------------------- #

def request_retention(
    loan_no: str,
    reviewer: str,
    reason: str,
    source_loan_no: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """复核员在签发前提请留卷核查，或凭原借阅号申请暂缓封卷。

    - 待签发联：直接挂留卷，解除前不能签发；
    - 已签发联：登记暂缓封卷，原准用联仍有效，但结题审定前必须处理。
    source_loan_no 用于「以原借阅号递交暂缓封卷申请」的场景。
    """
    loan = store.find_loan(loan_no)
    if loan is None:
        return _err(f"借阅号 {loan_no} 不存在")
    if loan["status"] not in {LOAN_PENDING, LOAN_ISSUED}:
        return _err(f"借阅联 {loan_no} 状态为「{loan['status']}」，不能提请留卷")
    if _open_retention_for_loan(loan_no) is not None:
        return _err(f"借阅联 {loan_no} 已有留卷核查在办，请勿重复提请")

    retention = {
        "id": store.next_id("evidence_retention"),
        "loan_no": loan_no,
        "source_loan_no": source_loan_no or loan_no,
        "project_id": loan["project_id"],
        "observation_id": loan["observation_id"],
        "reason": reason,
        "status": RET_OPEN,
        "requested_by": reviewer,
        "requested_at": _now(),
        "lifted_by": None,
        "lifted_at": None,
        "lift_note": None,
    }
    store.append("evidence_retention", retention)
    loan["retention"] = RET_OPEN
    loan["history"].append({"at": _now(), "action": "提请留卷核查/暂缓封卷", "by": reviewer, "remark": reason})
    stage = "暂缓封卷" if loan["status"] == LOAN_ISSUED else "留卷核查"
    return _ok(f"已受理{stage}申请，借阅联 {loan_no} 原准用资格保留", retention)


def lift_retention(retention_id: int, reviewer: str, note: str) -> tuple[dict[str, Any] | None, str]:
    """解除留卷核查（异议复核完成、样点图核对清楚后）。"""
    retention = store.find("evidence_retention", retention_id)
    if retention is None:
        return _err(f"留卷申请 {retention_id} 不存在")
    if retention["status"] != RET_OPEN:
        return _err("该留卷申请已解除")
    retention["status"] = RET_LIFTED
    retention["lifted_by"] = reviewer
    retention["lifted_at"] = _now()
    retention["lift_note"] = note
    loan = store.find_loan(retention["loan_no"])
    if loan is not None and _open_retention_for_loan(loan["loan_no"]) is None:
        loan["retention"] = None
    return _ok(f"留卷申请 {retention_id} 已解除，借阅联恢复办理", retention)


# --------------------------------------------------------------------------- #
# 结题件：凭借阅联送审、收件登记、审定归档
# --------------------------------------------------------------------------- #

def _find_delivery_by_project(project_id: int) -> dict[str, Any] | None:
    for row in store.rows("evidence_delivery"):
        if row.get("project_id") == project_id:
            return row
    return None


def submit_delivery(
    project_id: int,
    loan_nos: list[str],
    operator: str,
    remark: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """项目从列表页打开成果并送审结题，凭证据借阅联核验项目与办理资格。

    结题单逐联注明使用的版本以及是否仍有异议；允许附具异议说明交付。
    """
    project = _get_project(project_id)
    if project is None:
        return _err(f"合作项目 {project_id} 不存在")
    if project.get("status") not in ELIGIBLE_PROJECT_STATUS:
        return _err(f"项目当前状态「{project.get('status')}」不具备结题办理资格")
    if not loan_nos:
        return _err("结题归档至少须附一张证据借阅联")
    if _find_delivery_by_project(project_id) is not None:
        return _err("该项目已存在结题件，请勿重复送审；更正请走补正流程")

    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for loan_no in loan_nos:
        if loan_no in seen:
            continue
        seen.add(loan_no)
        loan = store.find_loan(loan_no)
        if loan is None:
            return _err(f"借阅联 {loan_no} 不存在，不能用于结题")
        # 未获准的合作项目不能拿别的项目的借阅联办结。
        if loan.get("project_id") != project_id:
            return _err(
                f"借阅联 {loan_no} 属于项目「{loan.get('project_name')}」，"
                "不能借给其他项目办结"
            )
        if loan.get("status") != LOAN_ISSUED or not loan.get("valid"):
            return _err(f"借阅联 {loan_no} 未生效（状态：{loan.get('status')}），不能作为结题证据")
        obs = _get_observation(loan["observation_id"])
        objection = _active_objection(loan["observation_id"])
        entries.append({
            "loan_no": loan_no,
            "observation_id": loan["observation_id"],
            "record_version": loan["record_version"],
            "series_id": loan.get("series_id"),
            "position": (loan.get("snapshot") or {}).get("发现位置"),
            "objection_open": objection is not None,
            "objection_id": objection.get("id") if objection else None,
            "evidence_flag": (obs or {}).get("evidence_flag", FLAG_NORMAL),
        })

    pending_objections = [item for item in entries if item["objection_open"]]
    open_retentions = [
        loan_no for loan_no in seen
        if _open_retention_for_loan(loan_no) is not None
    ]
    delivery_id = store.next_id("evidence_delivery")
    delivery = {
        "id": delivery_id,
        "delivery_no": f"JT-{datetime.now().year}-{delivery_id:03d}",
        "project_id": project_id,
        "project_name": project.get("项目名称"),
        "partner": project.get("合作单位"),
        "status": DEL_SUBMITTED,
        "submitted_by": operator,
        "submitted_at": _now(),
        "received_by": None,
        "received_at": None,
        "approved_by": None,
        "approved_at": None,
        "loan_entries": entries,
        "has_open_objection": bool(pending_objections),
        "objection_note": (
            "本成果附具异议说明交付："
            + "、".join(f"观测{item['observation_id']}（{item['record_version']}）异议待复核"
                       for item in pending_objections)
        ) if pending_objections else "全部采用记录无未决异议",
        "open_retentions": open_retentions,
        "remark": remark,
        "history": [
            {"at": _now(), "action": "项目凭借阅联送审结题", "by": operator, "remark": remark or ""},
        ],
    }
    store.append("evidence_delivery", delivery)
    return _ok(
        f"结题件 {delivery['delivery_no']} 已送审，采用 {len(entries)} 张借阅联，"
        + ("附具异议说明交付" if pending_objections else "无未决异议"),
        delivery,
    )


def receive_delivery(delivery_id: int, receiver: str) -> tuple[dict[str, Any] | None, str]:
    """合作单位收件登记（审定人打开已送审件时该登记已受理）。"""
    delivery = store.find("evidence_delivery", delivery_id)
    if delivery is None:
        return _err(f"结题件 {delivery_id} 不存在")
    if delivery["status"] != DEL_SUBMITTED:
        return _err(f"结题件当前状态为「{delivery['status']}」，不能再登记收件")
    delivery["status"] = DEL_RECEIVED
    delivery["received_by"] = receiver
    delivery["received_at"] = _now()
    delivery["history"].append({"at": _now(), "action": "合作单位收件登记", "by": receiver})
    return _ok(f"结题件 {delivery['delivery_no']} 收件登记已受理", delivery)


def approve_delivery(delivery_id: int, approver: str) -> tuple[dict[str, Any] | None, str]:
    """审定人审定归档：留卷须已解除；允许带异议说明归档。"""
    delivery = store.find("evidence_delivery", delivery_id)
    if delivery is None:
        return _err(f"结题件 {delivery_id} 不存在")
    if delivery["status"] not in {DEL_SUBMITTED, DEL_RECEIVED}:
        return _err(f"结题件已「{delivery['status']}」，不能重复审定")

    blocking: list[str] = []
    for loan_no in delivery.get("open_retentions", []):
        if _open_retention_for_loan(loan_no) is not None:
            blocking.append(loan_no)
    if blocking:
        return _err(
            "借阅联 " + "、".join(blocking) + " 的留卷核查尚未解除，暂缓封卷，不能审定归档"
        )

    delivery["status"] = DEL_ARCHIVED
    delivery["approved_by"] = approver
    delivery["approved_at"] = _now()
    delivery["history"].append({
        "at": _now(),
        "action": "审定归档（异议说明随卷保留）" if delivery["has_open_objection"] else "审定归档",
        "by": approver,
    })

    project = _get_project(delivery["project_id"])
    if project is not None:
        project["status"] = "已结题"
        project["pending"] = False
        project["项目状态"] = "已结题归档"
    for entry in delivery["loan_entries"]:
        loan = store.find_loan(entry["loan_no"])
        if loan is not None and loan["status"] == LOAN_ISSUED:
            loan["status"] = LOAN_TERMINATED
            loan["valid"] = False
            loan["history"].append({"at": _now(), "action": "随结题归档终止借阅联"})
    return _ok(f"结题件 {delivery['delivery_no']} 已审定归档，采用版本与异议情况已写入结题单", delivery)


# --------------------------------------------------------------------------- #
# 补正：已归档版本只能另发补正
# --------------------------------------------------------------------------- #

def issue_correction(
    delivery_id: int,
    observation_id: int,
    corrected_position: str,
    operator: str,
    note: str,
) -> tuple[dict[str, Any] | None, str]:
    """归档后发现样点位置需更正：不动原卷，另发一份补正。"""
    delivery = store.find("evidence_delivery", delivery_id)
    if delivery is None:
        return _err(f"结题件 {delivery_id} 不存在")
    if delivery["status"] != DEL_ARCHIVED:
        return _err("只有已审定归档的成果才能另发补正")
    obs = _get_observation(observation_id)
    if obs is None:
        return _err(f"观测记录 {observation_id} 不存在")

    adopted = next(
        (item for item in delivery["loan_entries"] if item["observation_id"] == observation_id),
        None,
    )
    correction_id = store.next_id("evidence_correction")
    correction = {
        "id": correction_id,
        "correction_no": f"BZ-{datetime.now().year}-{correction_id:03d}",
        "delivery_id": delivery_id,
        "delivery_no": delivery["delivery_no"],
        "project_id": delivery["project_id"],
        "observation_id": observation_id,
        "series_id": obs.get("series_id"),
        "adopted_version": adopted["record_version"] if adopted else obs.get("record_version", "V1"),
        "old_position": adopted["position"] if adopted else obs.get("发现位置"),
        "corrected_position": corrected_position,
        "status": COR_ISSUED,
        "issued_by": operator,
        "issued_at": _now(),
        "signed_by": None,
        "signed_at": None,
        "note": note,
    }
    store.append("evidence_correction", correction)

    # 位置更正后同步更新观测记录并解除存疑（异议复核闭环）。
    obs["发现位置"] = corrected_position
    obs["evidence_flag"] = FLAG_NORMAL
    obs["abnormal"] = False
    obs["备注说明"] = f"位置已更正：{note}"
    delivery["history"].append({"at": _now(), "action": f"另发补正 {correction['correction_no']}", "by": operator})
    return _ok(f"补正 {correction['correction_no']} 已发出，原归档版本不改动", correction)


def sign_correction(correction_id: int, receiver: str) -> tuple[dict[str, Any] | None, str]:
    """合作单位签收补正。"""
    correction = store.find("evidence_correction", correction_id)
    if correction is None:
        return _err(f"补正单 {correction_id} 不存在")
    if correction["status"] != COR_ISSUED:
        return _err("该补正已签收")
    correction["status"] = COR_SIGNED
    correction["signed_by"] = receiver
    correction["signed_at"] = _now()
    return _ok(f"补正 {correction['correction_no']} 已由 {receiver} 签收", correction)


def trace_adopted_sample(series_id: str) -> tuple[dict[str, Any] | None, str]:
    """合作单位/复核员反查某样点实际被成果采用的版本与最终位置。

    可凭留卷记录或补正签收追踪：位置更正后查到的是实际采用样点。
    """
    versions = [
        {
            "observation_id": row.get("id"),
            "version": row.get("record_version", "V1"),
            "position": row.get("发现位置"),
            "flag": row.get("evidence_flag", FLAG_NORMAL),
            "status": row.get("status"),
        }
        for row in store.rows("observation")
        if row.get("series_id") == series_id
    ]
    if not versions:
        return _err(f"样点 {series_id} 没有任何观测版本")

    adoptions: list[dict[str, Any]] = []
    for delivery in store.rows("evidence_delivery"):
        for entry in delivery.get("loan_entries", []):
            if entry.get("series_id") != series_id:
                continue
            corrections = [
                {
                    "correction_no": c.get("correction_no"),
                    "status": c.get("status"),
                    "corrected_position": c.get("corrected_position"),
                    "signed_by": c.get("signed_by"),
                }
                for c in store.rows("evidence_correction")
                if c.get("delivery_id") == delivery["id"]
                and c.get("observation_id") == entry["observation_id"]
            ]
            retentions = [
                {
                    "loan_no": r.get("loan_no"),
                    "status": r.get("status"),
                    "reason": r.get("reason"),
                }
                for r in store.rows("evidence_retention")
                if r.get("loan_no") == entry["loan_no"]
            ]
            adoptions.append({
                "delivery_no": delivery["delivery_no"],
                "project_name": delivery["project_name"],
                "delivery_status": delivery["status"],
                "loan_no": entry["loan_no"],
                "adopted_version": entry["record_version"],
                "position_at_issue": entry["position"],
                "objection_open": entry["objection_open"],
                "corrections": corrections,
                "retentions": retentions,
            })

    latest_correction = None
    for correction in store.rows("evidence_correction"):
        obs = _get_observation(correction["observation_id"])
        if obs is not None and obs.get("series_id") == series_id:
            latest_correction = correction
    actual_position = (
        latest_correction["corrected_position"] if latest_correction else
        (versions[-1]["position"] if versions else None)
    )
    return _ok(
        f"样点 {series_id} 共 {len(versions)} 个版本，被 {len(adoptions)} 份成果采用",
        {
            "series_id": series_id,
            "versions": versions,
            "adoptions": adoptions,
            "actual_position": actual_position,
            "trace_basis": "补正签收" if latest_correction and latest_correction["status"] == COR_SIGNED
            else ("留卷记录" if any(a["retentions"] for a in adoptions) else "结题采用记录"),
        },
    )


# --------------------------------------------------------------------------- #
# 成果取证台视图
# --------------------------------------------------------------------------- #

def evidence_desk() -> dict[str, Any]:
    """取证台：分别展示已领用的记录和仍需复核的异议，并汇总其余单据。"""
    loans = store.rows("evidence_loan")
    objections = store.rows("evidence_objection")
    retentions = store.rows("evidence_retention")
    deliveries = store.rows("evidence_delivery")
    corrections = store.rows("evidence_correction")

    borrowed = []
    for loan in loans:
        obs = _get_observation(loan["observation_id"])
        borrowed.append({
            "loan_no": loan["loan_no"],
            "project_name": loan["project_name"],
            "observation_id": loan["observation_id"],
            "species": (obs or {}).get("观测物种"),
            "record_version": loan["record_version"],
            "position": (loan.get("snapshot") or {}).get("发现位置") or (obs or {}).get("发现位置"),
            "status": loan["status"],
            "valid": loan["valid"],
            "evidence_flag": (obs or {}).get("evidence_flag", FLAG_NORMAL),
            "issued_at": loan.get("issued_at"),
            "renewable": loan.get("renewable"),
        })

    review_queue = []
    for objection in objections:
        obs = _get_observation(objection["observation_id"])
        review_queue.append({
            "objection_id": objection["id"],
            "observation_id": objection["observation_id"],
            "series_id": objection.get("series_id"),
            "species": (obs or {}).get("观测物种"),
            "record_version": objection.get("record_version"),
            "position": objection.get("position"),
            "reason": objection.get("reason"),
            "status": objection["status"],
            "registered_by": objection.get("registered_by"),
            "registered_at": objection.get("registered_at"),
        })

    return {
        "borrowed_records": borrowed,
        "objection_review_queue": review_queue,
        "retentions": [
            {
                "id": item["id"],
                "loan_no": item["loan_no"],
                "status": item["status"],
                "reason": item["reason"],
                "requested_by": item["requested_by"],
            }
            for item in retentions
        ],
        "deliveries": [
            {
                "id": item["id"],
                "delivery_no": item["delivery_no"],
                "project_name": item["project_name"],
                "partner": item["partner"],
                "status": item["status"],
                "has_open_objection": item["has_open_objection"],
                "objection_note": item["objection_note"],
                "loan_count": len(item["loan_entries"]),
            }
            for item in deliveries
        ],
        "corrections": [
            {
                "id": item["id"],
                "correction_no": item["correction_no"],
                "delivery_no": item["delivery_no"],
                "status": item["status"],
                "corrected_position": item["corrected_position"],
            }
            for item in corrections
        ],
        "counters": {
            "issued_loans": sum(1 for loan in loans if loan["status"] == LOAN_ISSUED),
            "pending_loans": sum(1 for loan in loans if loan["status"] == LOAN_PENDING),
            "open_objections": sum(1 for obj in objections if obj["status"] == OBJ_OPEN),
            "open_retentions": sum(1 for ret in retentions if ret["status"] == RET_OPEN),
            "archived_deliveries": sum(1 for d in deliveries if d["status"] == DEL_ARCHIVED),
        },
    }
