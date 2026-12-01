<template>
  <section class="page evidence-desk">
    <header class="page-head">
      <div>
        <h2>成果取证台</h2>
        <p class="page-desc">
          科研合作结题取证：左栏展示已领用的观测记录与借阅联，右栏受理仍需复核的异议；
          留卷核查、结题件与补正按流程在下方办理。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="refresh-desk" type="button" @click="reload">刷新取证台</button>
      </div>
    </header>

    <p v-if="message" class="error-text" data-testid="desk-message">{{ message }}</p>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">已签发借阅联</span>
        <strong class="stat-value">{{ desk.counters.issued_loans }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待签发申请</span>
        <strong class="stat-value">{{ desk.counters.pending_loans }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待复核异议</span>
        <strong class="stat-value">{{ desk.counters.open_objections }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">留卷核查中</span>
        <strong class="stat-value">{{ desk.counters.open_retentions }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已审定归档</span>
        <strong class="stat-value">{{ desk.counters.archived_deliveries }}</strong>
      </article>
    </div>

    <!-- 新借阅申请 -->
    <section class="cross-section">
      <h3>办理证据借阅</h3>
      <form class="filter-bar" @submit.prevent="submitApply">
        <label class="filter-item">
          <span>项目ID</span>
          <input v-model="applyForm.project_id" data-testid="apply-project" type="number" required />
        </label>
        <label class="filter-item">
          <span>观测记录ID</span>
          <input v-model="applyForm.observation_id" data-testid="apply-observation" type="number" required />
        </label>
        <label class="filter-item">
          <span>申请人</span>
          <input v-model="applyForm.applicant" data-testid="apply-applicant" required />
        </label>
        <button class="btn primary" data-testid="apply-submit" type="submit">提交借阅申请</button>
      </form>
    </section>

    <div class="evidence-columns">
      <!-- 已领用记录 -->
      <section class="cross-section">
        <h3>已领用的记录（证据借阅联）</h3>
        <table class="data-table">
          <thead>
            <tr>
              <th>借阅号</th><th>项目</th><th>观测</th><th>版本</th><th>标位</th><th>状态</th><th>存疑</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="card in desk.borrowed_records" :key="card.loan_no" :data-testid="`loan-row-${card.loan_no}`">
              <td>{{ card.loan_no }}</td>
              <td>{{ card.project_name }}</td>
              <td>{{ card.species }}（#{{ card.observation_id }}）</td>
              <td>{{ card.record_version }}</td>
              <td>{{ card.position }}</td>
              <td>{{ card.status }}</td>
              <td>{{ card.evidence_flag === 'disputed' ? '已存疑' : '正常' }}</td>
              <td class="row-actions">
                <button
                  v-if="card.status === '待签发'"
                  class="link"
                  type="button"
                  :data-testid="`issue-${card.loan_no}`"
                  @click="issue(card.loan_no)"
                >签发</button>
                <button
                  v-if="card.renewable && (card.status === '待签发' || card.status === '已签发')"
                  class="link"
                  type="button"
                  :data-testid="`renew-${card.loan_no}`"
                  @click="renew(card.loan_no)"
                >续办</button>
                <button
                  v-if="card.status === '已签发'"
                  class="link"
                  type="button"
                  :data-testid="`review-${card.loan_no}`"
                  @click="reviewLoan(card.loan_no)"
                >复查当时记录</button>
                <button
                  v-if="card.status === '已签发' || card.status === '待签发'"
                  class="link"
                  type="button"
                  :data-testid="`retention-${card.loan_no}`"
                  @click="retention(card.loan_no)"
                >提请留卷</button>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="snapshotReview" class="modal-inline" data-testid="snapshot-review">
          <h4>借阅联 {{ snapshotReview.loan_no }} 签发时冻结版本</h4>
          <p>签发人：{{ snapshotReview.issued_by }} ｜ 签发时间：{{ snapshotReview.issued_at }}</p>
          <table class="data-table">
            <tbody>
              <tr v-for="(value, key) in snapshotReview.snapshot" :key="key">
                <th>{{ key }}</th><td>{{ value }}</td>
              </tr>
            </tbody>
          </table>
          <p>当前记录标记：{{ snapshotReview.current_flag === 'disputed' ? '已存疑（原准用联仍有效）' : '正常' }}</p>
        </div>
      </section>

      <!-- 待复核异议 -->
      <section class="cross-section">
        <h3>仍需复核的异议</h3>
        <table class="data-table">
          <thead>
            <tr><th>异议号</th><th>观测</th><th>版本</th><th>标位</th><th>事由</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in desk.objection_review_queue" :key="item.objection_id"
                :data-testid="`objection-row-${item.objection_id}`">
              <td>#{{ item.objection_id }}</td>
              <td>{{ item.species }}（#{{ item.observation_id }}）</td>
              <td>{{ item.record_version }}</td>
              <td>{{ item.position }}</td>
              <td>{{ item.reason }}</td>
              <td>{{ item.status }}</td>
              <td class="row-actions">
                <button
                  v-if="item.status === '待复核'"
                  class="link"
                  type="button"
                  :data-testid="`uphold-${item.objection_id}`"
                  @click="reviewObjection(item.objection_id, true)"
                >异议成立</button>
                <button
                  v-if="item.status === '待复核'"
                  class="link"
                  type="button"
                  :data-testid="`dismiss-${item.objection_id}`"
                  @click="reviewObjection(item.objection_id, false)"
                >驳回异议</button>
              </td>
            </tr>
            <tr v-if="!desk.objection_review_queue.length">
              <td colspan="7" class="empty-state">暂无异议记录</td>
            </tr>
          </tbody>
        </table>

        <h4>登记新异议</h4>
        <form class="filter-bar" @submit.prevent="submitObjection">
          <label class="filter-item">
            <span>观测记录ID</span>
            <input v-model="objectionForm.observation_id" data-testid="obj-observation" type="number" required />
          </label>
          <label class="filter-item">
            <span>异议事由</span>
            <input v-model="objectionForm.reason" data-testid="obj-reason" required />
          </label>
          <button class="btn primary" data-testid="obj-submit" type="submit">登记异议并标记存疑</button>
        </form>
      </section>
    </div>

    <!-- 留卷核查 -->
    <section class="cross-section">
      <h3>留卷核查 / 暂缓封卷</h3>
      <table class="data-table">
        <thead><tr><th>编号</th><th>借阅号</th><th>状态</th><th>事由</th><th>提请人</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in desk.retentions" :key="item.id" :data-testid="`retention-row-${item.id}`">
            <td>#{{ item.id }}</td>
            <td>{{ item.loan_no }}</td>
            <td>{{ item.status }}</td>
            <td>{{ item.reason }}</td>
            <td>{{ item.requested_by }}</td>
            <td class="row-actions">
              <button
                v-if="item.status === '留卷核查中'"
                class="link"
                type="button"
                :data-testid="`lift-${item.id}`"
                @click="liftRetention(item.id)"
              >解除留卷</button>
            </td>
          </tr>
          <tr v-if="!desk.retentions.length">
            <td colspan="6" class="empty-state">暂无留卷申请</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 结题件 -->
    <section class="cross-section">
      <h3>结题件（凭借阅联核验项目与办理资格）</h3>
      <form class="filter-bar" @submit.prevent="submitDelivery">
        <label class="filter-item">
          <span>项目ID</span>
          <input v-model="deliveryForm.project_id" data-testid="delivery-project" type="number" required />
        </label>
        <label class="filter-item">
          <span>借阅号（逗号分隔）</span>
          <input v-model="deliveryForm.loan_nos" data-testid="delivery-loans" required />
        </label>
        <label class="filter-item">
          <span>经办人</span>
          <input v-model="deliveryForm.operator" data-testid="delivery-operator" required />
        </label>
        <button class="btn primary" data-testid="delivery-submit" type="submit">送审结题</button>
      </form>
      <table class="data-table">
        <thead>
          <tr><th>结题号</th><th>项目</th><th>合作单位</th><th>状态</th><th>借阅联</th><th>异议说明</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in desk.deliveries" :key="item.id" :data-testid="`delivery-row-${item.id}`">
            <td>{{ item.delivery_no }}</td>
            <td>{{ item.project_name }}</td>
            <td>{{ item.partner }}</td>
            <td>{{ item.status }}</td>
            <td>{{ item.loan_count }} 张</td>
            <td>{{ item.objection_note }}</td>
            <td class="row-actions">
              <button
                v-if="item.status === '已送审'"
                class="link"
                type="button"
                :data-testid="`receive-${item.id}`"
                @click="receive(item.id)"
              >合作单位收件</button>
              <button
                v-if="item.status === '已送审' || item.status === '合作单位已收件'"
                class="link"
                type="button"
                :data-testid="`approve-${item.id}`"
                @click="approve(item.id)"
              >审定归档</button>
              <button
                v-if="item.status === '已审定归档'"
                class="link"
                type="button"
                :data-testid="`correct-${item.id}`"
                @click="openCorrection(item.id)"
              >另发补正</button>
            </td>
          </tr>
          <tr v-if="!desk.deliveries.length">
            <td colspan="7" class="empty-state">暂无结题件</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 补正与溯源 -->
    <section class="cross-section">
      <h3>补正签收与样点采用溯源</h3>
      <form v-if="correctionTarget" class="filter-bar" @submit.prevent="submitCorrection">
        <label class="filter-item">
          <span>观测记录ID</span>
          <input v-model="correctionForm.observation_id" data-testid="cor-observation" type="number" required />
        </label>
        <label class="filter-item">
          <span>更正后标位</span>
          <input v-model="correctionForm.corrected_position" data-testid="cor-position" required />
        </label>
        <label class="filter-item">
          <span>更正说明</span>
          <input v-model="correctionForm.note" data-testid="cor-note" required />
        </label>
        <button class="btn primary" data-testid="cor-submit" type="submit">发出补正</button>
        <button class="btn ghost" type="button" @click="correctionTarget = null">取消</button>
      </form>
      <table class="data-table">
        <thead><tr><th>补正号</th><th>结题件</th><th>状态</th><th>更正后标位</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="item in desk.corrections" :key="item.id" :data-testid="`correction-row-${item.id}`">
            <td>{{ item.correction_no }}</td>
            <td>{{ item.delivery_no }}</td>
            <td>{{ item.status }}</td>
            <td>{{ item.corrected_position }}</td>
            <td class="row-actions">
              <button
                v-if="item.status === '补正已发出'"
                class="link"
                type="button"
                :data-testid="`sign-cor-${item.id}`"
                @click="signCorrection(item.id)"
              >签收补正</button>
            </td>
          </tr>
          <tr v-if="!desk.corrections.length">
            <td colspan="5" class="empty-state">暂无补正单</td>
          </tr>
        </tbody>
      </table>
      <form class="filter-bar" @submit.prevent="trace">
        <label class="filter-item">
          <span>样点系列号</span>
          <input v-model="traceSeries" data-testid="trace-series" placeholder="如 OBS-DL-01" required />
        </label>
        <button class="btn" data-testid="trace-submit" type="submit">查验实际采用样点</button>
      </form>
      <div v-if="traceResult" class="modal-inline" data-testid="trace-result">
        <h4>样点 {{ traceResult.series_id }} 采用溯源（依据：{{ traceResult.trace_basis }}）</h4>
        <p>实际采用标位：{{ traceResult.actual_position }}</p>
        <table class="data-table">
          <thead><tr><th>结题件</th><th>项目</th><th>采用版本</th><th>签发时标位</th><th>结题状态</th><th>补正</th></tr></thead>
          <tbody>
            <tr v-for="adopt in traceResult.adoptions" :key="adopt.delivery_no + adopt.loan_no">
              <td>{{ adopt.delivery_no }}</td>
              <td>{{ adopt.project_name }}</td>
              <td>{{ adopt.adopted_version }}</td>
              <td>{{ adopt.position_at_issue }}</td>
              <td>{{ adopt.delivery_status }}</td>
              <td>
                <span v-if="!adopt.corrections.length">—</span>
                <span v-for="c in adopt.corrections" :key="c.correction_no">
                  {{ c.correction_no }}（{{ c.status }}）
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { evidenceApi, loadEvidenceDesk } from '@/api/backend-service'
import type { EvidenceDesk } from '@/data/types'

const emptyDesk: EvidenceDesk = {
  borrowed_records: [],
  objection_review_queue: [],
  retentions: [],
  deliveries: [],
  corrections: [],
  counters: { issued_loans: 0, pending_loans: 0, open_objections: 0, open_retentions: 0, archived_deliveries: 0 },
}

const desk = ref<EvidenceDesk>(emptyDesk)
const message = ref('')
const snapshotReview = ref<Record<string, any> | null>(null)
const traceResult = ref<Record<string, any> | null>(null)
const traceSeries = ref('OBS-DL-01')
const correctionTarget = ref<number | null>(null)

const applyForm = reactive({ project_id: 1, observation_id: 5, applicant: '张明教授团队' })
const objectionForm = reactive({ observation_id: 5, reason: '同一样点两份现场说明标位不同，需核对样点图' })
const deliveryForm = reactive({ project_id: 1, loan_nos: 'JZ-2026-001', operator: '张明教授团队' })
const correctionForm = reactive({ observation_id: 5, corrected_position: '', note: '按复核结论更正样点标位' })

function flash(text: string) {
  message.value = text
}

async function run(action: () => Promise<{ ok: boolean; message: string }>, successText?: string) {
  try {
    const result = await action()
    flash(result.ok ? (successText ?? result.message) : result.message)
    if (result.ok) await reload()
    return result
  } catch (error) {
    flash(error instanceof Error ? error.message : '操作失败')
    return { ok: false, message: message.value }
  }
}

async function reload() {
  try {
    const body = await loadEvidenceDesk()
    if (body.ok) desk.value = body.data
  } catch (error) {
    flash(error instanceof Error ? error.message : '取证台加载失败')
  }
}

async function submitApply() {
  await run(() => evidenceApi.applyLoan(
    Number(applyForm.project_id), Number(applyForm.observation_id), applyForm.applicant))
}

async function issue(loanNo: string) {
  await run(() => evidenceApi.issueLoan(loanNo))
}

async function renew(loanNo: string) {
  await run(() => evidenceApi.renewLoan(loanNo))
}

async function reviewLoan(loanNo: string) {
  const result = await run(() => evidenceApi.reviewLoan(loanNo))
  if (result.ok) snapshotReview.value = (result as any).data
}

async function retention(loanNo: string) {
  await run(() => evidenceApi.requestRetention(loanNo, '结题前核对样点图'))
}

async function liftRetention(id: number) {
  await run(() => evidenceApi.liftRetention(id, '样点图核对完成'))
}

async function submitObjection() {
  await run(() => evidenceApi.registerObjection(Number(objectionForm.observation_id), objectionForm.reason))
}

async function reviewObjection(id: number, uphold: boolean) {
  await run(() => evidenceApi.reviewObjection(
    id, uphold, uphold ? '样点图核对：标位需更正' : '复核确认无实质冲突'))
}

async function submitDelivery() {
  const loanNos = deliveryForm.loan_nos.split(',').map((s) => s.trim()).filter(Boolean)
  await run(() => evidenceApi.submitDelivery(
    Number(deliveryForm.project_id), loanNos, deliveryForm.operator))
}

async function receive(id: number) {
  await run(() => evidenceApi.receiveDelivery(id, '合作单位收件窗口'))
}

async function approve(id: number) {
  await run(() => evidenceApi.approveDelivery(id))
}

function openCorrection(deliveryId: number) {
  correctionTarget.value = deliveryId
}

async function submitCorrection() {
  if (correctionTarget.value === null) return
  const ok = await run(() => evidenceApi.issueCorrection(
    correctionTarget.value as number,
    Number(correctionForm.observation_id),
    correctionForm.corrected_position,
    correctionForm.note,
  ))
  if (ok.ok) correctionTarget.value = null
}

async function signCorrection(id: number) {
  await run(() => evidenceApi.signCorrection(id, '合作单位收件窗口'))
}

async function trace() {
  const result = await run(() => evidenceApi.traceSample(traceSeries.value))
  if (result.ok) traceResult.value = (result as any).data
}

onMounted(reload)
</script>

<style scoped>
.evidence-columns {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr);
  gap: 16px;
}

.modal-inline {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--border-color, #d8dee6);
  border-radius: 8px;
  background: #f7f9fc;
}

@media (max-width: 1100px) {
  .evidence-columns {
    grid-template-columns: 1fr;
  }
}
</style>
