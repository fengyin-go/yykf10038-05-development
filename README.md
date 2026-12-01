# 生态巡护协同台

保护站、巡护员和管理局协同记录巡护路线、上报动植物观测、跟踪违法线索、评估栖息地变化并进行年度统计归档。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/EvidenceDesk.vue       成果取证台（借阅联/异议/留卷/结题/补正）
│   ├── src/data/modules.ts              业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/evidence.py  成果取证台专用接口（/api/evidence/*）
│   ├── app/services/evidence.py 取证领域逻辑（借阅联、异议、留卷、结题件、补正）
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 巡护路线 | `patrol_route` | 路线 | 路线名称、覆盖区域、路线长度 |
| 物种观测 | `observation` | 观测记录 | 观测物种、观测数量、发现位置 |
| 违法线索 | `illegal_clue` | 线索 | 线索编号、违法类型、发现地点 |
| 栖息地评估 | `habitat` | 评估记录 | 评估区域、植被覆盖率、水源情况 |
| 红外相机 | `camera_trap` | 相机 | 相机编号、安装位置、安装日期 |
| 样本采集 | `sample` | 样本 | 样本编号、样本类型、采集地点 |
| 突发事件 | `incident` | 事件 | 事件类型、发生地点、发生时间 |
| 社区共管 | `community` | 共管记录 | 社区名称、共管区域、共管事项 |
| 装备管理 | `equipment` | 装备 | 装备名称、型号规格、配备人员 |
| 培训管理 | `training` | 培训记录 | 培训主题、培训对象、培训日期 |
| 气象记录 | `meteorology` | 气象数据 | 记录站点、气温、降水量 |
| 防火监测 | `fire_prevention` | 监测记录 | 监测区域、监测方式、火险等级 |
| 访客管理 | `tourism` | 访客 | 访客姓名、到访日期、到访区域 |
| 科研合作 | `research` | 合作项目 | 项目名称、合作单位、研究方向 |
| 种质保存 | `seed_bank` | 保存记录 | 物种名称、采集地点、采集数量 |
| 资金使用 | `funding` | 资金单 | 资金编号、资金来源、拨付金额 |
| 年度报告 | `report` | 报告 | 报告年份、报告类型、报告内容 |
| 志愿者管理 | `volunteer` | 志愿者 | 姓名、专业背景、服务领域 |
| 疫病监测 | `disease` | 监测记录 | 监测物种、疑似症状、样本送检 |
| 植被恢复 | `restoration` | 恢复记录 | 恢复区域、恢复面积、种植物种 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个业务模块的领域逻辑位于 `backend/app/services/`。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 成果取证台

科研合作结题归档的取证视图（导航「成果取证台」，路由 `/evidence`，接口前缀 `/api/evidence`），
分两栏展示**已领用的记录**（证据借阅联）和**仍需复核的异议**，并串联留卷核查、结题件与补正：

| 单据 | 关键流程 | 规则 |
| --- | --- | --- |
| 证据借阅联 `evidence_loan` | 申请 → 观测审核员签发（冻结当时版本快照）→ 续办/拒签 | 新申请不能领取被标记存疑的观测；未获准合作项目不能借阅；同一项目对同一观测同一版本重复借阅只留一张可续办申请；已签发联始终可凭快照复查当时记录 |
| 异议 `evidence_objection` | 审核员登记（观测随即标记存疑）→ 复核员核对样点图 | 允许附具异议说明交付结题；已签发的原准用联不因异议失效 |
| 留卷核查 `evidence_retention` | 复核员签发前提请留卷，或凭原借阅号申请暂缓封卷 | 留卷未解除不得签发/审定归档；原准用资格保留 |
| 结题件 `evidence_delivery` | 项目凭借阅联送审 → 合作单位收件登记 → 审定人审定归档 | 核验项目与当前可办理资格；不能拿别的项目的借阅联办结；结题单逐联注明使用版本及是否仍有异议 |
| 补正 `evidence_correction` | 已归档版本只能另发补正 → 合作单位签收 | 位置更正后凭留卷记录或补正签收，反查成果实际采用的样点（`/api/evidence/trace/{series_id}`） |

- 科研合作模块的「结题归档」动作已改为引导至取证台办理，状态由取证流程在审定归档时落定。
- 物种观测的「标记存疑 / 复核确认」会同步取证标记 `evidence_flag`，观测按 `series_id` + `record_version` 管理同一样点的多个版本。
