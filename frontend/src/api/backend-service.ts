import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// --- 跨模块联动 API ---

export async function loadCrossDashboard(): Promise<any> {
  const response = await request('/api/cross/dashboard')
  if (!response.ok) throw new Error('跨模块看板读取失败')
  return await response.json()
}

export async function loadRouteObservations(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/observations`)
  if (!response.ok) throw new Error('路线关联观测加载失败')
  return await response.json()
}

export async function loadRouteIllegalClues(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/illegal-clues`)
  if (!response.ok) throw new Error('路线关联线索加载失败')
  return await response.json()
}

export async function loadReportSummary(reportId: number): Promise<any> {
  const response = await request(`/api/cross/report/${reportId}/summary`)
  if (!response.ok) throw new Error('报告汇总加载失败')
  return await response.json()
}

// --- 成果取证台 API ---

import type { EvidenceDesk, EvidenceEnvelope } from '@/data/types'

async function evidencePost<T = any>(path: string, body: Record<string, unknown> = {}): Promise<EvidenceEnvelope<T>> {
  const response = await request(`/api/evidence${path}`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  if (!response.ok) throw new Error('取证接口请求失败')
  return await response.json()
}

export async function loadEvidenceDesk(): Promise<EvidenceEnvelope<EvidenceDesk>> {
  const response = await request('/api/evidence/desk')
  if (!response.ok) throw new Error('成果取证台加载失败')
  return await response.json()
}

export const evidenceApi = {
  applyLoan: (projectId: number, observationId: number, applicant: string, remark?: string) =>
    evidencePost('/loans/apply', { project_id: projectId, observation_id: observationId, applicant, remark }),
  issueLoan: (loanNo: string, issuer = '观测审核员周明') =>
    evidencePost('/loans/issue', { loan_no: loanNo, issuer }),
  renewLoan: (loanNo: string, operator = '项目成员') =>
    evidencePost('/loans/renew', { loan_no: loanNo, operator }),
  rejectLoan: (loanNo: string, reason: string, issuer = '观测审核员周明') =>
    evidencePost('/loans/reject', { loan_no: loanNo, issuer, reason }),
  reviewLoan: (loanNo: string) =>
    request(`/api/evidence/loans/${encodeURIComponent(loanNo)}/review`).then((r) => r.json()),
  registerObjection: (observationId: number, reason: string, recorder = '观测审核员周明') =>
    evidencePost('/objections', { observation_id: observationId, reason, recorder }),
  reviewObjection: (objectionId: number, uphold: boolean, note: string, reviewer = '复核员郑洁') =>
    evidencePost(`/objections/${objectionId}/review`, { uphold, note, reviewer }),
  requestRetention: (loanNo: string, reason: string, reviewer = '复核员郑洁') =>
    evidencePost('/retentions', { loan_no: loanNo, reason, reviewer, source_loan_no: loanNo }),
  liftRetention: (retentionId: number, note: string, reviewer = '复核员郑洁') =>
    evidencePost(`/retentions/${retentionId}/lift`, { note, reviewer }),
  submitDelivery: (projectId: number, loanNos: string[], operator: string, remark?: string) =>
    evidencePost('/deliveries/submit', { project_id: projectId, loan_nos: loanNos, operator, remark }),
  receiveDelivery: (deliveryId: number, receiver: string) =>
    evidencePost(`/deliveries/${deliveryId}/receive`, { receiver }),
  approveDelivery: (deliveryId: number, operator = '审定人李华') =>
    evidencePost(`/deliveries/${deliveryId}/approve`, { operator }),
  issueCorrection: (
    deliveryId: number,
    observationId: number,
    correctedPosition: string,
    note: string,
    operator = '观测审核员周明',
  ) =>
    evidencePost('/corrections/issue', {
      delivery_id: deliveryId,
      observation_id: observationId,
      corrected_position: correctedPosition,
      note,
      operator,
    }),
  signCorrection: (correctionId: number, receiver: string) =>
    evidencePost(`/corrections/${correctionId}/sign`, { receiver }),
  traceSample: (seriesId: string) =>
    request(`/api/evidence/trace/${encodeURIComponent(seriesId)}`).then((r) => r.json()),
}
