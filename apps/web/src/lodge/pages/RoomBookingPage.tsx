import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import { PrintPreview } from '../../components/PrintPreview'

type Guest = {
  id: string
  mobile: string
  name: string | null
  address: string | null
  id_card_number: string | null
  email: string | null
}

type Room = {
  id: string
  room_number: string
  room_type_name: string | null
  base_tariff: number
  ac_tariff: number
  status: string
  next_booking_number?: string | null
  next_booking_start?: string | null
}

type PaymentMode = { id: string; name: string; code: string }

type BookingRow = {
  id: string
  booking_number: string
  status: string
  arrival_date: string
  arrival_time: string | null
  departure_date: string
  departure_time: string | null
  advance_total: number
  guest?: Guest | null
  rooms: { room_number?: string | null; tariff: number }[]
}

function todayStr() {
  return new Date().toISOString().slice(0, 10)
}

function nowTime() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function addDays(iso: string, days: number) {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

export function RoomBookingPage() {
  const [mobile, setMobile] = useState('')
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [idCard, setIdCard] = useState('')
  const [email, setEmail] = useState('')
  const [bookedBy, setBookedBy] = useState('')
  const [arrivalDate, setArrivalDate] = useState(addDays(todayStr(), 1))
  const [arrivalTime, setArrivalTime] = useState(nowTime())
  const [departureDate, setDepartureDate] = useState(addDays(todayStr(), 2))
  const [departureTime, setDepartureTime] = useState('12:00')
  const [adults, setAdults] = useState(1)
  const [children, setChildren] = useState(0)
  const [rooms, setRooms] = useState<Room[]>([])
  const [selected, setSelected] = useState<Record<string, boolean>>({})
  const [tariffs, setTariffs] = useState<Record<string, number>>({})
  const [acFlags, setAcFlags] = useState<Record<string, boolean>>({})
  const [advance, setAdvance] = useState(0)
  const [paymentModes, setPaymentModes] = useState<PaymentMode[]>([])
  const [paymentModeId, setPaymentModeId] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [receiptHtml, setReceiptHtml] = useState<string | null>(null)
  const [availMsg, setAvailMsg] = useState('')
  const [rows, setRows] = useState<BookingRow[]>([])

  const loadBookings = async () => {
    setRows(await api.get<BookingRow[]>('/lodge/bookings', { status: 'booked' }))
  }

  useEffect(() => {
    void (async () => {
      try {
        const [r, pm] = await Promise.all([
          api.get<Room[]>('/lodge/rooms'),
          api.get<PaymentMode[]>('/accounts/payment-modes'),
        ])
        setRooms(r)
        setPaymentModes(pm)
        const cash = pm.find((p) => p.code === 'CASH')
        if (cash) setPaymentModeId(cash.id)
        const t: Record<string, number> = {}
        const ac: Record<string, boolean> = {}
        r.forEach((x) => {
          t[x.id] = x.base_tariff
          ac[x.id] = false
        })
        setTariffs(t)
        setAcFlags(ac)
        await loadBookings()
      } catch (e) {
        setError(e instanceof ApiError ? e.message : 'Load failed')
      }
    })()
  }, [])

  useEffect(() => {
    const ids = Object.keys(selected).filter((id) => selected[id])
    if (!ids.length || !arrivalDate || !departureDate) {
      setAvailMsg('')
      return
    }
    const timer = window.setTimeout(() => {
      void api
        .post<{ ok: boolean; message?: string | null }>('/lodge/room-availability', {
          room_ids: ids,
          from_date: arrivalDate,
          from_time: arrivalTime ? `${arrivalTime}:00` : null,
          to_date: departureDate,
          to_time: departureTime ? `${departureTime}:00` : null,
        })
        .then((res) => setAvailMsg(res.ok ? '' : res.message || 'These rooms are already booked for this time'))
        .catch(() => setAvailMsg(''))
    }, 400)
    return () => window.clearTimeout(timer)
  }, [selected, arrivalDate, arrivalTime, departureDate, departureTime])

  const lookup = async () => {
    setError('')
    try {
      const g = await api.get<Guest | null>(`/lodge/guests/by-mobile/${encodeURIComponent(mobile.trim())}`)
      if (g) {
        setName(g.name || '')
        setAddress(g.address || '')
        setIdCard(g.id_card_number || '')
        setEmail(g.email || '')
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Lookup failed')
    }
  }

  const setRoomAc = (id: string, isAc: boolean) => {
    const room = rooms.find((x) => x.id === id)
    if (!room) return
    setAcFlags((a) => ({ ...a, [id]: isAc }))
    const rate = isAc ? Number(room.ac_tariff || room.base_tariff) : Number(room.base_tariff)
    setTariffs((t) => ({ ...t, [id]: rate }))
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    const roomIds = Object.keys(selected).filter((id) => selected[id])
    if (!mobile.trim()) {
      setError('Mobile number is mandatory')
      return
    }
    if (roomIds.length === 0) {
      setError('Select at least one room')
      return
    }
    if (!arrivalDate || !departureDate) {
      setError('Arrival and departure date/time are required')
      return
    }
    if (availMsg) {
      setError(availMsg)
      return
    }
    setBusy(true)
    try {
      const res = await api.post<{ receipt_html: string | null; booking: BookingRow }>('/lodge/bookings', {
        mobile: mobile.trim(),
        name: name || null,
        address: address || null,
        id_card_number: idCard || null,
        email: email || null,
        booked_by: bookedBy || null,
        arrival_date: arrivalDate,
        arrival_time: arrivalTime ? `${arrivalTime}:00` : null,
        departure_date: departureDate,
        departure_time: departureTime ? `${departureTime}:00` : null,
        number_of_guests: adults + Math.max(0, children),
        number_of_adults: adults,
        number_of_children: Math.max(0, children),
        rooms: roomIds.map((id) => ({
          room_id: id,
          tariff: tariffs[id],
          is_ac: !!acFlags[id],
        })),
        advance_amount: Number(advance) || 0,
        payment_mode_id: paymentModeId || null,
      })
      if (res.receipt_html) setReceiptHtml(res.receipt_html)
      else alert(`Booking ${res.booking.booking_number} saved.`)
      setSelected({})
      setAdvance(0)
      await loadBookings()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Booking failed')
    } finally {
      setBusy(false)
    }
  }

  const cancelBooking = async (id: string) => {
    if (!confirm('Cancel this booking?')) return
    setError('')
    try {
      await api.post(`/lodge/bookings/${id}/cancel`, {})
      await loadBookings()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Cancel failed')
    }
  }

  const selectedCount = Object.values(selected).filter(Boolean).length

  return (
    <div className="page checkin-page">
      <div className="page-header compact">
        <div>
          <h1>Room Booking</h1>
          <p className="text-muted mb-0 small">
            Reserve rooms for a future date and time. Advance is adjusted when the guest checks in.
          </p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}

      <form className="panel checkin-form" onSubmit={(e) => void onSubmit(e)}>
        <div className="ci-grid">
          <label className="ci-field ci-mobile">
            <span>
              Mobile <span className="req">*</span>
            </span>
            <div className="ci-inline">
              <input className="input input-sm" value={mobile} onChange={(e) => setMobile(e.target.value)} required />
              <button type="button" className="btn btn-sm" onClick={() => void lookup()}>
                Lookup
              </button>
            </div>
          </label>
          <label className="ci-field">
            <span>Name</span>
            <input className="input input-sm" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="ci-field">
            <span>ID Card No.</span>
            <input className="input input-sm" value={idCard} onChange={(e) => setIdCard(e.target.value)} />
          </label>
          <label className="ci-field ci-span-full">
            <span>Address</span>
            <textarea className="input address-area" rows={3} value={address} onChange={(e) => setAddress(e.target.value)} />
          </label>
          <label className="ci-field">
            <span>Email</span>
            <input className="input input-sm" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="ci-field">
            <span>Booked by</span>
            <input className="input input-sm" value={bookedBy} onChange={(e) => setBookedBy(e.target.value)} />
          </label>
          <label className="ci-field">
            <span>Adults</span>
            <input className="input input-sm" type="number" min={1} value={adults} onChange={(e) => setAdults(Number(e.target.value))} />
          </label>
          <label className="ci-field">
            <span>Children</span>
            <input className="input input-sm" type="number" min={0} value={children} onChange={(e) => setChildren(Number(e.target.value))} />
          </label>
          <label className="ci-field">
            <span>Arrival date *</span>
            <input className="input input-sm" type="date" value={arrivalDate} onChange={(e) => setArrivalDate(e.target.value)} required />
          </label>
          <label className="ci-field">
            <span>Arrival time *</span>
            <input className="input input-sm" type="time" value={arrivalTime} onChange={(e) => setArrivalTime(e.target.value)} required />
          </label>
          <label className="ci-field">
            <span>Departure date *</span>
            <input className="input input-sm" type="date" value={departureDate} onChange={(e) => setDepartureDate(e.target.value)} required />
          </label>
          <label className="ci-field">
            <span>Departure time *</span>
            <input className="input input-sm" type="time" value={departureTime} onChange={(e) => setDepartureTime(e.target.value)} required />
          </label>
          <label className="ci-field">
            <span>Advance</span>
            <input className="input input-sm" type="number" min={0} value={advance} onChange={(e) => setAdvance(Number(e.target.value))} />
          </label>
          <label className="ci-field">
            <span>Payment</span>
            <select className="input input-sm" value={paymentModeId} onChange={(e) => setPaymentModeId(e.target.value)}>
              <option value="">—</option>
              {paymentModes.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="ci-rooms-head">
          <h3>Rooms</h3>
          <span className="ci-hint">{selectedCount} selected</span>
        </div>
        {availMsg && <div className="error-banner">{availMsg}</div>}
        <div className="ci-room-board">
          {rooms.map((r) => {
            const on = !!selected[r.id]
            const isAc = !!acFlags[r.id]
            return (
              <div key={r.id} className={`ci-room-pick ${on ? 'on' : ''}`}>
                <button type="button" className="ci-room-btn" onClick={() => setSelected((s) => ({ ...s, [r.id]: !s[r.id] }))}>
                  <strong>#{r.room_number}</strong>
                  <span>
                    {r.room_type_name} · {r.status}
                  </span>
                  {r.next_booking_start ? (
                    <em>
                      Next booking {r.next_booking_number} {r.next_booking_start}
                    </em>
                  ) : (
                    <em>
                      Non-AC ₹{Number(r.base_tariff).toLocaleString('en-IN')} · AC ₹
                      {Number(r.ac_tariff || r.base_tariff).toLocaleString('en-IN')}
                    </em>
                  )}
                </button>
                {on && (
                  <div className="ci-room-opts">
                    <div className="ci-ac-toggle">
                      <button type="button" className={`btn btn-sm ${!isAc ? 'btn-primary' : ''}`} onClick={() => setRoomAc(r.id, false)}>
                        Non-AC
                      </button>
                      <button type="button" className={`btn btn-sm ${isAc ? 'btn-primary' : ''}`} onClick={() => setRoomAc(r.id, true)}>
                        AC
                      </button>
                    </div>
                    <input
                      className="input input-sm ci-tariff"
                      type="number"
                      value={tariffs[r.id] ?? 0}
                      onChange={(e) => setTariffs((t) => ({ ...t, [r.id]: Number(e.target.value) }))}
                    />
                  </div>
                )}
              </div>
            )
          })}
        </div>
        <div className="ci-actions">
          <button className="btn btn-primary btn-sm" type="submit" disabled={busy || !!availMsg}>
            {busy ? 'Saving…' : 'Save booking'}
          </button>
        </div>
      </form>

      <div className="panel mt-3">
        <h3>Open bookings</h3>
        <div className="table-wrap">
          <table className="table table-sm">
            <thead>
              <tr>
                <th>Booking</th>
                <th>Guest</th>
                <th>From</th>
                <th>To</th>
                <th>Rooms</th>
                <th>Advance</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((b) => (
                <tr key={b.id}>
                  <td>{b.booking_number}</td>
                  <td>
                    {b.guest?.name || b.guest?.mobile}
                    <div className="ci-hint">{b.guest?.mobile}</div>
                  </td>
                  <td>
                    {b.arrival_date} {(b.arrival_time || '').slice(0, 5)}
                  </td>
                  <td>
                    {b.departure_date} {(b.departure_time || '').slice(0, 5)}
                  </td>
                  <td>{b.rooms.map((r) => r.room_number).join(', ')}</td>
                  <td>₹ {b.advance_total}</td>
                  <td>
                    <Link className="btn btn-sm" to={`/room_check_in?booking=${encodeURIComponent(b.id)}`}>
                      Check in
                    </Link>{' '}
                    <button type="button" className="btn btn-sm" onClick={() => void cancelBooking(b.id)}>
                      Cancel
                    </button>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-hint">
                    No open bookings
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {receiptHtml && <PrintPreview html={receiptHtml} title="Booking advance" onClose={() => setReceiptHtml(null)} />}
    </div>
  )
}