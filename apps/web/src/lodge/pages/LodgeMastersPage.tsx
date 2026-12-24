import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'

type RoomType = {
  id: string
  code: string
  name: string
  base_tariff: number
  ac_tariff: number
  description: string | null
  sort_order: number
  is_active: boolean
}

type Room = {
  id: string
  room_number: string
  floor: string | null
  room_type_id: string
  room_type_name: string | null
  status: string
  sort_order: number
  is_active: boolean
  notes: string | null
  base_tariff: number
}

type GstSlab = {
  id: string
  apply_to: string
  min_amount: number
  max_amount: number | null
  gst_percent: number
  sort_order: number
  is_active: boolean
}

type LodgeSettings = {
  food_recalculate_gst: boolean
  food_gst_percent: number
  extra_bed_default_rate: number
  checkout_time: string
  billing_cycle: string
  gst_inclusive: boolean
  scan_pictures_path?: string | null
}

type PartyHall = {
  id: string
  code: string
  name: string
  base_tariff: number
  capacity: number
  description: string | null
  is_active: boolean
}

type Product = {
  id: string
  code: string
  name: string
  hsn_code: string | null
  rate: number
  gst_percent: number
  sort_order: number
  is_active: boolean
}

export function RoomTypeMasterPage() {
  const empty = {
    code: '',
    name: '',
    base_tariff: 0,
    ac_tariff: 0,
    description: '',
    sort_order: 0,
    is_active: true,
  }
  const [rows, setRows] = useState<RoomType[]>([])
  const [form, setForm] = useState(empty)
  const [editId, setEditId] = useState<string | null>(null)
  const [error, setError] = useState('')

  const load = async () => setRows(await api.get<RoomType[]>('/lodge/room-types'))
  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const body = { ...form, description: form.description || null }
      if (editId) await api.put(`/lodge/room-types/${editId}`, body)
      else await api.post('/lodge/room-types', body)
      setForm(empty)
      setEditId(null)
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Room Type Master</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Code
          <input className="input" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
        </label>
        <label>
          Name
          <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        </label>
        <label>
          Non-AC tariff
          <input
            className="input"
            type="number"
            value={form.base_tariff}
            onChange={(e) => setForm({ ...form, base_tariff: Number(e.target.value) })}
          />
        </label>
        <label>
          AC tariff
          <input
            className="input"
            type="number"
            value={form.ac_tariff}
            onChange={(e) => setForm({ ...form, ac_tariff: Number(e.target.value) })}
          />
        </label>
        <label>
          Description
          <input
            className="input"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </label>
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            {editId ? 'Update' : 'Create'}
          </button>
          {editId && (
            <button type="button" className="btn ms-2" onClick={() => { setEditId(null); setForm(empty) }}>
              Cancel
            </button>
          )}
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Non-AC</th>
              <th>AC</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.code}</td>
                <td>{r.name}</td>
                <td>{r.base_tariff}</td>
                <td>{r.ac_tariff}</td>
                <td>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setEditId(r.id)
                      setForm({
                        code: r.code,
                        name: r.name,
                        base_tariff: r.base_tariff,
                        ac_tariff: r.ac_tariff || 0,
                        description: r.description || '',
                        sort_order: r.sort_order,
                        is_active: r.is_active,
                      })
                    }}
                  >
                    Edit
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function RoomMasterPage() {
  const [types, setTypes] = useState<RoomType[]>([])
  const [rows, setRows] = useState<Room[]>([])
  const [form, setForm] = useState({
    room_number: '',
    floor: '',
    room_type_id: '',
    status: 'vacant',
    notes: '',
    sort_order: 0,
    is_active: true,
  })
  const [editId, setEditId] = useState<string | null>(null)
  const [error, setError] = useState('')

  const load = async () => {
    const [t, r] = await Promise.all([
      api.get<RoomType[]>('/lodge/room-types'),
      api.get<Room[]>('/lodge/rooms'),
    ])
    setTypes(t)
    setRows(r)
    if (!form.room_type_id && t[0]) setForm((f) => ({ ...f, room_type_id: t[0].id }))
  }

  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const body = { ...form, floor: form.floor || null, notes: form.notes || null }
      if (editId) await api.put(`/lodge/rooms/${editId}`, body)
      else await api.post('/lodge/rooms', body)
      setEditId(null)
      setForm({
        room_number: '',
        floor: '',
        room_type_id: types[0]?.id || '',
        status: 'vacant',
        notes: '',
        sort_order: 0,
        is_active: true,
      })
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Room Master</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Room no.
          <input
            className="input"
            value={form.room_number}
            onChange={(e) => setForm({ ...form, room_number: e.target.value })}
            required
          />
        </label>
        <label>
          Floor
          <input className="input" value={form.floor} onChange={(e) => setForm({ ...form, floor: e.target.value })} />
        </label>
        <label>
          Type
          <select
            className="input"
            value={form.room_type_id}
            onChange={(e) => setForm({ ...form, room_type_id: e.target.value })}
            required
          >
            {types.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Status
          <select className="input" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
            <option value="vacant">vacant</option>
            <option value="occupied">occupied</option>
            <option value="cleaning">cleaning</option>
            <option value="maintenance">maintenance</option>
          </select>
        </label>
        <div className="span-2 d-flex gap-2">
          <button className="btn btn-primary" type="submit">
            {editId ? 'Update' : 'Create'}
          </button>
          {editId && (
            <button
              type="button"
              className="btn"
              onClick={() => {
                setEditId(null)
                setForm({
                  room_number: '',
                  floor: '',
                  room_type_id: types[0]?.id || '',
                  status: 'vacant',
                  notes: '',
                  sort_order: 0,
                  is_active: true,
                })
              }}
            >
              Cancel
            </button>
          )}
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>No</th>
              <th>Floor</th>
              <th>Type</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.room_number}</td>
                <td>{r.floor}</td>
                <td>{r.room_type_name}</td>
                <td>
                  <span className={`status-pill status-${r.status}`}>{r.status}</span>
                </td>
                <td className="d-flex gap-1">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setEditId(r.id)
                      setForm({
                        room_number: r.room_number,
                        floor: r.floor || '',
                        room_type_id: r.room_type_id,
                        status: r.status,
                        notes: r.notes || '',
                        sort_order: r.sort_order,
                        is_active: r.is_active,
                      })
                    }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    disabled={r.status === 'occupied'}
                    title={r.status === 'occupied' ? 'Cannot delete an occupied room' : 'Delete room'}
                    onClick={() => {
                      if (!window.confirm(`Delete room ${r.room_number}?`)) return
                      void api
                        .delete(`/lodge/rooms/${r.id}`)
                        .then(async () => {
                          if (editId === r.id) {
                            setEditId(null)
                            setForm({
                              room_number: '',
                              floor: '',
                              room_type_id: types[0]?.id || '',
                              status: 'vacant',
                              notes: '',
                              sort_order: 0,
                              is_active: true,
                            })
                          }
                          await load()
                        })
                        .catch((err) => setError(err instanceof ApiError ? err.message : 'Delete failed'))
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function GstSlabSettingsPage() {
  const [rows, setRows] = useState<GstSlab[]>([])
  const [form, setForm] = useState({
    apply_to: 'room',
    min_amount: 0,
    max_amount: '' as number | '',
    gst_percent: 0,
    sort_order: 0,
    is_active: true,
  })
  const [error, setError] = useState('')

  const load = async () => setRows(await api.get<GstSlab[]>('/lodge/gst-slabs'))
  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/lodge/gst-slabs', {
        ...form,
        max_amount: form.max_amount === '' ? null : Number(form.max_amount),
      })
      setForm({ apply_to: 'room', min_amount: 0, max_amount: '', gst_percent: 0, sort_order: 0, is_active: true })
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>GST Slab Settings</h1>
      <p className="text-muted">
        Room / party hall GST % by tariff band. With <b>inclusive GST</b> (Lodge Settings), the tariff you enter
        already includes tax — final bill extracts CGST/SGST from it (does not add on top). Example: ₹1,000 @ 5% →
        taxable ₹952.38 + GST ₹47.62 = ₹1,000.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Apply to
          <select className="input" value={form.apply_to} onChange={(e) => setForm({ ...form, apply_to: e.target.value })}>
            <option value="room">Room</option>
            <option value="party_hall">Party hall</option>
          </select>
        </label>
        <label>
          GST %
          <input
            className="input"
            type="number"
            value={form.gst_percent}
            onChange={(e) => setForm({ ...form, gst_percent: Number(e.target.value) })}
          />
        </label>
        <label>
          Min amount
          <input
            className="input"
            type="number"
            value={form.min_amount}
            onChange={(e) => setForm({ ...form, min_amount: Number(e.target.value) })}
          />
        </label>
        <label>
          Max amount (blank = no max)
          <input
            className="input"
            type="number"
            value={form.max_amount}
            onChange={(e) => setForm({ ...form, max_amount: e.target.value === '' ? '' : Number(e.target.value) })}
          />
        </label>
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            Add slab
          </button>
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Apply</th>
              <th>Min</th>
              <th>Max</th>
              <th>GST%</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.apply_to}</td>
                <td>{r.min_amount}</td>
                <td>{r.max_amount ?? '∞'}</td>
                <td>{r.gst_percent}</td>
                <td>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => void api.delete(`/lodge/gst-slabs/${r.id}`).then(load)}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function LodgeSettingsPage() {
  const [form, setForm] = useState<LodgeSettings | null>(null)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    void api.get<LodgeSettings>('/lodge/settings').then(setForm)
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!form) return
    setError('')
    try {
      setForm(await api.put('/lodge/settings', form))
      setMsg('Saved')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  if (!form) return <div className="page">Loading…</div>
  return (
    <div className="page">
      <div className="page-header compact">
        <div>
          <h1>Lodge Settings</h1>
          <p className="text-muted mb-0 small">
            Billing rules for GST (inclusive by default), food, extra bed and checkout. Company name / GSTIN /
            address live under <Link to="/company_profile">Company Settings</Link>.
          </p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}
      {msg && <div className="success-banner">{msg}</div>}
      <form className="panel form-stack" onSubmit={(e) => void submit(e)}>
        <label className="d-flex align-items-center gap-2">
          <input
            type="checkbox"
            checked={form.gst_inclusive !== false}
            onChange={(e) => setForm({ ...form, gst_inclusive: e.target.checked })}
          />
          Tariffs inclusive of GST (default) — extract tax on final bill, do not add on top
        </label>
        <label className="d-flex align-items-center gap-2">
          <input
            type="checkbox"
            checked={form.food_recalculate_gst}
            onChange={(e) => setForm({ ...form, food_recalculate_gst: e.target.checked })}
          />
          Recalculate GST on food bill in final bill (exclusive mode only)
        </label>
        <label>
          Food GST %
          <input
            className="input"
            type="number"
            value={form.food_gst_percent}
            onChange={(e) => setForm({ ...form, food_gst_percent: Number(e.target.value) })}
          />
        </label>
        <label>
          Default extra bed rate
          <input
            className="input"
            type="number"
            value={form.extra_bed_default_rate}
            onChange={(e) => setForm({ ...form, extra_bed_default_rate: Number(e.target.value) })}
          />
        </label>
        <label>
          Checkout time
          <input
            className="input"
            value={form.checkout_time}
            onChange={(e) => setForm({ ...form, checkout_time: e.target.value })}
          />
        </label>
        <label>
          Check-in billing cycle
          <select
            className="input"
            value={form.billing_cycle || '24h'}
            onChange={(e) => setForm({ ...form, billing_cycle: e.target.value })}
          >
            <option value="24h">24 hours (calendar night)</option>
            <option value="12h">12 hours (from check-in time)</option>
          </select>
        </label>
        <label>
          Scan / Pictures folder path
          <input
            className="input"
            value={form.scan_pictures_path || ''}
            onChange={(e) => setForm({ ...form, scan_pictures_path: e.target.value })}
            placeholder="C:\Users\YourName\Pictures"
          />
          <span className="text-muted small d-block mt-1">
            Folder where Canon Color Scan / MF Toolbox saves JPEGs on this PC. Used by Import from Pictures.
            Leave blank to use the Windows default Pictures folder.
          </span>
        </label>
        <button className="btn btn-primary" type="submit">
          Save
        </button>
      </form>
    </div>
  )
}

export function PartyHallMasterPage() {
  const [rows, setRows] = useState<PartyHall[]>([])
  const [form, setForm] = useState({
    code: '',
    name: '',
    base_tariff: 0,
    capacity: 50,
    description: '',
    is_active: true,
  })
  const [error, setError] = useState('')

  const load = async () => setRows(await api.get<PartyHall[]>('/lodge/party-halls'))
  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/lodge/party-halls', { ...form, description: form.description || null })
      setForm({ code: '', name: '', base_tariff: 0, capacity: 50, description: '', is_active: true })
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Party Hall Master</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Code
          <input className="input" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
        </label>
        <label>
          Name
          <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        </label>
        <label>
          Tariff
          <input
            className="input"
            type="number"
            value={form.base_tariff}
            onChange={(e) => setForm({ ...form, base_tariff: Number(e.target.value) })}
          />
        </label>
        <label>
          Capacity
          <input
            className="input"
            type="number"
            value={form.capacity}
            onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })}
          />
        </label>
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            Create
          </button>
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>Tariff</th>
              <th>Capacity</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.code}</td>
                <td>{r.name}</td>
                <td>{r.base_tariff}</td>
                <td>{r.capacity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function ProductMasterPage() {
  const [rows, setRows] = useState<Product[]>([])
  const [form, setForm] = useState({
    code: '',
    name: '',
    hsn_code: '',
    rate: 0,
    gst_percent: 0,
    sort_order: 0,
    is_active: true,
  })
  const [editId, setEditId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [showHelp, setShowHelp] = useState(false)

  const load = async () => setRows(await api.get<Product[]>('/lodge/products'))
  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const body = {
        ...form,
        hsn_code: form.hsn_code || null,
        rate: Number(form.rate),
        gst_percent: Number(form.gst_percent),
      }
      if (editId) await api.put(`/lodge/products/${editId}`, body)
      else await api.post('/lodge/products', body)
      setForm({
        code: '',
        name: '',
        hsn_code: '',
        rate: 0,
        gst_percent: 0,
        sort_order: 0,
        is_active: true,
      })
      setEditId(null)
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
    <div className="page-header compact">
      <div className="help-wrap">
        <h1>Product Master</h1>
        <button
          type="button"
          className="help-btn"
          aria-label="Help"
          onClick={() => setShowHelp((s) => !s)}
        >
          ⓘ
        </button>
        {showHelp && (
          <div className="help-popover visible">
            Enter moves to the next field. F9 saves. Download the Excel template, fill products, then
            import. Code is optional — blank codes continue from the highest existing number.
          </div>
        )}
      </div>
      <p className="text-muted mb-0 small">
        Sellable / billable items (minibar, food, amenities). Rates feed the collapsible product
        selector in billing.
      </p>
    </div>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel" onSubmit={(e) => void submit(e)}>
        <div className="form-grid-2">
          <label>
            Code
            <input
              className="input"
              value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
              required
            />
          </label>
          <label>
            Name
            <input
              className="input"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              required
            />
          </label>
          <label>
            HSN code
            <input
              className="input"
              value={form.hsn_code}
              onChange={(e) => setForm({ ...form, hsn_code: e.target.value })}
            />
          </label>
          <div className="rate-gst-row span-2">
            <label className="d-flex flex-direction-column gap-1 flex-1">
              <span className="text-muted small d-block">Rate</span>
              <input
                className="input"
                type="number"
                value={form.rate}
                onChange={(e) => setForm({ ...form, rate: Number(e.target.value) })}
              />
            </label>
            <label className="d-flex flex-direction-column gap-1 flex-1">
              <span className="text-muted small d-block">GST %</span>
              <input
                className="input"
                type="number"
                value={form.gst_percent}
                onChange={(e) => setForm({ ...form, gst_percent: Number(e.target.value) })}
              />
            </label>
          </div>
          <label className="span-2 d-flex align-items-center gap-2">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
            Active
          </label>
        </div>
        <div className="span-2 mt-2">
          <button className="btn btn-primary" type="submit">
            {editId ? 'Update' : 'Create'}
          </button>
          {editId && (
            <button type="button" className="btn ms-2" onClick={() => { setEditId(null); setForm({ code: '', name: '', hsn_code: '', rate: 0, gst_percent: 0, sort_order: 0, is_active: true }) }}>
              Cancel
            </button>
          )}
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Name</th>
              <th>HSN</th>
              <th>Rate</th>
              <th>GST%</th>
              <th>Active</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.code}</td>
                <td>{r.name}</td>
                <td>{r.hsn_code || '—'}</td>
                <td>{r.rate}</td>
                <td>{r.gst_percent}</td>
                <td>{r.is_active ? 'Yes' : 'No'}</td>
                <td className="d-flex gap-1">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setEditId(r.id)
                      setForm({
                        code: r.code,
                        name: r.name,
                        hsn_code: r.hsn_code || '',
                        rate: r.rate,
                        gst_percent: r.gst_percent,
                        sort_order: r.sort_order,
                        is_active: r.is_active,
                      })
                    }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    onClick={() => {
                      if (!window.confirm(`Delete product ${r.name}?`)) return
                      void api.delete(`/lodge/products/${r.id}`).then(() => {
                        if (editId === r.id) setEditId(null)
                        void load()
                      })
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
