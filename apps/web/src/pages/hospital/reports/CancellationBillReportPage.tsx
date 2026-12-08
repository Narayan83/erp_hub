import { useMemo, useState } from 'react'
import { api } from '../../../api/client'
import { ErpDataGrid } from '../../../components/ErpDataGrid'
import '../billing/hms-master.css'
import { fetchReportHtml, openHtmlPreview, todayIso } from './reportFetch'

type Report = { rows?: Array<Record<string, unknown>>; items?: Array<Record<string, unknown>> }

export function CancellationBillReportPage() {
  const [fromDate, setFromDate] = useState(todayIso())
  const [toDate, setToDate] = useState(todayIso())
  const [billType, setBillType] = useState('all')
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const params = { from_date: fromDate, to_date: toDate, bill_type: billType }

  async function run() {
    setBusy(true)
    setError(null)
    try {
      setReport(await api.get<Report>('/hospital/reports/cancellation-bills', params))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  async function printHtml() {
    setBusy(true)
    setError(null)
    try {
      openHtmlPreview(
        await fetchReportHtml('/hospital/reports/cancellation-bills/html', params),
        'Cancellation Bill Report',
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  const rows = report?.rows || report?.items || []
  const cols = rows[0] ? Object.keys(rows[0]) : []
  const columnKey = cols.join('|')
  const columns = useMemo(
    () =>
      cols.map((key) => ({
        key,
        label: key.replaceAll('_', ' '),
        value: (row: Record<string, unknown>) => String(row[key] ?? ''),
        sortValue: (row: Record<string, unknown>) => {
          const value = row[key]
          return typeof value === 'number' ? value : String(value ?? '')
        },
        filterValue: (row: Record<string, unknown>) => String(row[key] ?? ''),
      })),
    [columnKey],
  )

  return (
    <div className="hms-page">
      <h1>Cancellation Bill Details Report</h1>
      {error && <div className="hms-error">{error}</div>}
      <div className="hms-toolbar">
        <label>From</label>
        <input className="hms-field" style={{ width: 140 }} type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <label>To</label>
        <input className="hms-field" style={{ width: 140 }} type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <label>Type</label>
        <select className="hms-field" style={{ width: 140 }} value={billType} onChange={(e) => setBillType(e.target.value)}>
          <option value="all">All</option>
          <option value="opd">OPD</option>
          <option value="ipd">IPD</option>
          <option value="pathology">Pathology</option>
        </select>
        <button className="hms-btn hms-btn-primary" type="button" disabled={busy} onClick={() => void run()}>
          Run
        </button>
        <button className="hms-btn" type="button" disabled={busy} onClick={() => void printHtml()}>
          Print
        </button>
      </div>
      {report &&
        (rows.length ? (
          <ErpDataGrid
            storageKey="hospital-cancellation-bill-report"
            columns={columns}
            rows={rows}
            rowKey={(_, index) => String(index)}
          />
        ) : (
          <p className="hint">No records</p>
        ))}
    </div>
  )
}
