import { FormEvent, useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client'
import { openHospitalReport } from './billing/report'
import type { Page, Patient, PayMode } from './billing/types'
import './billing/hms-master.css'
import './PatientAdvancePage.css'

type Advance = {
  id: string
  voucher_no: string
  voucher_date: string
  patient_no?: string | null
  patient_name?: string | null
  amount: number | string
  payment_mode_name?: string | null
  narration?: string | null
}

type PagedAdvances = {
  items: Advance[]
  total: number
  page: number
  page_size: number
  pages: number
}

type DepositBalance = { balance: number | string }

const PAGE_SIZE = 25
const formatAmount = (value: number | string) =>
  Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function PatientAdvancePage() {
  const [patientNo, setPatientNo] = useState('')
  const [patient, setPatient] = useState<Patient | null>(null)
  const [nameSearch, setNameSearch] = useState('')
  const [patientMatches, setPatientMatches] = useState<Patient[]>([])
  const [balance, setBalance] = useState<number | null>(null)
  const [modes, setModes] = useState<PayMode[]>([])
  const [paymentModeId, setPaymentModeId] = useState('')
  const [voucherDate, setVoucherDate] = useState(new Date().toISOString().slice(0, 10))
  const [amount, setAmount] = useState('')
  const [narration, setNarration] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [rows, setRows] = useState<Advance[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [hasLoaded, setHasLoaded] = useState(false)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    api.get<PayMode[]>('/hospital/payment-modes')
      .then((list) => {
        setModes(list)
        setPaymentModeId(list.find((mode) => mode.is_cash)?.id || list[0]?.id || '')
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Failed to load payment modes'))
  }, [])

  const refreshBalance = useCallback(async (patientNoValue: string) => {
    const data = await api.get<DepositBalance>('/hospital/cashbook/patient-deposit', {
      patient_no: patientNoValue,
    })
    setBalance(Number(data.balance || 0))
  }, [])

  const selectPatient = useCallback(async (selected: Patient) => {
    setPatient(selected)
    setPatientNo(selected.patient_no)
    setPatientMatches([])
    setError('')
    setBalance(null)
    try {
      await refreshBalance(selected.patient_no)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load patient advance balance')
    }
  }, [refreshBalance])

  async function findPatientById(e?: FormEvent) {
    e?.preventDefault()
    const query = patientNo.trim()
    if (!query) {
      setPatient(null)
      setBalance(null)
      setError('Enter a patient ID to find one patient, or leave it blank to load all records.')
      return
    }
    setError('')
    try {
      const result = await api.get<Page<Patient>>('/hospital/patients/search', {
        patient_no: query,
        page: 1,
        page_size: 10,
        active_only: true,
      })
      const match = result.items.find((item) => item.patient_no.toLowerCase() === query.toLowerCase())
      if (!match) {
        setPatient(null)
        setBalance(null)
        setError('Patient not found.')
        return
      }
      await selectPatient(match)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Patient search failed')
    }
  }

  async function searchPatients(e: FormEvent) {
    e.preventDefault()
    const query = nameSearch.trim()
    if (!query) {
      setPatientMatches([])
      setError('Enter a patient name to search.')
      return
    }
    setError('')
    try {
      const result = await api.get<Page<Patient>>('/hospital/patients', {
        search: query,
        page: 1,
        page_size: 8,
      })
      setPatientMatches(result.items)
      if (!result.items.length) setError('No matching patients found.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Patient search failed')
    }
  }

  async function loadAdvances(nextPage = 1) {
    if (fromDate && toDate && fromDate > toDate) {
      setError('From date must be on or before To date.')
      return
    }
    setLoading(true)
    setError('')
    setNotice('')
    try {
      let resolvedPatient = patient
      if (patientNo.trim() && patient?.patient_no.toLowerCase() !== patientNo.trim().toLowerCase()) {
        const result = await api.get<Page<Patient>>('/hospital/patients/search', {
          patient_no: patientNo.trim(),
          page: 1,
          page_size: 10,
          active_only: true,
        })
        resolvedPatient =
          result.items.find((item) => item.patient_no.toLowerCase() === patientNo.trim().toLowerCase())
          || null
        if (!resolvedPatient) throw new Error('Patient not found.')
        setPatient(resolvedPatient)
      }
      const data = await api.get<PagedAdvances>('/hospital/cashbook/advances', {
        patient_id: resolvedPatient?.id,
        patient_no: patientNo.trim() || undefined,
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        page: nextPage,
        page_size: PAGE_SIZE,
      })
      setRows(data.items)
      setTotal(data.total)
      setPage(data.page)
      setHasLoaded(true)
      if (resolvedPatient) await refreshBalance(resolvedPatient.patient_no)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : 'Failed to load advances')
    } finally {
      setLoading(false)
    }
  }

  async function saveAdvance() {
    if (!patient) {
      setError('Find a patient by ID or search by name before collecting an advance.')
      return
    }
    const parsedAmount = Number(amount.replace(/,/g, ''))
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setError('Enter a valid advance amount.')
      return
    }
    if (!paymentModeId) {
      setError('Select a payment mode.')
      return
    }
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const result = await api.post<Advance & { patient_id: string }>('/hospital/cashbook/advance', {
        patient_id: patient.id,
        voucher_date: voucherDate,
        payment_mode_id: paymentModeId,
        amount: String(parsedAmount),
        narration: narration.trim() || null,
      })
      setAmount('')
      setNarration('')
      setNotice(`Advance saved · Receipt ${result.voucher_no}`)
      await refreshBalance(patient.patient_no)
      await loadAdvances(1)
      await openHospitalReport(`/hospital/reports/advance/${result.id}/html`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save advance')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="hms-page patient-advance-page">
      <header className="patient-advance-header">
        <div>
          <h1>Patient Advance</h1>
          <p>Collect and track patient deposits. Balances are available for OPD bills and IPD discharge settlement.</p>
        </div>
        {balance !== null && patient && (
          <div className="patient-advance-balance">
            <span>Available advance</span>
            <strong>{formatAmount(balance)}</strong>
          </div>
        )}
      </header>

      {error && <div className="hms-error">{error}</div>}
      {notice && <div className="hms-ok">{notice}</div>}

      <section className="patient-advance-card">
        <h2>Patient</h2>
        <div className="patient-advance-patient-grid">
          <form onSubmit={(e) => void findPatientById(e)}>
            <label htmlFor="advance-patient-id">Patient ID</label>
            <div className="patient-advance-inline">
              <input
                id="advance-patient-id"
                className="hms-field"
                value={patientNo}
                onChange={(e) => {
                  setPatientNo(e.target.value)
                  if (patient?.patient_no.toLowerCase() !== e.target.value.trim().toLowerCase()) {
                    setPatient(null)
                    setBalance(null)
                  }
                }}
                placeholder="Enter patient ID"
              />
              <button className="hms-btn" type="submit">Find ID</button>
            </div>
          </form>
          <form onSubmit={(e) => void searchPatients(e)}>
            <label htmlFor="advance-patient-name">Search patient name</label>
            <div className="patient-advance-inline">
              <input
                id="advance-patient-name"
                className="hms-field"
                value={nameSearch}
                onChange={(e) => setNameSearch(e.target.value)}
                placeholder="Type a patient name"
              />
              <button className="hms-btn" type="submit">Search</button>
            </div>
          </form>
        </div>
        {patient && (
          <div className="patient-advance-selected">
            <span><b>{patient.patient_no}</b> · {patient.full_name}</span>
            <span>Advance balance: <b>{balance === null ? '—' : formatAmount(balance)}</b></span>
          </div>
        )}
        {patientMatches.length > 0 && (
          <div className="patient-advance-matches" role="list">
            {patientMatches.map((match) => (
              <button key={match.id} type="button" onClick={() => void selectPatient(match)}>
                <b>{match.patient_no}</b><span>{match.full_name}</span>
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="patient-advance-card">
        <h2>Collect advance</h2>
        <div className="patient-advance-collect-grid">
          <label>
            <span>Date</span>
            <input className="hms-field" type="date" value={voucherDate} onChange={(e) => setVoucherDate(e.target.value)} />
          </label>
          <label>
            <span>Payment mode</span>
            <select className="hms-field" value={paymentModeId} onChange={(e) => setPaymentModeId(e.target.value)}>
              <option value="">Select payment mode</option>
              {modes.map((mode) => <option key={mode.id} value={mode.id}>{mode.code} — {mode.name}</option>)}
            </select>
          </label>
          <label>
            <span>Amount</span>
            <input className="hms-field" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="0.00" />
          </label>
          <label>
            <span>Narration</span>
            <input className="hms-field" value={narration} onChange={(e) => setNarration(e.target.value)} placeholder="Optional" />
          </label>
          <button className="hms-btn hms-btn-primary" type="button" disabled={saving} onClick={() => void saveAdvance()}>
            {saving ? 'Saving…' : 'Save & print receipt'}
          </button>
        </div>
      </section>

      <section className="patient-advance-card">
        <div className="patient-advance-list-heading">
          <h2>Advance receipts</h2>
          <span>{hasLoaded ? `${total} record${total === 1 ? '' : 's'}` : 'Not loaded'}</span>
        </div>
        <div className="patient-advance-filter-grid">
          <label>
            <span>From date</span>
            <input className="hms-field" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
          </label>
          <label>
            <span>To date</span>
            <input className="hms-field" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
          </label>
          <button className="hms-btn hms-btn-primary" type="button" disabled={loading} onClick={() => void loadAdvances(1)}>
            {loading ? 'Loading…' : 'Load advances'}
          </button>
          <small>Leave Patient ID blank to search all advances. Results load only when requested.</small>
        </div>
        <div className="hms-table-wrap patient-advance-table-wrap">
          <table className="hms-table">
            <thead>
              <tr>
                <th>Receipt No.</th><th>Date</th><th>Patient ID</th><th>Patient name</th>
                <th>Payment mode</th><th className="text-end">Amount</th><th>Narration</th><th />
              </tr>
            </thead>
            <tbody>
              {rows.length ? rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.voucher_no}</td>
                  <td>{row.voucher_date}</td>
                  <td>{row.patient_no}</td>
                  <td>{row.patient_name}</td>
                  <td>{row.payment_mode_name}</td>
                  <td className="text-end">{formatAmount(row.amount)}</td>
                  <td>{row.narration}</td>
                  <td>
                    <button className="hms-btn patient-advance-receipt-btn" type="button" onClick={() => void openHospitalReport(`/hospital/reports/advance/${row.id}/html`)}>
                      Receipt
                    </button>
                  </td>
                </tr>
              )) : (
                <tr>
                  <td colSpan={8} className="patient-advance-empty">
                    {hasLoaded ? 'No advance receipts match these filters.' : 'Choose filters and click Load advances.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        {hasLoaded && (
          <div className="patient-advance-pagination">
            <button className="hms-btn" type="button" disabled={loading || page <= 1} onClick={() => void loadAdvances(page - 1)}>Previous</button>
            <span>Page {page} of {Math.max(1, Math.ceil(total / PAGE_SIZE))} · {total} total</span>
            <button className="hms-btn" type="button" disabled={loading || page >= Math.ceil(total / PAGE_SIZE)} onClick={() => void loadAdvances(page + 1)}>Next</button>
          </div>
        )}
      </section>
    </div>
  )
}
