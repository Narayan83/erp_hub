import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { api } from '../../api/client'

type Mode = 'Create' | 'Modify' | 'Delete'

type Menu = {
  id: string
  code: string
  label: string
  parent_id: string | null
  icon: string | null
  sort_order: number
  legacy_mcode: number | null
  legacy_form: string | null
  parameters: string | null
  is_active: boolean
}

export function MenuManagementPage() {
  const [mode, setMode] = useState<Mode>('Create')
  const [rows, setRows] = useState<Menu[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [code, setCode] = useState('')
  const [label, setLabel] = useState('')
  const [parentId, setParentId] = useState('')
  const [icon, setIcon] = useState('')
  const [sortOrder, setSortOrder] = useState(0)
  const [legacyForm, setLegacyForm] = useState('')
  const [parameters, setParameters] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    setRows(await api.get<Menu[]>('/menu-management', { include_inactive: true }))
  }

  useEffect(() => {
    void load().catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  const byId = useMemo(() => Object.fromEntries(rows.map((row) => [row.id, row])), [rows])
  const selected = selectedId ? byId[selectedId] : null
  const locked = mode === 'Delete'

  useEffect(() => {
    if (mode === 'Create') {
      setSelectedId('')
      setCode('')
      setLabel('')
      setParentId('')
      setIcon('')
      setSortOrder(0)
      setLegacyForm('')
      setParameters('')
      return
    }
    if (!selected) return
    setCode(selected.code)
    setLabel(selected.label)
    setParentId(selected.parent_id || '')
    setIcon(selected.icon || '')
    setSortOrder(selected.sort_order ?? 0)
    setLegacyForm(selected.legacy_form || '')
    setParameters(selected.parameters || '')
  }, [mode, selected])

  function clearForm() {
    setMode('Create')
    setSelectedId('')
    setCode('')
    setLabel('')
    setParentId('')
    setIcon('')
    setSortOrder(0)
    setLegacyForm('')
    setParameters('')
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (mode === 'Create') {
        await api.post('/menu-management', {
          code: code || null,
          label,
          parent_id: parentId || null,
          icon: icon || null,
          sort_order: sortOrder,
          legacy_form: legacyForm || null,
          parameters: parameters || null,
        })
        setOk('Menu created — refresh the sidebar to see it')
        clearForm()
      } else if (mode === 'Modify') {
        if (!selectedId) throw new Error('Select a menu')
        await api.patch(`/menu-management/${selectedId}`, {
          label,
          parent_id: parentId || null,
          icon: icon || null,
          sort_order: sortOrder,
          legacy_form: legacyForm || null,
          parameters: parameters || null,
        })
        setOk('Updated')
      } else {
        if (!selectedId) throw new Error('Select a menu')
        await api.delete(`/menu-management/${selectedId}`)
        setOk('Deleted')
        clearForm()
      }
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="settings-page">
      <h2>Menu Management</h2>
      <p className="hint">
        Menus are stored in the shared database and drive the sidebar. Screens need a matching page
        implementation to open.
      </p>
      {error && <div className="error-banner">{error}</div>}
      {ok && <div className="hint" role="status">{ok}</div>}

      <div className="sb-row">
        <span className="field-label">Action</span>
        <select className="input" value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
          <option>Create</option>
          <option>Modify</option>
          <option>Delete</option>
        </select>
        <span className="field-label">Select menu</span>
        <select
          className="input"
          disabled={mode === 'Create'}
          value={selectedId}
          onChange={(event) => setSelectedId(event.target.value)}
        >
          <option value="">—</option>
          {rows.map((row) => (
            <option key={row.id} value={row.id}>
              {row.code} — {row.label}{row.is_active ? '' : ' (inactive)'}
            </option>
          ))}
        </select>
      </div>

      <form className="settings-box" onSubmit={onSubmit}>
        <div className="settings-box-title">Menu details</div>
        <div className="sb-row">
          <label className="field-label" htmlFor="menu-code">Code</label>
          <input
            id="menu-code"
            className="input"
            readOnly={mode !== 'Create'}
            placeholder="Generated on save"
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
          <label className="field-label" htmlFor="menu-label">Label *</label>
          <input
            id="menu-label"
            className="input"
            required={!locked}
            disabled={locked}
            value={label}
            onChange={(event) => setLabel(event.target.value)}
          />
          <label className="field-label" htmlFor="menu-parent">Parent</label>
          <select
            id="menu-parent"
            className="input"
            disabled={locked}
            value={parentId}
            onChange={(event) => setParentId(event.target.value)}
          >
            <option value="">(root)</option>
            {rows
              .filter((row) => row.id !== selectedId && row.is_active)
              .map((row) => (
                <option key={row.id} value={row.id}>{row.label}</option>
              ))}
          </select>
          <label className="field-label" htmlFor="menu-icon">Icon</label>
          <input id="menu-icon" className="input" disabled={locked} value={icon} onChange={(event) => setIcon(event.target.value)} />
          <label className="field-label" htmlFor="menu-sort">Sort order</label>
          <input
            id="menu-sort"
            className="input"
            type="number"
            disabled={locked}
            value={sortOrder}
            onChange={(event) => setSortOrder(Number(event.target.value))}
          />
          <label className="field-label" htmlFor="menu-legacy-form">Legacy form</label>
          <input id="menu-legacy-form" className="input" disabled={locked} value={legacyForm} onChange={(event) => setLegacyForm(event.target.value)} />
          <label className="field-label" htmlFor="menu-parameters">Parameters</label>
          <input id="menu-parameters" className="input" disabled={locked} value={parameters} onChange={(event) => setParameters(event.target.value)} />
        </div>
        <div className="sb-row">
          <button className={`btn ${mode === 'Delete' ? 'btn-danger' : 'btn-primary'}`} type="submit" disabled={busy}>
            {busy ? 'Saving…' : mode === 'Create' ? 'Save' : mode === 'Modify' ? 'Update' : 'Delete'}
          </button>
          <button className="btn" type="button" onClick={clearForm}>Clear</button>
        </div>
      </form>

      <div className="table-scroll">
        <table className="table data-table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Label</th>
              <th>Parent</th>
              <th>Sort</th>
              <th>Icon</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                className={row.id === selectedId ? 'active' : undefined}
                onClick={() => {
                  setSelectedId(row.id)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{row.code}</td>
                <td>{row.label}</td>
                <td>{row.parent_id ? byId[row.parent_id]?.label || '' : ''}</td>
                <td>{row.sort_order}</td>
                <td>{row.icon}</td>
                <td>{row.is_active ? 'Active' : 'Inactive'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
