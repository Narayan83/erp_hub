import { FormEvent, useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { apiDelete, errMsg } from '../shared/hmsShared'

type Unit = { id: string; code: string; name: string; sort_order: number }
type Mode = 'Create' | 'Modify' | 'Delete'
type Form = { code: string; name: string; sort_order: string }

const emptyForm = (): Form => ({ code: '', name: '', sort_order: '0' })

export function UnitMasterPage() {
  const [mode, setMode] = useState<Mode>('Create')
  const [rows, setRows] = useState<Unit[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [form, setForm] = useState<Form>(emptyForm())
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    setRows(await api.get<Unit[]>('/hospital/pathology/units'))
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

  function selectUnit(id: string) {
    setSelectedId(id)
    const unit = rows.find((row) => row.id === id)
    if (unit) {
      setForm({
        code: unit.code || '',
        name: unit.name || '',
        sort_order: String(unit.sort_order ?? 0),
      })
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (mode === 'Delete') {
        if (!selectedId) throw new Error('Select a unit to delete')
        if (!window.confirm(`Delete unit "${form.name}"?`)) return
        await apiDelete(`/hospital/pathology/units/${selectedId}`)
        setOk('Unit deleted')
        setMode('Create')
      } else {
        if (!form.name.trim()) throw new Error('Unit name is required')
        const payload = {
          code: form.code.trim() || null,
          name: form.name.trim(),
          sort_order: Number(form.sort_order) || 0,
        }
        if (mode === 'Create') {
          await api.post('/hospital/pathology/units', payload)
          setOk('Unit saved')
          setForm(emptyForm())
        } else {
          if (!selectedId) throw new Error('Select a unit to modify')
          await api.patch(`/hospital/pathology/units/${selectedId}`, {
            name: payload.name,
            sort_order: payload.sort_order,
          })
          setOk('Unit updated')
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
      <h1>Unit Master</h1>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}

      <div className="hms-toolbar">
        <label>Action</label>
        <select className="hms-field" style={{ width: 160 }} value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
          <option>Create</option>
          <option>Modify</option>
          <option>Delete</option>
        </select>
        <label>Select</label>
        <select
          className="hms-field"
          style={{ minWidth: 280 }}
          disabled={mode === 'Create'}
          value={selectedId}
          onChange={(e) => selectUnit(e.target.value)}
        >
          <option value="">— Select —</option>
          {rows.map((unit) => (
            <option key={unit.id} value={unit.id}>{unit.code} — {unit.name}</option>
          ))}
        </select>
      </div>

      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">Unit</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Code</label>
            <input className="hms-field" value={form.code} readOnly={mode !== 'Create'} onChange={(e) => setForm((p) => ({ ...p, code: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Name *</label>
            <input className="hms-field" required={!readOnly} readOnly={readOnly} value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Sort Order</label>
            <input className="hms-field" type="number" min={0} max={999} readOnly={readOnly} value={form.sort_order} onChange={(e) => setForm((p) => ({ ...p, sort_order: e.target.value }))} />
          </div>
        </div>
        <div className="hms-actions">
          <button className={`hms-btn ${mode === 'Delete' ? 'hms-btn-danger' : 'hms-btn-primary'}`} type="submit" disabled={busy}>
            {busy ? '…' : mode === 'Delete' ? 'Delete' : mode === 'Modify' ? 'Update' : 'Save'}
          </button>
          <button className="hms-btn" type="button" onClick={() => { setMode('Create'); setForm(emptyForm()); setSelectedId('') }}>
            Clear
          </button>
        </div>
      </form>

      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr><th>Code</th><th>Name</th><th>Sort</th></tr>
          </thead>
          <tbody>
            {rows.map((unit) => (
              <tr
                key={unit.id}
                className={unit.id === selectedId ? 'active' : ''}
                onClick={() => {
                  selectUnit(unit.id)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{unit.code}</td><td>{unit.name}</td><td>{unit.sort_order}</td>
              </tr>
            ))}
            {!rows.length && <tr style={{ cursor: 'default' }}><td colSpan={3}>No units</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
