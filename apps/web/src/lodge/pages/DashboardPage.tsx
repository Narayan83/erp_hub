import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, ApiError } from '../../api/client'

type Room = {
  id: string
  room_number: string
  floor: string | null
  room_type_name: string | null
  base_tariff: number
  ac_tariff?: number
  status: string
  guest_name: string | null
  guest_mobile: string | null
  stay_id: string | null
  stay_number: string | null
  next_booking_number?: string | null
  next_booking_start?: string | null
  next_booking_guest?: string | null
}

type Stats = {
  kpis?: { label: string; value: number; money?: boolean }[]
  room_stats?: Record<string, number>
}

type Shortcut = {
  id: string
  menu_code: string
  button_label: string
  sort_order: number
  is_active: boolean
}

const STATUS_FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'occupied', label: 'Occupied' },
  { key: 'vacant', label: 'Available' },
  { key: 'cleaning', label: 'Cleaning' },
  { key: 'maintenance', label: 'Maint.' },
] as const

function statusLabel(status: string) {
  if (status === 'vacant') return 'Available'
  if (status === 'maintenance') return 'Maint.'
  return status
}

export function DashboardPage() {
  const navigate = useNavigate()
  const [rooms, setRooms] = useState<Room[]>([])
  const [stats, setStats] = useState<Stats | null>(null)
  const [shortcuts, setShortcuts] = useState<Shortcut[]>([])
  const [filter, setFilter] = useState<string>('all')
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [selected, setSelected] = useState<Room | null>(null)

  const [companyName, setCompanyName] = useState('Lodge Soft')

  const load = async () => {
    setError('')
    try {
      const [r, s, sc, company] = await Promise.all([
        api.get<Room[]>('/lodge/rooms'),
        api.get<Stats>('/lodge/analytics'),
        api.get<Shortcut[]>('/dashboard/shortcuts', { active_only: 'true' }).catch(() => [] as Shortcut[]),
        api.get<{ name: string }>('/company-profile').catch(() => null),
      ])
      setRooms(r)
      setStats(s)
      setShortcuts(sc.filter((x) => x.is_active !== false))
      if (company?.name) setCompanyName(company.name)
      setSelected((prev) => (prev ? r.find((x) => x.id === prev.id) ?? null : null))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Failed to load dashboard')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const filtered = useMemo(
    () => (filter === 'all' ? rooms : rooms.filter((r) => r.status === filter)),
    [rooms, filter],
  )

  const groupedByType = useMemo(() => {
    const map = new Map<string, Room[]>()
    for (const room of filtered) {
      const key = room.room_type_name || 'Other'
      const list = map.get(key) || []
      list.push(room)
      map.set(key, list)
    }
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]))
  }, [filtered])

  const counts = useMemo(
    () => ({
      all: rooms.length,
      occupied: rooms.filter((r) => r.status === 'occupied').length,
      vacant: rooms.filter((r) => r.status === 'vacant').length,
      cleaning: rooms.filter((r) => r.status === 'cleaning').length,
      maintenance: rooms.filter((r) => r.status === 'maintenance').length,
    }),
    [rooms],
  )

  const setStatus = async (room: Room, status: string) => {
    setBusyId(room.id)
    setError('')
    try {
      await api.patch(`/lodge/rooms/${room.id}/status`, { status })
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Status update failed')
    } finally {
      setBusyId(null)
    }
  }

  const onRoomClick = (room: Room) => {
    setSelected(room)
    if (room.status === 'vacant') {
      navigate(`/room_check_in?room=${encodeURIComponent(room.id)}`)
    }
  }

  const rs = stats?.room_stats

  return (
    <div className="page lodge-dashboard">
      <div className="dash-topbar">
        <div>
          <h1>{companyName}</h1>
          <p className="text-muted mb-0">Room board · click available to check in · hover for details</p>
        </div>
        <div className="dash-topbar-actions">
          <div className="legend">
            <span className="legend-item occupied">Occupied</span>
            <span className="legend-item vacant">Available</span>
            <span className="legend-item dirty">Cleaning / Maint.</span>
          </div>
          <Link className="btn btn-primary btn-sm" to="/room_check_in">
            Check-In
          </Link>
          <button type="button" className="btn btn-sm" onClick={() => void load()}>
            Refresh
          </button>
        </div>
      </div>

      {shortcuts.length > 0 && (
        <div className="dash-shortcuts">
          {shortcuts.map((sc) => (
            <Link key={sc.id || sc.menu_code} className="dash-shortcut" to={`/${sc.menu_code}`}>
              {sc.button_label}
            </Link>
          ))}
          <Link className="dash-shortcut manage" to="/dashboard_shortcuts" title="Manage shortcuts">
            +
          </Link>
        </div>
      )}

      {error && <div className="error-banner">{error}</div>}

      <div className="dash-board-layout">
        <div className="dash-board-main">
          <div className="filter-bar compact">
            {STATUS_FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                className={`btn filter-chip ${filter === f.key ? 'active' : ''}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
                <span className="badge">{counts[f.key as keyof typeof counts]}</span>
              </button>
            ))}
          </div>

          <div className="room-board-by-type">
            {groupedByType.map(([typeName, typeRooms]) => (
              <section key={typeName} className="room-type-section">
                <h3 className="room-type-heading">
                  {typeName}
                  <span className="badge">{typeRooms.length}</span>
                </h3>
                <div className="room-board">
                  {typeRooms.map((room) => (
              <div key={room.id} className="room-block-wrap">
                <button
                  type="button"
                  className={`room-block status-${room.status} ${selected?.id === room.id ? 'selected' : ''}`}
                  onClick={() => onRoomClick(room)}
                >
                  <span className="room-block-no">{room.room_number}</span>
                  <span className="room-block-type">{room.room_type_name || '—'}</span>
                  {room.status === 'occupied' && room.guest_name ? (
                    <span className="room-block-guest">{room.guest_name}</span>
                  ) : (
                    <span className="room-block-status">{statusLabel(room.status)}</span>
                  )}
                </button>
                <div className="room-hover-tip" role="tooltip">
                  <div className="tip-title">Room {room.room_number}</div>
                  <div>{statusLabel(room.status)}</div>
                  <div>{room.room_type_name || '—'}</div>
                  <div>Floor {room.floor || '—'}</div>
                  <div>
                    Non-AC ₹{Number(room.base_tariff).toLocaleString('en-IN')} · AC ₹
                    {Number(room.ac_tariff || room.base_tariff).toLocaleString('en-IN')}
                  </div>
                  {room.status === 'occupied' && (
                    <>
                      <div className="tip-sep" />
                      <div>{room.guest_name || 'Guest'}</div>
                      <div>{room.guest_mobile}</div>
                      {room.stay_number && <div>{room.stay_number}</div>}
                    </>
                  )}
                  {room.status === 'vacant' && <div className="tip-action">Click → Check-In</div>}
                </div>
              </div>
                  ))}
                </div>
              </section>
            ))}
            {filtered.length === 0 && <div className="empty-hint">No rooms in this filter.</div>}
          </div>
        </div>

        <aside className="dash-side-panel">
          <div className="side-detail">
            {selected ? (
              <>
                <h3>Room {selected.room_number}</h3>
                <dl className="side-dl">
                  <div>
                    <dt>Status</dt>
                    <dd>
                      <span className={`status-pill status-${selected.status}`}>
                        {statusLabel(selected.status)}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt>Type</dt>
                    <dd>{selected.room_type_name || '—'}</dd>
                  </div>
                  <div>
                    <dt>Floor</dt>
                    <dd>{selected.floor || '—'}</dd>
                  </div>
                  <div>
                    <dt>Tariff</dt>
                    <dd>
                      Non-AC ₹{Number(selected.base_tariff).toLocaleString('en-IN')}
                      <br />
                      AC ₹{Number(selected.ac_tariff || selected.base_tariff).toLocaleString('en-IN')}
                    </dd>
                  </div>
                  {selected.status === 'occupied' && (
                    <>
                      <div>
                        <dt>Guest</dt>
                        <dd>{selected.guest_name || '—'}</dd>
                      </div>
                      <div>
                        <dt>Mobile</dt>
                        <dd>{selected.guest_mobile || '—'}</dd>
                      </div>
                      <div>
                        <dt>Stay</dt>
                        <dd>{selected.stay_number || '—'}</dd>
                      </div>
                    </>
                  )}
                  {selected.next_booking_start && (
                    <div>
                      <dt>Next booking</dt>
                      <dd>
                        {selected.next_booking_number} {selected.next_booking_start}
                        {selected.next_booking_guest ? ` · ${selected.next_booking_guest}` : ''}
                      </dd>
                    </div>
                  )}
                </dl>
                <div className="side-actions">
                  {selected.status === 'cleaning' && (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={busyId === selected.id}
                      onClick={() => void setStatus(selected, 'vacant')}
                    >
                      Mark Available
                    </button>
                  )}
                  {selected.status === 'vacant' && (
                    <>
                      <Link
                        className="btn btn-sm btn-primary"
                        to={`/room_check_in?room=${encodeURIComponent(selected.id)}`}
                      >
                        Check-In
                      </Link>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busyId === selected.id}
                        onClick={() => void setStatus(selected, 'cleaning')}
                      >
                        Cleaning
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busyId === selected.id}
                        onClick={() => void setStatus(selected, 'maintenance')}
                      >
                        Maintenance
                      </button>
                    </>
                  )}
                  {selected.status === 'maintenance' && (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={busyId === selected.id}
                      onClick={() => void setStatus(selected, 'vacant')}
                    >
                      Ready / Available
                    </button>
                  )}
                  {selected.status === 'occupied' && selected.stay_id && (
                    <Link className="btn btn-sm" to={`/final_bill?stay=${encodeURIComponent(selected.stay_id)}`}>
                      Final Bill
                    </Link>
                  )}
                </div>
              </>
            ) : (
              <p className="empty-hint mb-0">Hover a room for details. Click available → check-in.</p>
            )}
          </div>

          <div className="side-stats">
            <div className="side-stat">
              <span>Total</span>
              <strong>{rs?.total ?? counts.all}</strong>
            </div>
            <div className="side-stat occupied">
              <span>Occupied</span>
              <strong>{rs?.occupied ?? counts.occupied}</strong>
            </div>
            <div className="side-stat vacant">
              <span>Available</span>
              <strong>{rs?.vacant ?? counts.vacant}</strong>
            </div>
            <div className="side-stat dirty">
              <span>Cleaning</span>
              <strong>{rs?.cleaning ?? counts.cleaning}</strong>
            </div>
            <div className="side-stat dirty">
              <span>Maint.</span>
              <strong>{rs?.maintenance ?? counts.maintenance}</strong>
            </div>
            <div className="side-stat">
              <span>Occupancy</span>
              <strong>{rs?.occupancy_pct ?? 0}%</strong>
            </div>
            <div className="side-stat">
              <span>Open stays</span>
              <strong>{rs?.open_stays ?? 0}</strong>
            </div>
            <div className="side-stat">
              <span>In today</span>
              <strong>{rs?.today_checkins ?? 0}</strong>
            </div>
            <div className="side-stat">
              <span>Out today</span>
              <strong>{rs?.today_checkouts ?? 0}</strong>
            </div>
            <div className="side-stat money">
              <span>Collection</span>
              <strong>₹ {Number(rs?.today_collection ?? 0).toLocaleString('en-IN')}</strong>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}