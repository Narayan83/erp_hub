import { FormEvent, useEffect, useMemo, useState } from 'react'
import { api } from '../../../api/client'
import '../../hospital/billing/hms-master.css'

type Mode = 'Create' | 'Modify' | 'Delete'

type UserType = {
  id: string
  code: string
  name: string
  maps_to_doctor?: boolean
  is_active?: boolean
}

const EMPTY = { code: '', name: '', mapsToDoctor: false }

function slugify(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
}

/**
 * Shared User Type screen for every product.
 * apiBase '' → core /user-types; '/hospital' → Hospital's doctor-aware API.
 */
export function UserTypePage({
  apiBase = '',
  doctorMapping = false,
}: {
  apiBase?: string
  doctorMapping?: boolean
}) {
  const [mode, setMode] = useState<Mode>('Create')
  const [rows, setRows] = useState<UserType[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    const data = await api.get<UserType[]>(`${apiBase}/user-types`)
    setRows(data.filter((row) => row.is_active !== false))
  }

  useEffect(() => {
    void load().catch((e) => setError(e instanceof Error ? e.message : String(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiBase])

  const selected = useMemo(() => rows.find((row) => row.id === selectedId) || null, [rows, selectedId])

  function apply(row: UserType) {
    setSelectedId(row.id)
    setForm({ code: row.code, name: row.name, mapsToDoctor: Boolean(row.maps_to_doctor) })
  }

  function clearForm() {
    setSelectedId('')
    setForm(EMPTY)
  }

  useEffect(() => {
    if (mode === 'Create') clearForm()
    else if (selected) apply(selected)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setOk(null)
    if (mode === 'Delete') {
      if (!selectedId) {
        setError('Select a user type')
        return
      }
      if (!window.confirm(`Deactivate ${selected?.name || 'this user type'}?`)) return
      setBusy(true)
      try {
        await api.delete(`${apiBase}/user-types/${selectedId}`)
        setOk('User type deactivated')
        clearForm()
        setMode('Create')
        await load()
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err))
      } finally {
        setBusy(false)
      }
      return
    }
    if (!form.name.trim()) {
      setError('Name is required.')
      return
    }
    if (mode === 'Modify' && !selectedId) {
      setError('Select a user type')
      return
    }
    setBusy(true)
    try {
      const code = form.code.trim() || slugify(form.name)
      if (mode === 'Modify') {
        await api.patch(`${apiBase}/user-types/${selectedId}`, {
          name: form.name.trim(),
          ...(doctorMapping ? { maps_to_doctor: form.mapsToDoctor } : { code }),
        })
        setOk('User type updated')
      } else {
        await api.post(`${apiBase}/user-types`, {
          // Hospital accepts a blank code; core/generp generate from name.
          code: doctorMapping ? form.code.trim() || null : code,
          name: form.name.trim(),
          ...(doctorMapping ? { maps_to_doctor: form.mapsToDoctor } : {}),
        })
        setOk('User type created')
        clearForm()
      }
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const locked = mode === 'Delete'

  return (
    <div className="hms-page">
      <h1>User Type Creation</h1>
      {doctorMapping && (
        <p className="hint">Check Is Doctor when logins of this type must be mapped to one doctor.</p>
      )}
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <div className="hms-toolbar">
        <label>Action</label>
        <select
          className="hms-field"
          style={{ width: 140 }}
          value={mode}
          onChange={(e) => setMode(e.target.value as Mode)}
        >
          <option>Create</option>
          <option>Modify</option>
          <option>Delete</option>
        </select>
        <label>Select</label>
        <select
          className="hms-field"
          style={{ minWidth: 240 }}
          disabled={mode === 'Create'}
          value={selectedId}
          onChange={(e) => {
            const id = e.target.value
            setSelectedId(id)
            const row = rows.find((item) => item.id === id)
            if (row) apply(row)
            else clearForm()
          }}
        >
          <option value="">—</option>
          {rows.map((row) => (
            <option key={row.id} value={row.id}>
              {row.code} — {row.name}
            </option>
          ))}
        </select>
      </div>
      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">User Type</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Code</label>
            <input
              className="hms-field"
              disabled={locked || mode === 'Modify'}
              placeholder="Auto"
              value={form.code}
              onChange={(e) => setForm((current) => ({ ...current, code: e.target.value }))}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Name *</label>
            <input
              className="hms-field"
              required={!locked}
              disabled={locked}
              value={form.name}
              onChange={(e) => setForm((current) => ({ ...current, name: e.target.value }))}
            />
          </div>
          {doctorMapping && (
            <div className="hms-field-wrap">
              <label>Is Doctor</label>
              <input
                type="checkbox"
                disabled={locked}
                checked={form.mapsToDoctor}
                onChange={(e) =>
                  setForm((current) => ({ ...current, mapsToDoctor: e.target.checked }))
                }
              />
            </div>
          )}
        </div>
        <div className="hms-actions">
          <button
            className={`hms-btn ${mode === 'Delete' ? 'hms-btn-danger' : 'hms-btn-primary'}`}
            type="submit"
            disabled={busy}
          >
            {busy ? '…' : mode === 'Create' ? 'Save' : mode === 'Modify' ? 'Update' : 'Delete'}
          </button>
          <button
            className="hms-btn"
            type="button"
            onClick={() => {
              setError(null)
              setOk(null)
              clearForm()
            }}
          >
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
              {doctorMapping && <th>Is Doctor</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                className={row.id === selectedId ? 'active' : ''}
                onClick={() => {
                  apply(row)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{row.code}</td>
                <td>{row.name}</td>
                {doctorMapping && <td>{row.maps_to_doctor ? 'Yes' : 'No'}</td>}
              </tr>
            ))}
            {!rows.length && (
              <tr>
                <td colSpan={doctorMapping ? 3 : 2}>No user types.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
