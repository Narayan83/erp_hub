import { FormEvent, useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { apiDelete, errMsg, GENDER_OPTIONS, useOptions } from '../shared/hmsShared'

type Named = { id: string; code?: string | null; name: string }
type Range = {
  id: string
  parameter_id: string
  parameter_code?: string | null
  parameter_name?: string | null
  gender: string
  age_from_days: number
  age_to_days: number
  min_value?: number | string | null
  max_value?: number | string | null
  text_range?: string | null
  unit_id?: string | null
  unit_name?: string | null
  sort_order?: number
}
type Mode = 'Create' | 'Modify' | 'Delete'
type Form = {
  parameter_id: string
  gender: string
  age_from: string
  age_to: string
  min_value: string
  max_value: string
  text_range: string
  unit_id: string
  sort_order: string
}

const emptyForm = (): Form => ({
  parameter_id: '',
  gender: 'A',
  age_from: '0',
  age_to: '120',
  min_value: '',
  max_value: '',
  text_range: '',
  unit_id: '',
  sort_order: '0',
})

export function NormalRangePage() {
  const [mode, setMode] = useState<Mode>('Create')
  const [rows, setRows] = useState<Range[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [form, setForm] = useState<Form>(emptyForm())
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const params = useOptions<Named>('/hospital/pathology/parameters', (p) => ({
    value: p.id,
    label: `${p.code || ''} — ${p.name}`,
  }))
  const units = useOptions<Named>('/hospital/pathology/units', (u) => ({
    value: u.id,
    label: u.name,
  }))

  async function load() {
    setRows(await api.get<Range[]>('/hospital/pathology/normal-ranges'))
  }

  useEffect(() => {
    void load().catch((e) => setError(errMsg(e)))
  }, [])

  useEffect(() => {
    if (mode === 'Create') {
      setSelectedId('')
      setForm(emptyForm())
    }
  }, [mode])

  function selectRange(id: string) {
    setSelectedId(id)
    const row = rows.find((item) => item.id === id)
    if (!row) return
    setForm({
      parameter_id: row.parameter_id,
      gender: row.gender || 'A',
      age_from: String(Math.floor((row.age_from_days || 0) / 365)),
      age_to: String(Math.floor((row.age_to_days || 0) / 365)),
      min_value: row.min_value == null ? '' : String(row.min_value),
      max_value: row.max_value == null ? '' : String(row.max_value),
      text_range: row.text_range || '',
      unit_id: row.unit_id || '',
      sort_order: String(row.sort_order ?? 0),
    })
  }

  function payload(includeParameter: boolean) {
    return {
      ...(includeParameter ? { parameter_id: form.parameter_id } : {}),
      gender: form.gender || 'A',
      age_from_days: (Number(form.age_from) || 0) * 365,
      age_to_days: (Number(form.age_to) || 0) * 365,
      min_value: form.min_value.trim() || null,
      max_value: form.max_value.trim() || null,
      text_range: form.text_range.trim() || null,
      unit_id: form.unit_id || null,
      sort_order: Number(form.sort_order) || 0,
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (mode === 'Delete') {
        if (!selectedId) throw new Error('Select a reference range to delete')
        if (!window.confirm('Delete this reference range?')) return
        await apiDelete(`/hospital/pathology/normal-ranges/${selectedId}`)
        setOk('Reference range deleted')
        setMode('Create')
      } else {
        if (!form.parameter_id) throw new Error('Select a test')
        if (Number(form.age_to) < Number(form.age_from)) throw new Error('Age To must be greater than or equal to Age From')
        if (mode === 'Create') {
          await api.post('/hospital/pathology/normal-ranges', payload(true))
          setOk('Reference range saved')
          setForm(emptyForm())
        } else {
          if (!selectedId) throw new Error('Select a reference range to modify')
          await api.patch(`/hospital/pathology/normal-ranges/${selectedId}`, payload(false))
          setOk('Reference range updated')
        }
      }
      await load()
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  const readOnly = mode === 'Delete'

  return (
    <div className="hms-page hms-pathology-page">
      <h1>Reference Ranges</h1>
      <div className="hint">Set normal ranges by test, gender and age in years.</div>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}

      <div className="hms-toolbar">
        <label>Action</label>
        <select className="hms-field" style={{ width: 160 }} value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
          <option>Create</option><option>Modify</option><option>Delete</option>
        </select>
        <label>Select</label>
        <select className="hms-field" style={{ minWidth: 320 }} disabled={mode === 'Create'} value={selectedId} onChange={(e) => selectRange(e.target.value)}>
          <option value="">— Select —</option>
          {rows.map((row) => (
            <option key={row.id} value={row.id}>
              {row.parameter_name || row.parameter_code} — {row.gender} — {Math.floor(row.age_from_days / 365)}-{Math.floor(row.age_to_days / 365)} years
            </option>
          ))}
        </select>
      </div>

      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">Reference Range</div>
        <div className="hms-grid hms-grid-4" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Test *</label>
            <select className="hms-field" required disabled={readOnly || mode === 'Modify'} value={form.parameter_id} onChange={(e) => setForm((p) => ({ ...p, parameter_id: e.target.value }))}>
              <option value="">— Select Test —</option>
              {params.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div className="hms-field-wrap">
            <label>Gender</label>
            <select className="hms-field" disabled={readOnly} value={form.gender} onChange={(e) => setForm((p) => ({ ...p, gender: e.target.value }))}>
              {GENDER_OPTIONS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
            </select>
          </div>
          <div className="hms-field-wrap">
            <label>Age From (Years)</label>
            <input className="hms-field" type="number" min={0} max={120} readOnly={readOnly} value={form.age_from} onChange={(e) => setForm((p) => ({ ...p, age_from: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Age To (Years)</label>
            <input className="hms-field" type="number" min={0} max={120} readOnly={readOnly} value={form.age_to} onChange={(e) => setForm((p) => ({ ...p, age_to: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Min Value</label>
            <input className="hms-field" type="number" step="any" readOnly={readOnly} value={form.min_value} onChange={(e) => setForm((p) => ({ ...p, min_value: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Max Value</label>
            <input className="hms-field" type="number" step="any" readOnly={readOnly} value={form.max_value} onChange={(e) => setForm((p) => ({ ...p, max_value: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Text Range</label>
            <input className="hms-field" readOnly={readOnly} placeholder="Optional, e.g. Negative" value={form.text_range} onChange={(e) => setForm((p) => ({ ...p, text_range: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Unit Override</label>
            <select className="hms-field" disabled={readOnly} value={form.unit_id} onChange={(e) => setForm((p) => ({ ...p, unit_id: e.target.value }))}>
              <option value="">— Default —</option>
              {units.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
        </div>
        <div className="hms-actions">
          <button className={`hms-btn ${mode === 'Delete' ? 'hms-btn-danger' : 'hms-btn-primary'}`} type="submit" disabled={busy}>
            {busy ? '…' : mode === 'Delete' ? 'Delete' : mode === 'Modify' ? 'Update Range' : 'Save Range'}
          </button>
          <button className="hms-btn" type="button" onClick={() => { setMode('Create'); setForm(emptyForm()); setSelectedId('') }}>Clear</button>
        </div>
      </form>

      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr><th>Parameter</th><th>Gender</th><th>Age From</th><th>Age To</th><th>Min</th><th>Max</th><th>Text</th><th>Unit</th></tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                className={row.id === selectedId ? 'active' : ''}
                onClick={() => {
                  selectRange(row.id)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{row.parameter_name || row.parameter_code}</td>
                <td>{row.gender === 'A' ? 'All' : row.gender === 'M' ? 'Male' : 'Female'}</td>
                <td>{Math.floor(row.age_from_days / 365)}</td>
                <td>{Math.floor(row.age_to_days / 365)}</td>
                <td>{row.min_value}</td>
                <td>{row.max_value}</td>
                <td>{row.text_range}</td>
                <td>{row.unit_name}</td>
              </tr>
            ))}
            {!rows.length && <tr style={{ cursor: 'default' }}><td colSpan={8}>No reference ranges</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
