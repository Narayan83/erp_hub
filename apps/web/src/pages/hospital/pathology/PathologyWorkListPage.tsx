import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../../api/client'
import { openHospitalReport } from '../billing/report'
import '../billing/hms-master.css'
import { errMsg, fmtMoney, todayIso } from '../shared/hmsShared'

type WorkItem = {
  bill_id: string
  bill_no: string
  bill_date: string
  patient_no?: string | null
  patient_name?: string | null
  order_id?: string | null
  order_status?: string | null
  sample_no?: string | null
  test_count: number
  result_pending: number
  net_amount: number | string
  referring_doctor?: string | null
}

type Result = {
  id: string
  parameter_id?: string | null
  parameter_code?: string | null
  parameter_name?: string | null
  service_id?: string | null
  service_name?: string | null
  panel_name?: string | null
  result_value?: string | null
  unit_name?: string | null
  reference_range_text?: string | null
  is_abnormal: boolean
  status: string
  method?: string | null
  sort_order?: number
  bill_line_sort_order?: number
  panel_group_order?: number
}

type ResultTemplate = { id: string; code: string; name: string; body: string }

type Order = {
  id: string
  bill_id: string
  bill_no?: string | null
  patient_no?: string | null
  patient_name?: string | null
  order_date: string
  sample_no?: string | null
  status: string
  pathologist_name?: string | null
  authorized_at?: string | null
  results: Result[]
}

/** Pathology Work List — /hospital/pathology/work-list + orders/by-bill/{id}[/results|/authorize] */
export function PathologyWorkListPage() {
  const navigate = useNavigate()
  const [date, setDate] = useState(todayIso())
  const [rows, setRows] = useState<WorkItem[]>([])
  const [order, setOrder] = useState<Order | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const [activeBill, setActiveBill] = useState('')
  const [printReadyBillNo, setPrintReadyBillNo] = useState('')
  const [selectedResultId, setSelectedResultId] = useState('')
  const [templates, setTemplates] = useState<ResultTemplate[]>([])
  const [selectedTemplateId, setSelectedTemplateId] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function loadList() {
    setError(null)
    setRows(await api.get<WorkItem[]>('/hospital/pathology/work-list', { bill_date: date || undefined }))
  }

  useEffect(() => {
    void loadList().catch((e) => setError(errMsg(e)))
  }, [date])

  function applyOrder(o: Order) {
    const results = [...(o.results || [])].sort((a, b) =>
      (a.panel_group_order ?? Number.MAX_SAFE_INTEGER) - (b.panel_group_order ?? Number.MAX_SAFE_INTEGER) ||
      (a.bill_line_sort_order ?? Number.MAX_SAFE_INTEGER) - (b.bill_line_sort_order ?? Number.MAX_SAFE_INTEGER) ||
      (a.sort_order ?? Number.MAX_SAFE_INTEGER) - (b.sort_order ?? Number.MAX_SAFE_INTEGER) ||
      a.id.localeCompare(b.id),
    )
    const ordered = { ...o, results }
    setOrder(ordered)
    setSelectedResultId(results[0]?.id || '')
    const v: Record<string, string> = {}
    for (const r of results) v[r.id] = r.result_value ?? ''
    setValues(v)
  }

  async function openBill(billId: string) {
    setError(null)
    setOk(null)
    setPrintReadyBillNo('')
    setActiveBill(billId)
    try {
      applyOrder(await api.get<Order>(`/hospital/pathology/orders/by-bill/${billId}`))
    } catch (e) {
      setOrder(null)
      setError(errMsg(e))
    }
  }

  const activeWorkItem = rows.find((row) => row.bill_id === activeBill)
  const authorized =
    (order?.status || activeWorkItem?.order_status || '').toLowerCase() === 'authorized'
  const selectedResult = order?.results.find((result) => result.id === selectedResultId) || null

  useEffect(() => {
    let active = true
    async function loadTemplates() {
      if (!selectedResult) {
        setTemplates([])
        setSelectedTemplateId('')
        return
      }
      try {
        const found = await api.get<ResultTemplate[]>('/hospital/pathology/result-templates', {
          parameter_id: selectedResult.parameter_id || undefined,
          service_id: selectedResult.service_id || undefined,
        })
        if (!active) return
        setTemplates(found || [])
        setSelectedTemplateId('')
        setError(null)
      } catch (e) {
        if (active) setError(errMsg(e))
      }
    }
    void loadTemplates()
    return () => { active = false }
  }, [selectedResult?.id, selectedResult?.parameter_id, selectedResult?.service_id])

  async function saveResults(): Promise<boolean> {
    if (!order) return false
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      const updated = await api.put<Order>(`/hospital/pathology/orders/by-bill/${order.bill_id}/results`, {
        results: Object.entries(values).map(([id, result_value]) => ({
          id,
          result_value: result_value.trim() || null,
        })),
      })
      applyOrder(updated)
      setPrintReadyBillNo(updated.bill_no || '')
      setOk('Results saved')
      await loadList()
      return true
    } catch (e) {
      setError(errMsg(e))
      return false
    } finally {
      setBusy(false)
    }
  }

  async function authorize() {
    const billId = order?.bill_id || activeBill
    if (!billId) {
      setError('Select a pathology bill first')
      return
    }
    if (!window.confirm('Mark this report ready? Results will be locked.')) return
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      const currentOrder = order || await api.get<Order>(`/hospital/pathology/orders/by-bill/${billId}`)
      const currentValues = order && order.bill_id === billId
        ? values
        : Object.fromEntries(currentOrder.results.map((result) => [result.id, result.result_value ?? '']))
      await api.put<Order>(`/hospital/pathology/orders/by-bill/${billId}/results`, {
        results: currentOrder.results.map((result) => ({
          id: result.id,
          result_value: (currentValues[result.id] ?? '').trim() || null,
        })),
      })
      await api.post<Order>(`/hospital/pathology/orders/by-bill/${billId}/authorize`)
      setOrder(null)
      setSelectedResultId('')
      setOk('Report marked ready')
      await loadList()
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  function applyTemplate() {
    if (!selectedResultId) {
      setError('Select a result row first')
      return
    }
    const template = templates.find((item) => item.id === selectedTemplateId)
    if (!template) {
      setError('Select a result template first')
      return
    }
    setValues((current) => ({ ...current, [selectedResultId]: template.body }))
    setError(null)
  }

  async function showReport(billNo?: string) {
    const billId = order?.bill_id || activeBill
    if (!billNo && !billId) {
      setError('Select a pathology bill first')
      return
    }
    setError(null)
    try {
      const path = billNo
        ? `/hospital/reports/pathology-report/by-no/${encodeURIComponent(billNo)}/html`
        : `/hospital/reports/pathology-report/${billId}/html`
      await openHospitalReport(path)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  return (
    <div className="hms-page hms-pathology-page">
      <h1>Pathology Work List</h1>
      <div className="hint">Pick a bill to enter results, then authorize the report.</div>
      {!order && error && <div className="hms-error">{error}</div>}
      {!order && ok && <div className="hms-ok">{ok}</div>}

      <div className="hms-toolbar">
        <label>Bill Date</label>
        <input className="hms-field" type="date" style={{ width: 160 }} value={date} onChange={(e) => setDate(e.target.value)} />
        <button className="hms-btn" type="button" onClick={() => setDate('')}>All dates</button>
        <button className="hms-btn" type="button" onClick={() => void loadList().catch((e) => setError(errMsg(e)))}>Refresh</button>
      </div>
      <div className="hms-actions" style={{ marginTop: 0, marginBottom: 8 }}>
        <button className="hms-btn hms-btn-primary" type="button" onClick={() => navigate('/pathology_bill')}>New Bill</button>
        <button className="hms-btn" type="button" disabled={!activeBill} onClick={() => activeBill && void openBill(activeBill)}>Enter Results</button>
        <button className="hms-btn" type="button" disabled={!activeBill || authorized} onClick={() => void authorize()}>Mark Report Ready</button>
        <button className="hms-btn" type="button" disabled={!activeBill} onClick={() => void showReport()}>Preview Report</button>
        <button className="hms-btn" type="button" disabled={!activeBill} onClick={() => void showReport()}>Print Report</button>
      </div>

      <div className="hms-table-wrap" style={{ marginBottom: 10, maxHeight: 'calc(100vh - 370px)' }}>
        <table className="hms-table">
          <thead>
            <tr>
              <th>Bill No</th>
              <th>Date</th>
              <th>Patient No</th>
              <th>Patient</th>
              <th>Doctor</th>
              <th>Sample</th>
              <th>Tests</th>
              <th>Pending</th>
              <th>Status</th>
              <th style={{ textAlign: 'right' }}>Net</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.bill_id} className={r.bill_id === activeBill ? 'active' : ''} onClick={() => void openBill(r.bill_id)}>
                <td>{r.bill_no}</td>
                <td>{r.bill_date}</td>
                <td>{r.patient_no}</td>
                <td>{r.patient_name}</td>
                <td>{r.referring_doctor}</td>
                <td>{r.sample_no}</td>
                <td>{r.test_count}</td>
                <td>{r.result_pending}</td>
                <td>{r.order_status || 'pending'}</td>
                <td style={{ textAlign: 'right' }}>{fmtMoney(r.net_amount)}</td>
              </tr>
            ))}
            {!rows.length && (
              <tr style={{ cursor: 'default' }}>
                <td colSpan={10} style={{ color: '#64748b' }}>No bills</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {order && (
        <div className="hms-worklist-modal-backdrop">
          <section className="hms-worklist-modal" role="dialog" aria-modal="true" aria-labelledby="pathology-results-title">
            <header className="hms-worklist-modal-title">
              <strong id="pathology-results-title">Enter Results — {order.bill_no || activeBill} ({order.status})</strong>
              <button
                type="button"
                className="hms-worklist-modal-close"
                aria-label="Close result entry"
                onClick={() => { setOrder(null); setSelectedResultId('') }}
              >
                ×
              </button>
            </header>
            {error && <div className="hms-error">{error}</div>}
            {ok && <div className="hms-ok">{ok}</div>}
            <div className="hms-worklist-order-meta">
              <div><strong>Patient</strong><span>{order.patient_name || '—'}</span></div>
              <div><strong>Sample No</strong><span>{order.sample_no || '—'}</span></div>
              <div><strong>Status</strong><span>{order.status.replace(/_/g, ' ')}</span></div>
            </div>
            <div className="hms-worklist-template-row">
              <label htmlFor="pathology-result-template">Custom Template</label>
              <select
                id="pathology-result-template"
                className="hms-field"
                value={selectedTemplateId}
                disabled={authorized || !templates.length}
                onChange={(e) => setSelectedTemplateId(e.target.value)}
              >
                <option value="">— Select template —</option>
                {templates.map((template) => <option key={template.id} value={template.id}>{template.code} — {template.name}</option>)}
              </select>
              <button className="hms-btn" type="button" disabled={authorized || !selectedTemplateId} onClick={applyTemplate}>
                Apply to Selected Row
              </button>
            </div>
            <div className="hms-worklist-results">
              <table className="hms-table">
                <thead>
                  <tr>
                    <th style={{ width: 40 }} />
                    <th>Test / Parameter</th>
                    <th style={{ width: 190 }}>Result</th>
                    <th>Unit</th>
                    <th>Ref. Range</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {order.results.map((r, index) => {
                    const testName = r.panel_name || r.service_name || ''
                    const resultName = r.parameter_name ? `${testName} — ${r.parameter_name}` : testName
                    return (
                      <tr key={r.id} className={r.id === selectedResultId ? 'active' : ''} onClick={() => setSelectedResultId(r.id)}>
                        <td>{index + 1}</td>
                        <td>{resultName}</td>
                        <td>
                          <input
                            className="hms-field"
                            disabled={authorized}
                            value={values[r.id] ?? ''}
                            style={r.is_abnormal ? { color: '#b91c1c', fontWeight: 700 } : undefined}
                            onChange={(e) => setValues((p) => ({ ...p, [r.id]: e.target.value }))}
                            onClick={(e) => { e.stopPropagation(); setSelectedResultId(r.id) }}
                          />
                        </td>
                        <td>{r.unit_name}</td>
                        <td>{r.reference_range_text}</td>
                        <td>{r.status}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <footer className="hms-worklist-modal-footer">
              <button className="hms-btn hms-btn-primary" type="button" disabled={busy || authorized} onClick={() => void saveResults()}>
                {busy ? 'Saving…' : 'Save'}
              </button>
              {printReadyBillNo && printReadyBillNo === order.bill_no && (
                <button className="hms-btn" type="button" disabled={busy} onClick={() => void showReport(printReadyBillNo)}>
                  Print {printReadyBillNo}
                </button>
              )}
              <button className="hms-btn" type="button" onClick={() => { setOrder(null); setSelectedResultId('') }}>
                Close
              </button>
            </footer>
          </section>
        </div>
      )}
    </div>
  )
}
