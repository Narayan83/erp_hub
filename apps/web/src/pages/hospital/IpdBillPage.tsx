import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import { IpdBillSummary, money } from './billing/types'

/** Menu "IPD Bill List" — saved discharge bills, with edit and delete on each row. */
export function IpdBillPage() {
  const navigate = useNavigate()
  const [rows, setRows] = useState<IpdBillSummary[]>([])
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  async function load() {
    setRows(await api.get<IpdBillSummary[]>('/hospital/ipd-discharge'))
  }

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  function editBill(id: string) {
    navigate(`/in_patient_discharge?bill_id=${encodeURIComponent(id)}`)
  }

  async function deleteBill(row: IpdBillSummary) {
    const reason = window.prompt(`Delete bill ${row.bill_no}? Enter a reason.`, 'Deleted from IPD Bill List')
    if (!reason || !reason.trim()) return
    setError(null)
    setBusyId(row.id)
    try {
      await api.post(`/hospital/ipd-discharge/${row.id}/cancel`, { reason: reason.trim() })
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="erp-card">
      <div className="d-flex justify-content-between align-items-center mb-3">
        <h1 className="h4 mb-0">IPD Bill List</h1>
        <button className="btn btn-sm btn-outline-secondary" type="button" onClick={() => navigate('/in_patient_discharge')}>
          New IPD Bill
        </button>
      </div>
      {error && <div className="alert alert-danger py-2">{error}</div>}
      <table className="table table-sm table-hover">
        <thead>
          <tr>
            <th>Bill No</th>
            <th>Date</th>
            <th>Patient</th>
            <th>Admission</th>
            <th>Ward</th>
            <th className="text-end">Net</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.bill_no}</td>
              <td>{String(r.bill_date).slice(0, 10)}</td>
              <td>
                {r.patient_no} {r.patient_name}
              </td>
              <td>{r.admission_no}</td>
              <td>{r.ward_name}</td>
              <td className="text-end">{money(r.net_amount).toFixed(2)}</td>
              <td className="text-end">
                <button className="btn btn-sm btn-erp me-1" type="button" onClick={() => editBill(r.id)}>
                  Edit
                </button>
                <button
                  className="btn btn-sm btn-outline-danger"
                  type="button"
                  disabled={busyId === r.id}
                  onClick={() => void deleteBill(r)}
                >
                  Delete
                </button>
              </td>
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={7} className="text-muted">
                No IPD bills
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}
