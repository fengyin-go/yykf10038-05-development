"""成果取证台 API 集成测试：从 HTTP 层完整演练题设业务叙事。"""
from __future__ import annotations

from fastapi.testclient import TestClient


PROJECT_A = 1   # 甲项目，进行中
PROJECT_B = 4   # 乙项目，草稿（未获准）
OBS_V1 = 5      # 东岭观测 V1 标位A
OBS_V2 = 6      # 东岭观测 V2 标位B
SERIES = "OBS-DL-01"
SEED_LOAN = "JZ-2026-001"


class TestEvidenceDeskApi:
    def test_desk_endpoint(self, client: TestClient):
        resp = client.get("/api/evidence/desk")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert "borrowed_records" in body["data"]
        assert "objection_review_queue" in body["data"]
        loan_nos = [item["loan_no"] for item in body["data"]["borrowed_records"]]
        assert SEED_LOAN in loan_nos

    def test_evidence_routes_not_swallowed_by_resource_router(self, client: TestClient):
        # 若路由顺序错误，/api/evidence/desk 会被通用 /api/{module} 抢匹配成模块查询
        resp = client.get("/api/evidence/desk")
        assert resp.status_code == 200
        assert resp.json()["ok"] is True


class TestEndToEndScenario:
    """题设主流程：签发→标记存疑→甲结题/乙借阅被拒→复核后续办→归档→补正→溯源。"""

    def test_full_narrative(self, client: TestClient):
        # 0. 取证台初始：甲已领用东岭观测，乙有待签申请
        desk = client.get("/api/evidence/desk").json()["data"]
        assert desk["counters"]["issued_loans"] >= 1
        assert any(c["record_version"] == "V1" for c in desk["borrowed_records"])

        # 1. 给一组新借阅走完整签发：甲申请观测V2，审核员签发
        apply = client.post("/api/evidence/loans/apply", json={
            "project_id": PROJECT_A,
            "observation_id": OBS_V2,
            "applicant": "张明教授团队",
        }).json()
        assert apply["ok"] is True
        new_loan_no = apply["data"]["loan_no"]

        issue = client.post("/api/evidence/loans/issue", json={
            "loan_no": new_loan_no,
            "issuer": "观测审核员周明",
        }).json()
        assert issue["ok"] is True
        assert issue["data"]["snapshot"]["record_version"] == "V2"
        assert "标位B" in issue["data"]["snapshot"]["发现位置"]

        # 2. 切到物种观测，对东岭观测V1执行「标记存疑」
        mark = client.post(f"/api/observation/{OBS_V1}/actions", json={"action": "标记存疑"})
        assert mark.json()["ok"] is True
        obs = client.get(f"/api/observation/{OBS_V1}").json()
        assert obs["evidence_flag"] == "disputed"

        # 3. 乙项目尝试借阅存疑观测：双重不通过（资格未准 + 记录存疑，先撞资格）
        b_apply = client.post("/api/evidence/loans/apply", json={
            "project_id": PROJECT_B,
            "observation_id": OBS_V1,
            "applicant": "孙浩讲师团队",
        }).json()
        assert b_apply["ok"] is False
        assert "未获准" in b_apply["message"]

        # 4. 甲重复借阅同一观测同一版本：只留一张可续办的申请
        dup = client.post("/api/evidence/loans/apply", json={
            "project_id": PROJECT_A,
            "observation_id": OBS_V2,
            "applicant": "张明教授团队",
        }).json()
        assert dup["ok"] is True
        assert dup["data"]["loan_no"] == new_loan_no
        assert "续办" in dup["message"]

        # 5. 审核员登记异议（同一东岭样点两份标位不同的现场说明）
        obj = client.post("/api/evidence/objections", json={
            "observation_id": OBS_V1,
            "recorder": "观测审核员周明",
            "reason": "同一样点出现标位A/标位B两份现场说明，需核对样点图",
        }).json()
        assert obj["ok"] is True
        objection_id = obj["data"]["id"]

        # 6. 凭原借阅号递交暂缓封卷申请
        retention = client.post("/api/evidence/retentions", json={
            "loan_no": SEED_LOAN,
            "reviewer": "复核员郑洁",
            "reason": "同一次结题上核对东岭样点图",
            "source_loan_no": SEED_LOAN,
        }).json()
        assert retention["ok"] is True
        retention_id = retention["data"]["id"]

        # 7. 已签发的原准用联仍可复查当时记录（冻结的是标位A快照）
        review = client.get(f"/api/evidence/loans/{SEED_LOAN}/review").json()
        assert review["ok"] is True
        assert "标位A" in review["data"]["snapshot"]["发现位置"]
        assert review["data"]["current_flag"] == "disputed"

        # 8. 甲项目办理结题：附具异议说明送审
        delivery = client.post("/api/evidence/deliveries/submit", json={
            "project_id": PROJECT_A,
            "loan_nos": [SEED_LOAN, new_loan_no],
            "operator": "张明教授团队",
            "remark": "东岭观测附异议说明交付",
        }).json()
        assert delivery["ok"] is True
        delivery_id = delivery["data"]["id"]
        assert delivery["data"]["has_open_objection"] is True
        versions = {e["record_version"] for e in delivery["data"]["loan_entries"]}
        assert versions == {"V1", "V2"}

        # 9. 乙项目不能拿甲的借阅联办结
        b_finish = client.post("/api/evidence/deliveries/submit", json={
            "project_id": PROJECT_B,
            "loan_nos": [SEED_LOAN],
            "operator": "孙浩讲师团队",
        }).json()
        assert b_finish["ok"] is False

        # 10. 留卷未解除，审定被拦
        blocked = client.post(f"/api/evidence/deliveries/{delivery_id}/approve",
                              json={"operator": "审定人李华"}).json()
        assert blocked["ok"] is False
        assert "留卷" in blocked["message"]

        # 11. 合作单位收件登记 + 复核员复核异议、解除留卷（审定人打开件时两项均已受理）
        recv = client.post(f"/api/evidence/deliveries/{delivery_id}/receive",
                           json={"receiver": "北大科研处收件窗口"}).json()
        assert recv["ok"] is True
        review_obj = client.post(f"/api/evidence/objections/{objection_id}/review", json={
            "reviewer": "复核员郑洁",
            "uphold": True,
            "note": "样点图核对确认标位需更正",
        }).json()
        assert review_obj["data"]["status"] == "异议成立"
        lift = client.post(f"/api/evidence/retentions/{retention_id}/lift", json={
            "reviewer": "复核员郑洁",
            "note": "样点图核对完成",
        }).json()
        assert lift["ok"] is True

        # 12. 审定归档
        approved = client.post(f"/api/evidence/deliveries/{delivery_id}/approve",
                               json={"operator": "审定人李华"}).json()
        assert approved["ok"] is True
        assert approved["data"]["status"] == "已审定归档"
        project_a = client.get("/api/research/1").json()
        assert project_a["status"] == "已结题"

        # 13. 归档后只能另发补正（位置更正），合作单位签收
        correction = client.post("/api/evidence/corrections/issue", json={
            "delivery_id": delivery_id,
            "observation_id": OBS_V1,
            "corrected_position": "东岭实验区东坡样点·标位B（界碑石正西260米）",
            "operator": "观测审核员周明",
            "note": "按复核结论更正东岭样点标位",
        }).json()
        assert correction["ok"] is True
        correction_id = correction["data"]["id"]
        signed = client.post(f"/api/evidence/corrections/{correction_id}/sign",
                             json={"receiver": "北大科研处收件窗口"}).json()
        assert signed["data"]["status"] == "补正已签收"

        # 14. 合作单位从收件登记查验正式成果，复核员凭补正签收反查实际采用样点
        trace = client.get(f"/api/evidence/trace/{SERIES}").json()
        assert trace["ok"] is True
        assert trace["data"]["trace_basis"] == "补正签收"
        assert "标位B" in trace["data"]["actual_position"]
        adoption = trace["data"]["adoptions"][0]
        assert adoption["delivery_status"] == "已审定归档"
        assert adoption["adopted_version"] == "V1"


class TestLoanGuardsApi:
    def test_issue_unknown_loan(self, client: TestClient):
        body = client.post("/api/evidence/loans/issue", json={"loan_no": "NOPE"}).json()
        assert body["ok"] is False

    def test_research_direct_closure_redirects_to_evidence(self, client: TestClient):
        body = client.post("/api/research/1/actions", json={"action": "结题归档"}).json()
        assert body["ok"] is False
        assert "成果取证台" in body["message"]

    def test_new_loan_blocked_when_disputed(self, client: TestClient):
        client.post(f"/api/observation/{OBS_V1}/actions", json={"action": "标记存疑"})
        body = client.post("/api/evidence/loans/apply", json={
            "project_id": PROJECT_A,
            "observation_id": OBS_V1,
            "applicant": "张明教授团队",
        }).json()
        assert body["ok"] is False
        assert "存疑" in body["message"]

    def test_review_confirmed_observation_allows_new_loan(self, client: TestClient):
        client.post(f"/api/observation/{OBS_V1}/actions", json={"action": "标记存疑"})
        client.post(f"/api/observation/{OBS_V1}/actions", json={"action": "复核确认"})
        body = client.post("/api/evidence/loans/apply", json={
            "project_id": PROJECT_A,
            "observation_id": OBS_V1,
            "applicant": "张明教授团队",
        }).json()
        # V1 已有甲的种子借阅联 → 去重返回原联而不是新开
        assert body["ok"] is True
        assert body["data"]["loan_no"] == SEED_LOAN
