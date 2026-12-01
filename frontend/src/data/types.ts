/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type EvidenceEnvelope<T> = {
  ok: boolean
  message: string
  data: T
}

export type BorrowedCard = {
  loan_no: string
  project_name: string
  observation_id: number
  species: string
  record_version: string
  position: string
  status: string
  valid: boolean
  evidence_flag: string
  issued_at: string | null
  renewable: boolean
}

export type ObjectionCard = {
  objection_id: number
  observation_id: number
  series_id: string | null
  species: string
  record_version: string
  position: string
  reason: string
  status: string
  registered_by: string
  registered_at: string
}

export type EvidenceDesk = {
  borrowed_records: BorrowedCard[]
  objection_review_queue: ObjectionCard[]
  retentions: { id: number; loan_no: string; status: string; reason: string; requested_by: string }[]
  deliveries: {
    id: number
    delivery_no: string
    project_name: string
    partner: string
    status: string
    has_open_objection: boolean
    objection_note: string
    loan_count: number
  }[]
  corrections: {
    id: number
    correction_no: string
    delivery_no: string
    status: string
    corrected_position: string
  }[]
  counters: {
    issued_loans: number
    pending_loans: number
    open_objections: number
    open_retentions: number
    archived_deliveries: number
  }
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
