import { useEffect, useRef, useState } from 'react'
import { api } from '../../../api/client'
import { focusNextEnterTarget, handleEnterAsTab } from '../../../lib/generp/enterAsTab'
import { listAll } from '../billing/paged'
import { AgeValueField, GuardianFields } from '../shared/PatientAgeFields'
import { AgeUnit, joinAge, showGuardianFields, splitAge } from '../shared/patientAge'
import { unwrapList } from '../shared/hmsShared'
import '../billing/hms-master.css'

const TITLES = ['Mr', 'Mrs', 'Miss', 'Ms', 'Dr', 'Master', 'Baby']

type PatientHit = {
  id: string
  patient_no: string
  full_name: string
  title?: string | null
  first_name: string
  middle_name?: string | null
  last_name?: string | null
  age?: string | null
  gender: string
  contact_address1?: string | null
  village_code?: string | null
  mobile?: string | null
  phone?: string | null
  accompanied_by?: string | null
  accompanied_aadhar?: string | null
  aadhar_no?: string | null
  accompanied_contact?: string | null
  accompanied_relation?: string | null
}

type Doctor = { id: string; doctor_code: string; full_name: string; is_active?: boolean }

type Registration = {
  id: string
  registration_no: string
  registration_date: string
  patient_no: string
  patient_name: string
  village?: string | null
  doctor_name: string
}

const EMPTY_CREATE = {
  title: 'Mr',
  first_name: '',
  middle_name: '',
  last_name: '',
  age_value: '',
  age_unit: 'Years' as AgeUnit,
  gender: 'M',
  village: '',
  taluk: '',
  district: '',
  mobile: '',
  accompanied_by: '',
  accompanied_aadhar: '',
  aadhar_no: '',
  accompanied_contact: '',
  accompanied_relation: '',
}

type LookupKind = 'one' | 'many' | 'none' | 'empty'

function localToday(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function villageOf(patient: PatientHit): string {
  return (patient.contact_address1 || patient.village_code || '').trim()
}

function looksLikeName(value: string): boolean {
  return /[a-z]/i.test(value) && !/\d/.test(value)
}

export function RegistrationPage() {
  const today = localToday()
  const entryRef = useRef<HTMLDivElement>(null)
  const queryRef = useRef<HTMLInputElement>(null)
  const doctorRef = useRef<HTMLSelectElement>(null)
  const actionRef = useRef(false)
  const pinnedRef = useRef<Registration | null>(null)
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<PatientHit[]>([])
  const [selected, setSelected] = useState<PatientHit | null>(null)
  const [form, setForm] = useState({ ...EMPTY_CREATE })
  const [doctors, setDoctors] = useState<Doctor[]>([])
  const [doctorId, setDoctorId] = useState('')
  const [dateFrom, setDateFrom] = useState(today)
  const [dateTo, setDateTo] = useState(today)
  const [rows, setRows] = useState<Registration[]>([])
  const [error, setError] = useState<string | null>(null)
  const [hint, setHint] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [listBusy, setListBusy] = useState(false)

  useEffect(() => {
    void listAll<Doctor>('/hospital/doctors')
      .then((items) => setDoctors(items.filter((row) => row.is_active !== false)))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  async function onDelete(id: string) {
    if (!confirm('Delete this registration?')) return
    try {
      await api.delete(`/hospital/registrations/${id}`)
      setRows((prev) => prev.filter((r) => r.id !== id))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }
  async function loadList(from = dateFrom, to = dateTo, ensure?: Registration) {
    setListBusy(true)
    try {
      const data = await api.get<Registration[]>('/hospital/registrations', {
        date_from: from,
        date_to: to,
      })
      const list = data || []
      const pinned = ensure || pinnedRef.current
      const pinnedDay = pinned ? String(pinned.registration_date || '').slice(0, 10) : ''
      const pinnedVisible = !!pinned && !!pinnedDay && pinnedDay >= from && pinnedDay <= to
      setRows(
        pinned && pinnedVisible && !list.some((row) => row.id === pinned.id) ? [pinned, ...list] : list,
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setListBusy(false)
    }
  }

  useEffect(() => {
    void loadList(dateFrom, dateTo)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dateFrom, dateTo])

  function setField<K extends keyof typeof EMPTY_CREATE>(key: K, value: (typeof EMPTY_CREATE)[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  function resetPatient() {
    setSelected(null)
    setForm({ ...EMPTY_CREATE })
    setHits([])
    setHint(null)
  }

  async function applyPatient(hit: PatientHit) {
    const age = splitAge(hit.age)
    setSelected(hit)
    setQuery(hit.patient_no)
    setHits([])
    setHint(null)
    setError(null)
    setForm({
      title: hit.title || 'Mr',
      first_name: hit.first_name || '',
      middle_name: hit.middle_name || '',
      last_name: hit.last_name || '',
      age_value: age.value,
      age_unit: age.unit,
      gender: hit.gender || 'M',
      village: villageOf(hit),
      taluk: (hit as any).taluk || '',
      district: (hit as any).district || '',
      mobile: hit.mobile || hit.phone || '',
      accompanied_by: hit.accompanied_by || '',
      accompanied_aadhar: hit.accompanied_aadhar || '',
      aadhar_no: hit.aadhar_no || '',
      accompanied_contact: hit.accompanied_contact || '',
      accompanied_relation: hit.accompanied_relation || '',
    })
  }

  function focusAfterLookup(kind: LookupKind) {
    if (kind === 'many') return
    window.setTimeout(() => {
      const root = entryRef.current
      const current = queryRef.current
      if (root && current) focusNextEnterTarget(root, current, 1)
    }, 0)
  }

  async function lookupPatient(raw: string): Promise<LookupKind> {
    const q = raw.trim()
    if (!q) return selected ? 'one' : 'empty'
    setError(null)
    setOk(null)
    setHint(null)
    try {
      const exact = unwrapList<PatientHit>(
        await api.get<unknown>('/hospital/patients/search', {
          patient_no: q,
          page: 1,
          page_size: 5,
          active_only: true,
        }),
      )
      const exactHit = exact.find((row) => row.patient_no.toLowerCase() === q.toLowerCase())
      if (exactHit) {
        await applyPatient(exactHit)
        return 'one'
      }
      const items = unwrapList<PatientHit>(
        await api.get<unknown>('/hospital/patients', { search: q, page: 1, page_size: 20 }),
      )
      const byNo = items.find((row) => row.patient_no.toLowerCase() === q.toLowerCase())
      if (byNo) {
        await applyPatient(byNo)
        return 'one'
      }
      const byName = items.filter((row) => (row.full_name || '').toLowerCase() === q.toLowerCase())
      if (byName.length === 1) {
        await applyPatient(byName[0])
        return 'one'
      }
      if (items.length === 1) {
        await applyPatient(items[0])
        return 'one'
      }
      setHits(items)
      setSelected(null)
      if (!items.length) {
        setHint('No matching patient. Fill the details below to create one.')
        setForm({ ...EMPTY_CREATE, first_name: looksLikeName(q) ? q : '' })
        return 'none'
      }
      setForm({ ...EMPTY_CREATE })
      setHint('Select a patient to see the details.')
      return 'many'
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      return 'none'
    }
  }

  async function findAndAdvance(raw = query) {
    if (actionRef.current) return
    actionRef.current = true
    setBusy(true)
    try {
      const kind = await lookupPatient(raw)
      focusAfterLookup(kind)
    } finally {
      actionRef.current = false
      setBusy(false)
    }
  }

  function clearEntry() {
    setQuery('')
    setDoctorId('')
    setError(null)
    setOk(null)
    resetPatient()
    window.setTimeout(() => queryRef.current?.focus(), 0)
  }

  async function onSave() {
    if (actionRef.current) return
    actionRef.current = true
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (!doctorId) throw new Error('Select a doctor')
      let patientId = selected?.id || ''
      if (!patientId) {
        if (!form.first_name.trim()) throw new Error('Enter the first name, or find an existing patient')
        const minor = showGuardianFields(form.age_value, form.age_unit)
        if ((form.age_unit === 'Days' || form.age_unit === 'Months') && !form.age_value.trim()) {
          throw new Error('Enter the age')
        }
        const created = await api.post<PatientHit>('/hospital/patients', {
          title: form.title,
          first_name: form.first_name.trim(),
          middle_name: form.middle_name.trim() || null,
          last_name: form.last_name.trim() || null,
          age: joinAge(form.age_value, form.age_unit) || null,
          gender: form.gender,
          contact_address1: form.village.trim() || null,
          contact_address2: form.taluk.trim() || null,
          contact_address3: form.district.trim() || null,
          mobile: form.mobile.trim() || null,
          accompanied_by: minor ? form.accompanied_by.trim() || null : null,
          accompanied_aadhar: minor ? form.accompanied_aadhar.trim() || null : null,
          aadhar_no: form.aadhar_no.trim() || null,
          accompanied_contact: minor ? form.accompanied_contact.trim() || null : null,
          accompanied_relation: minor ? form.accompanied_relation.trim() || null : null,
        })
        patientId = created.id
      }
      const saved = await api.post<Registration>('/hospital/registrations', {
        patient_id: patientId,
        doctor_id: doctorId,
        registration_date: localToday(),
      })
      setQuery('')
      setDoctorId('')
      resetPatient()
      setOk(`Saved — ${saved.registration_no} ${saved.patient_name}`)
      pinnedRef.current = saved
      setRows((prev) => [saved, ...prev.filter((row) => row.id !== saved.id)])
      const day = String(saved.registration_date || localToday()).slice(0, 10)
      let from = dateFrom
      let to = dateTo
      if (day < from) {
        from = day
        setDateFrom(day)
      }
      if (day > to) {
        to = day
        setDateTo(day)
      }
      if (from === dateFrom && to === dateTo) await loadList(from, to, saved)
      window.setTimeout(() => queryRef.current?.focus(), 0)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      actionRef.current = false
      setBusy(false)
    }
  }

  const locked = !!selected
  const minor = showGuardianFields(form.age_value, form.age_unit)
  const lockedStyle = locked ? { background: '#f8fafc' } : undefined

  return (
    <div className="hms-page">
      <h1>Registration</h1>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}

      <div
        className="hms-box"
        ref={entryRef}
        data-enter-root
        data-enter="native"
        onKeyDown={(e) => handleEnterAsTab(e, entryRef.current)}
      >
        <div className="hms-box-title">{locked ? 'Patient details' : 'Patient creation'}</div>
        <div className="hms-toolbar" style={{ marginTop: 4 }}>
          <label>Patient Id / Name</label>
          <input
            ref={queryRef}
            className="hms-field"
            style={{ width: 320 }}
            placeholder="Id, first, second, third name, or village"
            value={query}
            autoFocus
            data-enter-own
            onChange={(e) => {
              const value = e.target.value
              setQuery(value)
              if (selected && value.trim().toLowerCase() !== selected.patient_no.toLowerCase()) {
                resetPatient()
              }
            }}
            onKeyDown={(e) => {
              if (e.key !== 'Enter' || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return
              e.preventDefault()
              e.stopPropagation()
              void findAndAdvance(e.currentTarget.value)
            }}
          />
          <button
            className="hms-btn"
            type="button"
            data-skip-enter="true"
            disabled={busy}
            onClick={() => void findAndAdvance()}
          >
            {busy ? '…' : 'Find'}
          </button>
        </div>
        {hint && <div className="hint">{hint}</div>}
        {hits.length > 0 && (
          <div className="hms-table-wrap" style={{ marginTop: 8 }}>
            <table className="hms-table">
              <thead>
                <tr>
                  <th>Patient Id</th>
                  <th>Name</th>
                  <th>Age</th>
                  <th>Village</th>
                  <th>Mobile</th>
                </tr>
              </thead>
              <tbody>
                {hits.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => {
                      void applyPatient(row)
                      window.setTimeout(() => doctorRef.current?.focus(), 0)
                    }}
                    style={{ cursor: 'pointer' }}
                  >
                    <td>{row.patient_no}</td>
                    <td>{row.full_name}</td>
                    <td>{row.age || ''}</td>
                    <td>{villageOf(row)}</td>
                    <td>{row.mobile || row.phone || ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="hms-grid hms-grid-4" style={{ marginTop: 8 }}>
          <div className="hms-field-wrap">
            <label>First Name{locked ? '' : ' *'}</label>
            <div className="hms-identity-name">
              <select
                className="hms-field"
                value={form.title}
                disabled={locked}
                tabIndex={locked ? -1 : 0}
                onChange={(e) => setField('title', e.target.value)}
              >
                {TITLES.map((title) => (
                  <option key={title}>{title}</option>
                ))}
              </select>
              <input
                className="hms-field"
                style={lockedStyle}
                readOnly={locked}
                tabIndex={locked ? -1 : 0}
                value={form.first_name}
                onChange={(e) => setField('first_name', e.target.value)}
              />
           </div>
           <div className="hms-field-wrap">
             <label>Aadhar No</label>
             <input
               className="hms-field"
               style={lockedStyle}
               readOnly={locked}
               tabIndex={locked ? -1 : 0}
               value={form.aadhar_no}
               onChange={(e) => setField('aadhar_no', e.target.value)}
             />
           </div>
         </div>
          <div className="hms-field-wrap">
            <label>Second Name</label>
            <input
              className="hms-field"
              style={lockedStyle}
              readOnly={locked}
              tabIndex={locked ? -1 : 0}
              value={form.middle_name}
              onChange={(e) => setField('middle_name', e.target.value)}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Third Name</label>
            <input
              className="hms-field"
              style={lockedStyle}
              readOnly={locked}
              tabIndex={locked ? -1 : 0}
              value={form.last_name}
              onChange={(e) => setField('last_name', e.target.value)}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Age</label>
            <AgeValueField
              value={form.age_value}
              unit={form.age_unit}
              disabled={locked}
              onChange={(value, unit) => setForm((prev) => ({ ...prev, age_value: value, age_unit: unit }))}
            />
          </div>
          {minor && (
            <GuardianFields
              ageValue={form.age_value}
              ageUnit={form.age_unit}
              form={form}
              disabled={locked}
              onChange={(key, value) => setField(key, value)}
            />
          )}
          <div className="hms-field-wrap">
            <label>Sex</label>
            <select
              className="hms-field"
              style={lockedStyle}
              value={form.gender}
              disabled={locked}
              tabIndex={locked ? -1 : 0}
              onChange={(e) => setField('gender', e.target.value)}
            >
              <option>M</option>
              <option>F</option>
              <option>O</option>
              <option>U</option>
            </select>
          </div>
          <div className="hms-field-wrap">
            <label>Village</label>
            <input
              className="hms-field"
              style={lockedStyle}
              readOnly={locked}
              tabIndex={locked ? -1 : 0}
              value={form.village}
              onChange={(e) => setField('village', e.target.value)}
            />
           </div>
           <div className="hms-field-wrap">
             <label>Taluk</label>
             <input
               className="hms-field"
               style={lockedStyle}
               readOnly={locked}
               tabIndex={locked ? -1 : 0}
               value={form.taluk}
               onChange={(e) => setField('taluk', e.target.value)}
             />
           </div>
           <div className="hms-field-wrap">
             <label>District</label>
             <input
               className="hms-field"
               style={lockedStyle}
               readOnly={locked}
               tabIndex={locked ? -1 : 0}
               value={form.district}
               onChange={(e) => setField('district', e.target.value)}
             />
           </div>
           <div className="hms-field-wrap">
             <label>Mobile</label>
            <input
              className="hms-field"
              style={lockedStyle}
              readOnly={locked}
              tabIndex={locked ? -1 : 0}
              value={form.mobile}
              onChange={(e) => setField('mobile', e.target.value)}
            />
          </div>
        </div>

        <div className="hms-toolbar" style={{ marginTop: 10 }}>
          <label>Doctor *</label>
          <select
            ref={doctorRef}
            className="hms-field"
            style={{ minWidth: 280 }}
            value={doctorId}
            onChange={(e) => setDoctorId(e.target.value)}
          >
            <option value="">—</option>
            {doctors.map((doctor) => (
              <option key={doctor.id} value={doctor.id}>
                {doctor.doctor_code} — {doctor.full_name}
              </option>
            ))}
          </select>
          <button className="hms-btn" type="button" data-skip-enter="true" disabled={busy} onClick={clearEntry}>
            Clear
          </button>
          <button
            className="hms-btn hms-btn-primary"
            type="button"
            data-save-shortcut
            data-skip-enter="true"
            disabled={busy}
            onClick={() => void onSave()}
          >
            {busy ? '…' : 'Save'}
          </button>
        </div>
      </div>

      <div className="hms-box">
        <div className="hms-box-title">Registrations</div>
        <div className="hms-toolbar" style={{ marginTop: 4, flexWrap: 'nowrap' }}>
          <label>From</label>
          <input className="hms-field" type="date" style={{ width: 148, flex: '0 0 auto' }} value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          <label>To</label>
          <input className="hms-field" type="date" style={{ width: 148, flex: '0 0 auto' }} value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          <button className="hms-btn" type="button" disabled={listBusy} onClick={() => void loadList()}>
            {listBusy ? '…' : 'Show'}
          </button>
        </div>
        <div className="hms-table-wrap" style={{ marginTop: 8 }}>
          <table className="hms-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>No</th>
                <th>Patient Id</th>
                <th>Name</th>
                <th>Village</th>
                <th>Doctor</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.registration_date}</td>
                  <td>{row.registration_no}</td>
                  <td>{row.patient_no}</td>
                  <td>{row.patient_name}</td>
                  <td>{row.village || ''}</td>
                   <td>{row.doctor_name}</td>
                   <td>
                     <button
                       className="hms-delete-icon-btn"
                       type="button"
                       title="Delete registration"
                       aria-label={`Delete registration ${row.registration_no}`}
                       onClick={() => void onDelete(row.id)}
                     >
                       <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
                         <path
                           d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14M10 10v6m4-6v6"
                           fill="none"
                           stroke="currentColor"
                           strokeWidth="2"
                           strokeLinecap="round"
                           strokeLinejoin="round"
                         />
                       </svg>
                     </button>
                   </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7}>{listBusy ? 'Loading…' : 'No registrations in this date range'}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
