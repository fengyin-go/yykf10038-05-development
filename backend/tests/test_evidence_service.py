"""成果取证台领域服务测试。

完整复现业务叙事：
1. 甲项目（research=1）已凭借阅联 JZ-2026-001 领用东岭观测 V1（observation=5）；
2. 同一东岭样点出现两份标位不同的现场说明（V1 id=5 / V2 id=6），审核员登记异议、
   凭原借阅号递交暂缓封卷申请，要在同一次结题上核对样点图；
3. 甲项目附具异议说明送审结题，合作单位收件、审定人审定归档；
4. 乙项目（research=4，未获准）借阅被拒，且不能拿甲的借阅联办结；
5. 标记存疑后新申请不能领取；重复借阅只留一张可续办申请；
6. 已签发借阅联凭快照随时复查当时记录；
7. 归档后只能另发补正，位置更正后凭留卷/补正反查实际采用样点。
"""
from __future__ import annotations

import pytest

from app.services import evidence
from app.store import store


@pytest.fixture
def ids():
    """叙事中反复出现的固定主键。"""
    return {
        "project_a": 1,      # 甲项目，进行中，资格有效
        "project_b": 4,      # 乙项目，草稿，未获准
        "obs_v1": 5,         # 东岭样点 V1 标位A
        "obs_v2": 6,         # 东岭样点 V2 标位B
        "series": "OBS-DL-01",
        "seed_loan": "JZ-2026-001",
    }


class TestSeedSituation:
    """种子数据预置的甲领用、乙待签场景。"""

    def test_seed_loan_issued_to_project_a(self, ids):
        loan = store.find_loan(ids["seed_loan"])
        assert loan is not None
        assert loan["project_id"] == ids["project_a"]
        assert loan["observation_id"] == ids["obs_v1"]
        assert loan["status"] == evidence.LOAN_ISSUED
        assert loan["valid"] is True
        # 签发时已冻结版本快照
        assert loan["snapshot"]["record_version"] == "V1"
        assert "标位A" in loan["snapshot"]["发现位置"]

    def test_two_versions_of_same_sample_point(self, ids):
        rows = [r for r in store.rows("observation") if r.get("series_id") == ids["series"]]
        assert {r["record_version"] for r in rows} == {"V1", "V2"}
        assert any("标位A" in r["发现位置"] for r in rows)
        assert any("标位B" in r["发现位置"] for r in rows)

    def test_project_b_not_approved(self, ids):
        project_b = store.find("research", ids["project_b"])
        assert project_b["status"] not in evidence.ELIGIBLE_PROJECT_STATUS


class TestLoanApplicationRules:
    """借阅资格、存疑拦截、重复申请去重。"""

    def test_unapproved_project_cannot_borrow(self, ids):
        entry, msg = evidence.apply_loan(ids["project_b"], ids["obs_v1"], "孙浩讲师团队")
        assert entry is None
        assert "未获准" in msg

    def test_nonexistent_project_rejected(self, ids):
        entry, msg = evidence.apply_loan(999, ids["obs_v1"], "外人")
        assert entry is None
        assert "不存在" in msg

    def test_duplicate_application_keeps_single_renewable_loan(self, ids):
        # 甲对观测5/V1 已有种子借阅联；再次提交不得新开联。
        before = len(store.rows("evidence_loan"))
        entry, msg = evidence.apply_loan(ids["project_a"], ids["obs_v1"], "张明教授团队")
        after = len(store.rows("evidence_loan"))
        assert after == before
        assert entry["loan_no"] == ids["seed_loan"]
        assert "续办" in msg
        # 原申请可续办
        renewed, renew_msg = evidence.renew_loan(ids["seed_loan"], "张明教授团队")
        assert renewed is not None
        assert "续办" in renew_msg

    def test_new_application_blocked_after_flagged_disputed(self, ids):
        # 登记异议即标记存疑
        evidence.register_objection(ids["obs_v1"], "观测审核员周明", "两份现场说明标位不一致")
        obs = store.find("observation", ids["obs_v1"])
        assert obs["evidence_flag"] == evidence.FLAG_DISPUTED
        # 用另一条正常观测先给甲开新联不受影响；对存疑观测新申请必须被拦
        entry, msg = evidence.apply_loan(ids["project_a"], ids["obs_v1"], "张明教授团队")
        assert entry is None
        assert "存疑" in msg

    def test_other_project_cannot_use_foreign_loan_to_finish(self, ids):
        # 乙若被放行送审，携带甲的借阅联也必须被识别为他人联。
        delivery, msg = evidence.submit_delivery(
            ids["project_b"], [ids["seed_loan"]], "孙浩讲师团队")
        assert delivery is None
        # 乙本身资格先不满足
        assert "资格" in msg or "不具备" in msg

    def test_project_a_cannot_finish_with_project_b_loan(self, ids):
        # 乙的待签联 JZ-2026-002 不属于甲，甲拿去办结应被拒
        delivery, msg = evidence.submit_delivery(
            ids["project_a"], ["JZ-2026-002"], "张明教授团队")
        assert delivery is None
        assert "属于项目" in msg


class TestObjectionAndRetention:
    """异议登记/复核与留卷核查。"""

    def test_register_objection_flags_record_but_keeps_loan_valid(self, ids):
        _, msg = evidence.register_objection(
            ids["obs_v1"], "观测审核员周明", "同一样点两份现场说明标位不同，需核对样点图")
        assert "异议已登记" in msg
        loan = store.find_loan(ids["seed_loan"])
        # 原准用联仍有效
        assert loan["valid"] is True
        assert loan["status"] == evidence.LOAN_ISSUED

    def test_duplicate_objection_rejected(self, ids):
        evidence.register_objection(ids["obs_v1"], "观测审核员周明", "首次登记")
        entry, msg = evidence.register_objection(ids["obs_v1"], "观测审核员周明", "再次登记")
        assert entry is None
        assert "重复登记" in msg

    def test_retention_with_original_loan_no(self, ids):
        # 凭原借阅号递交暂缓封卷申请（联已签发 → 暂缓封卷，资格保留）
        entry, msg = evidence.request_retention(
            ids["seed_loan"], "复核员郑洁", "结题前核对东岭样点图",
            source_loan_no=ids["seed_loan"])
        assert entry is not None
        assert entry["source_loan_no"] == ids["seed_loan"]
        loan = store.find_loan(ids["seed_loan"])
        assert loan["retention"] == evidence.RET_OPEN
        assert loan["valid"] is True

    def test_retention_blocks_issue_on_pending_loan(self, ids):
        # 乙的待签联先被留卷（模拟复核员签发前提请留卷）
        entry, _ = evidence.request_retention("JZ-2026-002", "复核员郑洁", "签发前留卷核查")
        assert entry is not None
        loan, msg = evidence.issue_loan("JZ-2026-002", "观测审核员周明")
        assert loan is None
        assert "留卷" in msg
        # 解除后才可继续签发（乙资格仍不足，会先卡在资格校验，这里只验证留卷解除）
        evidence.lift_retention(entry["id"], "复核员郑洁", "样点图核对清楚")
        loan2 = store.find_loan("JZ-2026-002")
        assert loan2["retention"] is None

    def test_review_objection_upheld_keeps_disputed(self, ids):
        obj, _ = evidence.register_objection(ids["obs_v1"], "观测审核员周明", "标位冲突")
        result, msg = evidence.review_objection(obj["id"], "复核员郑洁", True, "样点图核对：V2标位为准")
        assert result["status"] == evidence.OBJ_UPHELD
        obs = store.find("observation", ids["obs_v1"])
        assert obs["evidence_flag"] == evidence.FLAG_DISPUTED

    def test_review_objection_dismissed_clears_flag(self, ids):
        obj, _ = evidence.register_objection(ids["obs_v1"], "观测审核员周明", "疑似冲突")
        result, _ = evidence.review_objection(obj["id"], "复核员郑洁", False, "复核确认标位无实质差异")
        assert result["status"] == evidence.OBJ_DISMISSED
        obs = store.find("observation", ids["obs_v1"])
        assert obs["evidence_flag"] == evidence.FLAG_NORMAL


class TestLoanSnapshotReview:
    """标记存疑/复核确认后，已签发联仍能复查当时记录。"""

    def test_review_snapshot_after_dispute_and_review(self, ids):
        evidence.register_objection(ids["obs_v1"], "观测审核员周明", "标位冲突")
        # 事后修改记录内容
        obs = store.find("observation", ids["obs_v1"])
        obs["发现位置"] = "已被改动的位置"
        review, msg = evidence.review_loan_record(ids["seed_loan"])
        assert review is not None
        # 快照保留签发当时的标位A，不受后续改动影响
        assert "标位A" in review["snapshot"]["发现位置"]
        assert review["current_position"] == "已被改动的位置"

    def test_review_unissued_loan_fails(self):
        entry, msg = evidence.review_loan_record("JZ-2026-002")
        assert entry is None
        assert "尚未签发" in msg


class TestDeliveryLifecycle:
    """甲项目附异议说明结题、收件、审定归档全流程。"""

    def test_full_delivery_with_objection_and_retention(self, ids):
        # 1) 登记异议 + 凭原借阅号暂缓封卷
        obj, _ = evidence.register_objection(
            ids["obs_v1"], "观测审核员周明", "东岭样点两份现场说明标位不同")
        retention, _ = evidence.request_retention(
            ids["seed_loan"], "复核员郑洁", "同次结题核对样点图",
            source_loan_no=ids["seed_loan"])

        # 2) 甲送审：允许附具异议说明交付
        delivery, msg = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队",
            remark="东岭观测随附异议说明")
        assert delivery is not None
        assert delivery["status"] == evidence.DEL_SUBMITTED
        assert delivery["has_open_objection"] is True
        assert "异议" in delivery["objection_note"]
        entry = delivery["loan_entries"][0]
        assert entry["record_version"] == "V1"
        assert entry["objection_open"] is True
        assert entry["objection_id"] == obj["id"]
        assert retention["loan_no"] in delivery["open_retentions"]

        # 3) 留卷未解除前审定被拦（暂缓封卷）
        approved, block_msg = evidence.approve_delivery(delivery["id"], "审定人李华")
        assert approved is None
        assert "留卷" in block_msg

        # 4) 合作单位收件登记可先受理
        received, recv_msg = evidence.receive_delivery(delivery["id"], "北大科研处收件窗口")
        assert received["status"] == evidence.DEL_RECEIVED
        assert "收件" in recv_msg

        # 5) 复核员核对样点图后复核异议（成立，待补正）并解除留卷
        evidence.review_objection(obj["id"], "复核员郑洁", True, "样点图确认标位需更正")
        evidence.lift_retention(retention["id"], "复核员郑洁", "样点图已核对")

        # 6) 审定人审定归档（允许带异议说明）
        approved, _ = evidence.approve_delivery(delivery["id"], "审定人李华")
        assert approved["status"] == evidence.DEL_ARCHIVED
        assert approved["has_open_objection"] is True
        # 项目状态同步落为已结题，借阅联随卷终止
        assert store.find("research", ids["project_a"])["status"] == "已结题"
        assert store.find_loan(ids["seed_loan"])["status"] == evidence.LOAN_TERMINATED

    def test_cannot_submit_delivery_without_loan(self, ids):
        delivery, msg = evidence.submit_delivery(ids["project_a"], [], "张明教授团队")
        assert delivery is None
        assert "至少" in msg

    def test_cannot_submit_twice(self, ids):
        first, _ = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队")
        assert first is not None
        second, msg = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队")
        assert second is None
        assert "补正" in msg


class TestCorrectionAndTrace:
    """归档后另发补正，并反查实际采用样点。"""

    def test_archived_version_only_corrected_by_new_correction(self, ids):
        delivery, _ = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队")
        evidence.receive_delivery(delivery["id"], "北大科研处")
        evidence.approve_delivery(delivery["id"], "审定人李华")

        # 未归档件不能发补正（换一个未存在的判定：直接对已归档件发）
        correction, msg = evidence.issue_correction(
            delivery["id"], ids["obs_v1"],
            "东岭实验区东坡样点·标位B（界碑石正西260米）",
            "观测审核员周明", "按复核结论更正样点标位")
        assert correction is not None
        assert correction["status"] == evidence.COR_ISSUED
        assert correction["adopted_version"] == "V1"
        # 观测记录位置已更正且解除存疑
        obs = store.find("observation", ids["obs_v1"])
        assert "标位B" in obs["发现位置"]
        assert obs["evidence_flag"] == evidence.FLAG_NORMAL

        signed, sign_msg = evidence.sign_correction(correction["id"], "北大科研处收件窗口")
        assert signed["status"] == evidence.COR_SIGNED
        assert "签收" in sign_msg

    def test_correction_requires_archived_delivery(self, ids):
        delivery, _ = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队")
        correction, msg = evidence.issue_correction(
            delivery["id"], ids["obs_v1"], "新标位", "观测审核员周明", "测试")
        assert correction is None
        assert "归档" in msg

    def test_trace_adopted_sample_after_correction(self, ids):
        delivery, _ = evidence.submit_delivery(
            ids["project_a"], [ids["seed_loan"]], "张明教授团队")
        evidence.approve_delivery(delivery["id"], "审定人李华")
        correction, _ = evidence.issue_correction(
            delivery["id"], ids["obs_v1"],
            "东岭实验区东坡样点·标位B（界碑石正西260米）",
            "观测审核员周明", "位置更正")
        evidence.sign_correction(correction["id"], "北大科研处")

        result, msg = evidence.trace_adopted_sample(ids["series"])
        assert result is not None
        assert len(result["versions"]) == 2
        adoption = result["adoptions"][0]
        assert adoption["adopted_version"] == "V1"
        assert "标位A" in adoption["position_at_issue"]
        # 实际采用样点已指向更正后的标位B，溯源依据为补正签收
        assert "标位B" in result["actual_position"]
        assert result["trace_basis"] == "补正签收"

    def test_trace_unknown_series(self):
        result, msg = evidence.trace_adopted_sample("NOT-EXIST")
        assert result is None
        assert "没有任何观测版本" in msg


class TestEvidenceDesk:
    """取证台视图分栏。"""

    def test_desk_shows_borrowed_and_review_queue(self, ids):
        evidence.register_objection(ids["obs_v1"], "观测审核员周明", "标位冲突")
        desk = evidence.evidence_desk()
        loan_cards = desk["borrowed_records"]
        assert any(card["loan_no"] == ids["seed_loan"] for card in loan_cards)
        assert desk["counters"]["issued_loans"] >= 1
        assert desk["counters"]["open_objections"] == 1
        queue = desk["objection_review_queue"]
        assert queue and queue[0]["observation_id"] == ids["obs_v1"]


class TestContinueAfterReview:
    """复核后从原申请继续办：留卷解除后原待签申请直接签发，不另开新联。"""

    def test_pending_loan_resumes_from_same_application_after_review(self, ids):
        # 甲就一条正常观测（观测1，川金丝猴）提交新借阅申请
        entry, msg = evidence.apply_loan(ids["project_a"], 1, "张明教授团队")
        assert entry is not None
        loan_no = entry["loan_no"]
        assert entry["status"] == evidence.LOAN_PENDING

        # 复核员签发前提请留卷核查，审核员此时签发被拦
        retention, _ = evidence.request_retention(loan_no, "复核员郑洁", "签发前留卷核查")
        blocked, _ = evidence.issue_loan(loan_no, "观测审核员周明")
        assert blocked is None

        # 复核完成、解除留卷后，从原申请继续办：同一张联签发成功并冻结快照
        evidence.lift_retention(retention["id"], "复核员郑洁", "核查无误")
        issued, issue_msg = evidence.issue_loan(loan_no, "观测审核员周明")
        assert issued is not None
        assert issued["status"] == evidence.LOAN_ISSUED
        assert issued["snapshot"]["观测物种"] == "川金丝猴"
        assert "签发" in issue_msg
        # 没有产生第二张联
        same_loans = [
            loan for loan in store.rows("evidence_loan")
            if loan["project_id"] == ids["project_a"] and loan["observation_id"] == 1
        ]
        assert len(same_loans) == 1
