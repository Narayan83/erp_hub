import { useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { listAll } from '../billing/paged'
import { errMsg, todayIso } from '../shared/hmsShared'
import { PatientRecordsViewer } from './PatientRecordsViewer'
import { WritingPad } from './WritingPad'

type Doctor = { id: string; doctor_code?: string; full_name?: string }
type DeskPatient = {
  row_id: string
  visit_date: string
  reference_no: string
  bill_no?: string | null
  source: string
  patient_id?: string | null
  patient_no?: string | null
  patient_name: string
  age?: string | null
  gender?: string | null
  record_count: number
  doctor_name?: string | null
  opd_bill_id?: string | null
  single_service_bill_id?: string | null
}
type DeskResponse = {
  is_doctor: boolean
  doctor_id?: string | null
  doctor_name?: string | null
  patients: DeskPatient[]
}

export function DoctorDeskPage() {
  const [doctors, setDoctors] = useState<Doctor[]>([])
  const [isDoctor, setIsDoctor] = useState(false)
  const [doctorId, setDoctorId] = useState('')
  const [dateFrom, setDateFrom] = useState(todayIso())
  const [dateTo, setDateTo] = useState(todayIso())
  const [session, setSession] = useState('')
  const [query, setQuery] = useState('')
  const [rows, setRows] = useState<DeskPatient[]>([])
  const [selected, setSelected] = useState<DeskPatient | null>(null)
  const [tab, setTab] = useState<'pad' | 'history'>('pad')
  const [historyKey, setHistoryKey] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void listAll<Doctor>('/hospital/doctors')
      .then(setDoctors)
      .catch(() => setDoctors([]))
  }, [])

  async function load() {
    setBusy(true)
    setError(null)
    try {
      const data = await api.get<DeskResponse>('/hospital/doctor-desk/patients', {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        token_session: session || undefined,
        doctor_id: doctorId || undefined,
        q: query.trim() || undefined,
      })
      setIsDoctor(Boolean(data.is_doctor))
      setRows(data.patients || [])
      if (data.is_doctor && data.doctor_id) setDoctorId(data.doctor_id)
    } catch (reason) {
      setRows([])
      setError(errMsg(reason))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (selected) {
    const canWrite = Boolean(selected.patient_id)
    return (
      <div className="hms-page">
        <div className="hms-toolbar">
          <button className="hms-btn" type="button" onClick={() => setSelected(null)}>
            Back to list
          </button>
          <strong>
            {selected.patient_no || '—'} — {selected.patient_name}
          </strong>
          <span>
            {selected.visit_date} · {selected.source} · {selected.reference_no}
            {selected.doctor_name ? ` · ${selected.doctor_name}` : ''}
          </span>
          <button className={`hms-btn ${tab === 'pad' ? 'hms-btn-primary' : ''}`} type="button" onClick={() => setTab('pad')}>
            Writing Pad
          </button>
          <button
            className={`hms-btn ${tab === 'history' ? 'hms-btn-primary' : ''}`}
            type="button"
            onClick={() => setTab('history')}
          >
            History
          </button>
        </div>
        {tab === 'pad' && selected.patient_id && (
          <WritingPad
            patientId={selected.patient_id}
            opdBillId={selected.opd_bill_id}
            singleServiceBillId={selected.single_service_bill_id}
            canWrite={canWrite}
            doctorId={doctorId || undefined}
            onSaved={() => setHistoryKey((value) => value + 1)}
          />
        )}
        {tab === 'pad' && !selected.patient_id && (
          <p className="hint">This visit has no registered patient, so pad pages cannot be saved.</p>
        )}
        {tab === 'history' && selected.patient_id && (
          <PatientRecordsViewer
            key={`${selected.patient_id}-${historyKey}`}
            patientId={selected.patient_id}
            patientNo={selected.patient_no}
            patientName={selected.patient_name}
          />
        )}
        {tab === 'history' && !selected.patient_id && <p className="hint">No registered patient on this visit.</p>}
      </div>
    )
  }

  return (
    <div className="hms-page">
      <h1>Doctor Desk</h1>
      <p className="hint">OPD tokens and Single Service OPD bills, newest first. Open a row to write or view records.</p>
      {error && <div className="hms-error">{error}</div>}
      <div className="hms-toolbar">
        {!isDoctor && (
          <>
            <label>Doctor</label>
            <select className="hms-field" style={{ width: 240 }} value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
              <option value="">All</option>
              {doctors.map((doctor) => (
                <option key={doctor.id} value={doctor.id}>
                  {doctor.doctor_code ? `${doctor.doctor_code} — ` : ''}
                  {doctor.full_name}
                </option>
              ))}
            </select>
          </>
        )}
        <label>From</label>
        <input className="hms-field" style={{ width: 150 }} type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <label>To</label>
        <input className="hms-field" style={{ width: 150 }} type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <label>Session</label>
        <select className="hms-field" style={{ width: 120 }} value={session} onChange={(e) => setSession(e.target.value)}>
          <option value="">All</option>
          <option value="morning">Morning</option>
          <option value="evening">Evening</option>
        </select>
        <label>Patient</label>
        <input
          className="hms-field"
          style={{ width: 200 }}
          placeholder="Number or name"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button className="hms-btn hms-btn-primary" type="button" disabled={busy} onClick={() => void load()}>
          {busy ? '…' : 'Show'}
        </button>
      </div>
      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Token / Bill</th>
              <th>Source</th>
              <th>Patient No</th>
              <th>Name</th>
              <th>Age</th>
              <th>Gender</th>
              <th>Records</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.row_id} onClick={() => { setSelected(row); setTab('pad') }}>
                <td>{row.visit_date}</td>
                <td>{row.reference_no}</td>
                <td>{row.source}</td>
                <td>{row.patient_no}</td>
                <td>{row.patient_name}</td>
                <td>{row.age}</td>
                <td>{row.gender}</td>
                <td>{row.record_count}</td>
              </tr>
            ))}
            {!rows.length && (
              <tr>
                <td colSpan={8}>No patients for the selected filters</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
