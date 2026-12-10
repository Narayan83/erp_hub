import { FormEvent, useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'

type District = { id: string; code: string; name: string }
type Taluk = District & { district_id: string; district_name: string }

function RowActions({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  return (
    <div style={{ display: 'flex', gap: 6 }}>
      <button className="hms-btn" type="button" onClick={onEdit}>
        Edit
      </button>
      <button className="hms-btn hms-btn-danger" type="button" onClick={onDelete}>
        Delete
      </button>
    </div>
  )
}

export function DistrictMasterPage() {
  const [rows, setRows] = useState<District[]>([])
  const [editingId, setEditingId] = useState('')
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    const data = await api.get<District[]>('/hospital/districts')
    setRows(data || [])
  }

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  function reset() {
    setEditingId('')
    setCode('')
    setName('')
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (editingId) {
        await api.patch(`/hospital/districts/${editingId}`, { name: name.trim() })
        setOk('Updated')
      } else {
        await api.post('/hospital/districts', { code: code.trim() || null, name: name.trim() })
        setOk('Saved')
      }
      reset()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function remove(row: District) {
    if (!window.confirm(`Delete district ${row.name}?`)) return
    setError(null)
    setOk(null)
    try {
      await api.delete(`/hospital/districts/${row.id}`)
      if (editingId === row.id) reset()
      setOk('Deleted')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <div className="hms-page">
      <h1>District Master</h1>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">{editingId ? 'Edit district' : 'Create district'}</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Code</label>
            <input
              className="hms-field"
              value={code}
              readOnly={Boolean(editingId)}
              placeholder="Auto"
              onChange={(e) => setCode(e.target.value)}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Name *</label>
            <input className="hms-field" required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
        </div>
        <div className="hms-actions">
          <button className="hms-btn hms-btn-primary" type="submit" disabled={busy}>
            {busy ? '…' : editingId ? 'Update' : 'Save'}
          </button>
          <button className="hms-btn" type="button" onClick={reset}>
            Clear
          </button>
        </div>
      </form>
      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className={row.id === editingId ? 'active' : ''}>
                <td>{row.code}</td>
                <td>{row.name}</td>
                <td>
                  <RowActions
                    onEdit={() => {
                      setEditingId(row.id)
                      setCode(row.code)
                      setName(row.name)
                      setOk(null)
                      setError(null)
                    }}
                    onDelete={() => void remove(row)}
                  />
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={3}>No districts yet</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function TalukMasterPage() {
  const [rows, setRows] = useState<Taluk[]>([])
  const [districts, setDistricts] = useState<District[]>([])
  const [editingId, setEditingId] = useState('')
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [districtId, setDistrictId] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    const [taluks, districtRows] = await Promise.all([
      api.get<Taluk[]>('/hospital/taluks'),
      api.get<District[]>('/hospital/districts'),
    ])
    setRows(taluks || [])
    setDistricts(districtRows || [])
  }

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  function reset() {
    setEditingId('')
    setCode('')
    setName('')
    setDistrictId('')
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (!districtId) throw new Error('Select a district')
      if (editingId) {
        await api.patch(`/hospital/taluks/${editingId}`, { name: name.trim(), district_id: districtId })
        setOk('Updated')
      } else {
        await api.post('/hospital/taluks', {
          code: code.trim() || null,
          name: name.trim(),
          district_id: districtId,
        })
        setOk('Saved')
      }
      reset()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function remove(row: Taluk) {
    if (!window.confirm(`Delete taluk ${row.name}?`)) return
    setError(null)
    setOk(null)
    try {
      await api.delete(`/hospital/taluks/${row.id}`)
      if (editingId === row.id) reset()
      setOk('Deleted')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  const districtOptions = districts.slice()
  if (districtId && !districtOptions.some((row) => row.id === districtId)) {
    const current = rows.find((row) => row.district_id === districtId)
    districtOptions.push({
      id: districtId,
      code: '',
      name: current?.district_name || 'Selected district',
    })
  }

  return (
    <div className="hms-page">
      <h1>Taluk Master</h1>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">{editingId ? 'Edit taluk' : 'Create taluk'}</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Code</label>
            <input
              className="hms-field"
              value={code}
              readOnly={Boolean(editingId)}
              placeholder="Auto"
              onChange={(e) => setCode(e.target.value)}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Name *</label>
            <input className="hms-field" required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="hms-field-wrap">
            <label>District *</label>
            <select className="hms-field" required value={districtId} onChange={(e) => setDistrictId(e.target.value)}>
              <option value="">—</option>
              {districtOptions.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.code ? `${row.code} — ${row.name}` : row.name}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="hms-actions">
          <button className="hms-btn hms-btn-primary" type="submit" disabled={busy}>
            {busy ? '…' : editingId ? 'Update' : 'Save'}
          </button>
          <button className="hms-btn" type="button" onClick={reset}>
            Clear
          </button>
        </div>
      </form>
      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>District</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className={row.id === editingId ? 'active' : ''}>
                <td>{row.code}</td>
                <td>{row.name}</td>
                <td>{row.district_name}</td>
                <td>
                  <RowActions
                    onEdit={() => {
                      setEditingId(row.id)
                      setCode(row.code)
                      setName(row.name)
                      setDistrictId(row.district_id)
                      setOk(null)
                      setError(null)
                    }}
                    onDelete={() => void remove(row)}
                  />
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={4}>No taluks yet</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
