import { FormEvent, useEffect, useMemo, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { listAll } from '../billing/paged'

type Mode = 'Create' | 'Modify' | 'Delete'

type UserType = { id: string; code: string; name: string; maps_to_doctor?: boolean; is_active?: boolean }
type Doctor = { id: string; doctor_code?: string; full_name?: string }
type AppUser = {
  id: string
  username?: string | null
  email: string
  full_name: string
  phone?: string | null
  user_type_id?: string | null
  user_type_name?: string | null
  maps_to_doctor?: boolean
  doctor_id?: string | null
  doctor_name?: string | null
  is_active: boolean
  roles?: string[]
}

const EMPTY = {
  username: '',
  email: '',
  fullName: '',
  phone: '',
  password: '',
  confirm: '',
  userTypeId: '',
  doctorId: '',
  isActive: true,
}

export function HospitalUserMasterPage() {
  const [mode, setMode] = useState<Mode>('Create')
  const [users, setUsers] = useState<AppUser[]>([])
  const [types, setTypes] = useState<UserType[]>([])
  const [doctors, setDoctors] = useState<Doctor[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [query, setQuery] = useState('')
  const [form, setForm] = useState(EMPTY)
  const [emailCustom, setEmailCustom] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    const [userRows, typeRows, doctorRows] = await Promise.all([
      api.get<AppUser[]>('/hospital/users', { active_only: false }),
      api.get<UserType[]>('/hospital/user-types'),
      listAll<Doctor>('/hospital/doctors'),
    ])
    setUsers(userRows)
    const active = typeRows.filter((row) => row.is_active !== false)
    setTypes(active)
    setDoctors(doctorRows)
    return active
  }

  useEffect(() => {
    void load()
      .then((active) => {
        setForm((current) => ({ ...current, userTypeId: current.userTypeId || active[0]?.id || '' }))
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  const selected = useMemo(() => users.find((user) => user.id === selectedId) || null, [users, selectedId])
  const selectedType = types.find((row) => row.id === form.userTypeId)
  const needsDoctor = Boolean(selectedType?.maps_to_doctor)

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return users
    return users.filter((user) =>
      [user.full_name, user.username, user.email, user.phone, user.user_type_name, user.doctor_name, ...(user.roles || [])]
        .join(' ')
        .toLowerCase()
        .includes(q),
    )
  }, [users, query])

  function applyUser(user: AppUser) {
    const username = user.username || (user.email.includes('@') ? user.email.split('@')[0] : user.email)
    setSelectedId(user.id)
    setForm({
      username,
      email: user.email || username,
      fullName: user.full_name || '',
      phone: user.phone || '',
      password: '',
      confirm: '',
      userTypeId: user.user_type_id || '',
      doctorId: user.doctor_id || '',
      isActive: user.is_active,
    })
    setEmailCustom((user.email || '').toLowerCase() !== username.toLowerCase())
  }

  function clearForm(typeId = types[0]?.id || '') {
    setSelectedId('')
    setEmailCustom(false)
    setForm({ ...EMPTY, userTypeId: typeId })
  }

  useEffect(() => {
    if (mode === 'Create') {
      clearForm()
      return
    }
    if (selected) applyUser(selected)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  function setUsername(value: string) {
    setForm((current) => ({
      ...current,
      username: value,
      email: emailCustom ? current.email : value,
    }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setOk(null)

    if (mode === 'Delete') {
      if (!selectedId) {
        setError('Select a user')
        return
      }
      const name = selected?.full_name || 'this user'
      if (!window.confirm(`Deactivate ${name}? They will no longer be able to log in.`)) return
      setBusy(true)
      try {
        await api.delete(`/hospital/users/${selectedId}`)
        setOk('User deactivated')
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

    if (!form.fullName.trim() || !form.username.trim()) {
      setError('Full name and user ID are required.')
      return
    }
    if (types.length > 0 && !form.userTypeId) {
      setError('User type is required.')
      return
    }
    if (needsDoctor && !form.doctorId) {
      setError('Doctor is required for this user type.')
      return
    }
    if (mode === 'Create' && !form.password) {
      setError('Password is required for a new user.')
      return
    }
    if (form.password && form.password !== form.confirm) {
      setError('Password and confirm password do not match.')
      return
    }
    if (mode === 'Modify' && !selectedId) {
      setError('Select a user')
      return
    }

    setBusy(true)
    try {
      const payload: Record<string, unknown> = {
        username: form.username.trim(),
        email: form.email.trim() || form.username.trim(),
        full_name: form.fullName.trim(),
        phone: form.phone.trim() || null,
        user_type_id: form.userTypeId || null,
        doctor_id: needsDoctor ? form.doctorId : null,
        is_active: form.isActive,
      }
      if (form.password) payload.password = form.password
      if (mode === 'Modify') {
        await api.patch(`/hospital/users/${selectedId}`, payload)
        setOk('User updated')
      } else {
        await api.post('/hospital/users', payload)
        setOk('User created. They can sign in with the User ID and password.')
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
      <h1>User Addition / Modification</h1>
      <p className="hint">
        User ID can be a short name (for example ram). Email is optional and defaults to the same value. When the user type is a doctor, map exactly one doctor. Each doctor can belong to only one active user.
      </p>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <div className="hms-toolbar">
        <label>Action</label>
        <select
          className="hms-field"
          style={{ width: 140 }}
          value={mode}
          onChange={(e) => {
            setError(null)
            setOk(null)
            setMode(e.target.value as Mode)
          }}
        >
          <option>Create</option>
          <option>Modify</option>
          <option>Delete</option>
        </select>
        <label>Select User</label>
        <select
          className="hms-field"
          style={{ minWidth: 260 }}
          disabled={mode === 'Create'}
          value={selectedId}
          onChange={(e) => {
            const id = e.target.value
            setSelectedId(id)
            const user = users.find((row) => row.id === id)
            if (user) applyUser(user)
            else clearForm()
          }}
        >
          <option value="">—</option>
          {users.map((user) => (
            <option key={user.id} value={user.id}>
              {user.full_name} ({user.username || user.email}){user.is_active ? '' : ' — inactive'}
            </option>
          ))}
        </select>
        <label>Search</label>
        <input
          className="hms-field"
          style={{ width: 220 }}
          placeholder="Name, user ID or doctor"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">User</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Full Name *</label>
            <input
              className="hms-field"
              required={!locked}
              disabled={locked}
              value={form.fullName}
              onChange={(e) => setForm((current) => ({ ...current, fullName: e.target.value }))}
            />
          </div>
          <div className="hms-field-wrap">
            <label>User ID *</label>
            <input
              className="hms-field"
              required={!locked}
              disabled={locked}
              value={form.username}
              placeholder="ram"
              autoComplete="off"
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Email</label>
            <input
              className="hms-field"
              disabled={locked}
              value={form.email}
              placeholder="Same as User ID if blank"
              autoComplete="off"
              onChange={(e) => {
                setEmailCustom(true)
                setForm((current) => ({ ...current, email: e.target.value }))
              }}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Phone</label>
            <input
              className="hms-field"
              disabled={locked}
              value={form.phone}
              onChange={(e) => setForm((current) => ({ ...current, phone: e.target.value }))}
            />
          </div>
          <div className="hms-field-wrap">
            <label>User Type{types.length ? ' *' : ''}</label>
            <select
              className="hms-field"
              required={!locked && types.length > 0}
              disabled={locked}
              value={form.userTypeId}
              onChange={(e) =>
                setForm((current) => ({
                  ...current,
                  userTypeId: e.target.value,
                  doctorId: types.find((row) => row.id === e.target.value)?.maps_to_doctor ? current.doctorId : '',
                }))
              }
            >
              <option value="">—</option>
              {types.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.name}
                  {row.maps_to_doctor ? ' (Doctor)' : ''}
                </option>
              ))}
            </select>
          </div>
          {needsDoctor && (
            <div className="hms-field-wrap">
              <label>Doctor *</label>
              <select
                className="hms-field"
                required={!locked}
                disabled={locked}
                value={form.doctorId}
                onChange={(e) => setForm((current) => ({ ...current, doctorId: e.target.value }))}
              >
                <option value="">— Select doctor —</option>
                {doctors.map((doctor) => (
                  <option key={doctor.id} value={doctor.id}>
                    {doctor.doctor_code ? `${doctor.doctor_code} — ` : ''}
                    {doctor.full_name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="hms-field-wrap">
            <label>Password {mode === 'Create' ? '*' : '(blank keeps current)'}</label>
            <input
              className="hms-field"
              type="password"
              required={mode === 'Create'}
              disabled={locked}
              autoComplete="new-password"
              value={form.password}
              onChange={(e) => setForm((current) => ({ ...current, password: e.target.value }))}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Confirm Password</label>
            <input
              className="hms-field"
              type="password"
              disabled={locked}
              autoComplete="new-password"
              value={form.confirm}
              onChange={(e) => setForm((current) => ({ ...current, confirm: e.target.value }))}
            />
          </div>
          <div className="hms-field-wrap">
            <label>Active</label>
            <select
              className="hms-field"
              disabled={locked}
              value={form.isActive ? 'yes' : 'no'}
              onChange={(e) => setForm((current) => ({ ...current, isActive: e.target.value === 'yes' }))}
            >
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </div>
        </div>
        <div className="hms-actions">
          <button className={`hms-btn ${mode === 'Delete' ? 'hms-btn-danger' : 'hms-btn-primary'}`} type="submit" disabled={busy}>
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
              <th>Name</th>
              <th>User ID</th>
              <th>Email</th>
              <th>Phone</th>
              <th>Type</th>
              <th>Doctor</th>
              <th>Role</th>
              <th>Active</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((user) => (
              <tr
                key={user.id}
                className={user.id === selectedId ? 'active' : ''}
                onClick={() => {
                  applyUser(user)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{user.full_name}</td>
                <td>{user.username || user.email}</td>
                <td>{user.email}</td>
                <td>{user.phone || ''}</td>
                <td>{user.user_type_name || ''}</td>
                <td>{user.doctor_name || ''}</td>
                <td>{(user.roles || []).join(', ')}</td>
                <td>{user.is_active ? 'Y' : 'N'}</td>
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td colSpan={8}>No users.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
