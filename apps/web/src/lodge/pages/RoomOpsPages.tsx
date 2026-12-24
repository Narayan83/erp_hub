import { useEffect, useState, type FormEvent } from 'react'
import { api, ApiError } from '../../api/client'
import { PrintPreview } from '../../components/PrintPreview'
import { printDocumentImage } from '../../lib/printDocument'

type Stay = {
  id: string
  stay_number: string
  status: string
  guest?: { name: string | null; mobile: string } | null
  rooms: {
    id: string
    room_id: string
    room_number: string | null
    room_type_name: string | null
    tariff: number
    is_active: boolean
    from_date: string
  }[]
  advance_total: number
}

type Room = { id: string; room_number: string; status: string; base_tariff: number; room_type_name: string | null }
type PaymentMode = { id: string; name: string; code: string }

function StayPicker({
  stays,
  value,
  onChange,
}: {
  stays: Stay[]
  value: string
  onChange: (id: string) => void
}) {
  return (
    <label>
      Open stay
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)} required>
        <option value="">Select stay…</option>
        {stays.map((s) => (
          <option key={s.id} value={s.id}>
            {s.stay_number} — {s.guest?.name || s.guest?.mobile} (₹{s.advance_total} adv)
          </option>
        ))}
      </select>
    </label>
  )
}

export function AdditionalAdvancePage() {
  const [stays, setStays] = useState<Stay[]>([])
  const [stayId, setStayId] = useState('')
  const [amount, setAmount] = useState(0)
  const [modes, setModes] = useState<PaymentMode[]>([])
  const [modeId, setModeId] = useState('')
  const [remarks, setRemarks] = useState('')
  const [error, setError] = useState('')
  const [receipt, setReceipt] = useState<string | null>(null)

  useEffect(() => {
    void (async () => {
      const [s, m] = await Promise.all([
        api.get<Stay[]>('/lodge/stays', { status: 'open' }),
        api.get<PaymentMode[]>('/accounts/payment-modes'),
      ])
      setStays(s)
      setModes(m)
      const cash = m.find((x) => x.code === 'CASH')
      if (cash) setModeId(cash.id)
    })()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const res = await api.post<{ receipt_html: string }>('/lodge/advances', {
        stay_id: stayId,
        amount,
        payment_mode_id: modeId || null,
        remarks: remarks || null,
      })
      setReceipt(res.receipt_html)
      setAmount(0)
      setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Additional Advance</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-stack" onSubmit={(e) => void submit(e)}>
        <StayPicker stays={stays} value={stayId} onChange={setStayId} />
        <label>
          Amount
          <input className="input" type="number" min={1} value={amount} onChange={(e) => setAmount(Number(e.target.value))} required />
        </label>
        <label>
          Payment mode
          <select className="input" value={modeId} onChange={(e) => setModeId(e.target.value)}>
            {modes.map((m) => (
              <option key={m.id} value={m.id}>{m.name}</option>
            ))}
          </select>
        </label>
        <label>
          Remarks
          <input className="input" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
        </label>
        <button className="btn btn-primary" type="submit">Collect &amp; Preview Receipt</button>
      </form>
      {receipt && <PrintPreview title="Advance Receipt" html={receipt} onClose={() => setReceipt(null)} />}
    </div>
  )
}

export function RoomChangePage() {
  return <RoomSwapPage mode="change" title="Room Change" hint="Swap room without changing tariff period (e.g. dirty room)." />
}

export function RoomShiftPage() {
  return <RoomSwapPage mode="shift" title="Room Shifting" hint="Shift to another room/tariff from a date — billed by period in final bill." />
}

function RoomSwapPage({ mode, title, hint }: { mode: 'change' | 'shift'; title: string; hint: string }) {
  const [stays, setStays] = useState<Stay[]>([])
  const [stayId, setStayId] = useState('')
  const [stayRoomId, setStayRoomId] = useState('')
  const [rooms, setRooms] = useState<Room[]>([])
  const [newRoomId, setNewRoomId] = useState('')
  const [shiftDate, setShiftDate] = useState(new Date().toISOString().slice(0, 10))
  const [tariff, setTariff] = useState<number | ''>('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')

  useEffect(() => {
    void (async () => {
      setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
      setRooms(await api.get<Room[]>('/lodge/rooms'))
    })()
  }, [])

  const stay = stays.find((s) => s.id === stayId)
  const activeRooms = stay?.rooms.filter((r) => r.is_active) ?? []
  const vacant = rooms.filter((r) => r.status === 'vacant' || r.status === 'cleaning')

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setMsg('')
    try {
      if (mode === 'change') {
        await api.post('/lodge/room-change', {
          stay_room_id: stayRoomId,
          new_room_id: newRoomId,
          notes: notes || null,
        })
      } else {
        await api.post('/lodge/room-shift', {
          stay_room_id: stayRoomId,
          new_room_id: newRoomId,
          shift_date: shiftDate,
          new_tariff: tariff === '' ? null : Number(tariff),
          notes: notes || null,
        })
      }
      setMsg('Saved successfully')
      setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
      setRooms(await api.get<Room[]>('/lodge/rooms'))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>{title}</h1>
      <p className="text-muted">{hint}</p>
      {error && <div className="error-banner">{error}</div>}
      {msg && <div className="success-banner">{msg}</div>}
      <form className="panel form-stack" onSubmit={(e) => void submit(e)}>
        <StayPicker stays={stays} value={stayId} onChange={(id) => { setStayId(id); setStayRoomId('') }} />
        <label>
          Current room
          <select className="input" value={stayRoomId} onChange={(e) => setStayRoomId(e.target.value)} required>
            <option value="">Select…</option>
            {activeRooms.map((r) => (
              <option key={r.id} value={r.id}>#{r.room_number} · {r.room_type_name} · ₹{r.tariff}</option>
            ))}
          </select>
        </label>
        <label>
          New room
          <select className="input" value={newRoomId} onChange={(e) => {
            setNewRoomId(e.target.value)
            const rr = rooms.find((x) => x.id === e.target.value)
            if (rr && mode === 'shift') setTariff(rr.base_tariff)
          }} required>
            <option value="">Select…</option>
            {vacant.map((r) => (
              <option key={r.id} value={r.id}>#{r.room_number} · {r.room_type_name} · {r.status}</option>
            ))}
          </select>
        </label>
        {mode === 'shift' && (
          <>
            <label>
              Shift date
              <input className="input" type="date" value={shiftDate} onChange={(e) => setShiftDate(e.target.value)} required />
            </label>
            <label>
              New tariff / night
              <input className="input" type="number" value={tariff} onChange={(e) => setTariff(e.target.value === '' ? '' : Number(e.target.value))} />
            </label>
          </>
        )}
        <label>
          Notes
          <input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <button className="btn btn-primary" type="submit">Save</button>
      </form>
    </div>
  )
}

export function RoomClosePage() {
  const [stays, setStays] = useState<Stay[]>([])
  const [stayId, setStayId] = useState('')
  const [selectedRooms, setSelectedRooms] = useState<Record<string, boolean>>({})
  const [closeDate, setCloseDate] = useState(new Date().toISOString().slice(0, 10))
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')

  useEffect(() => {
    void api.get<Stay[]>('/lodge/stays', { status: 'open' }).then(setStays)
  }, [])

  const stay = stays.find((s) => s.id === stayId)
  const activeRooms = stay?.rooms.filter((r) => r.is_active) ?? []
  const picked = Object.keys(selectedRooms).filter((id) => selectedRooms[id])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setMsg('')
    if (!picked.length) {
      setError('Select at least one room')
      return
    }
    try {
      await api.post('/lodge/room-close', {
        stay_room_ids: picked,
        close_date: closeDate,
        notes: notes || null,
      })
      setMsg(
        picked.length === 1
          ? 'Room checked out — moved to cleaning. Final bill not done; other rooms on this stay remain open.'
          : `${picked.length} rooms checked out — moved to cleaning. Final bill can be done later.`,
      )
      setSelectedRooms({})
      setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Partial Room Check-Out</h1>
      <p className="text-muted">
        Vacate one or more rooms for a party that booked several rooms. The stay stays open until you make the
        final bill.
      </p>
      {error && <div className="error-banner">{error}</div>}
      {msg && <div className="success-banner">{msg}</div>}
      <form className="panel form-stack" onSubmit={(e) => void submit(e)}>
        <StayPicker
          stays={stays}
          value={stayId}
          onChange={(id) => {
            setStayId(id)
            setSelectedRooms({})
          }}
        />
        <div>
          <span>Rooms to check out</span>
          <div className="ci-room-board mt-2">
            {activeRooms.map((r) => (
              <label key={r.id} className={`ci-room-pick ${selectedRooms[r.id] ? 'on' : ''}`}>
                <input
                  type="checkbox"
                  checked={!!selectedRooms[r.id]}
                  onChange={(e) => setSelectedRooms((s) => ({ ...s, [r.id]: e.target.checked }))}
                />{' '}
                #{r.room_number}
              </label>
            ))}
            {stayId && activeRooms.length === 0 && <div className="empty-hint">No occupied rooms on this stay</div>}
          </div>
        </div>
        <label>
          Close date
          <input className="input" type="date" value={closeDate} onChange={(e) => setCloseDate(e.target.value)} />
        </label>
        <label>
          Notes
          <input className="input" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <button className="btn btn-primary" type="submit" disabled={!picked.length}>
          Check out selected rooms
        </button>
      </form>
    </div>
  )
}

export function OpenStaysPage() {
  const [stays, setStays] = useState<Stay[]>([])
  useEffect(() => {
    void api.get<Stay[]>('/lodge/stays', { status: 'open' }).then(setStays)
  }, [])
  return (
    <div className="page">
      <h1>Open Stays</h1>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Stay</th>
              <th>Guest</th>
              <th>Mobile</th>
              <th>Rooms</th>
              <th>Advance</th>
            </tr>
          </thead>
          <tbody>
            {stays.map((s) => (
              <tr key={s.id}>
                <td>{s.stay_number}</td>
                <td>{s.guest?.name}</td>
                <td>{s.guest?.mobile}</td>
                <td>{s.rooms.filter((r) => r.is_active).map((r) => r.room_number).join(', ')}</td>
                <td>₹ {s.advance_total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function GuestLookupPage() {
  const [mobile, setMobile] = useState('')
  const [guest, setGuest] = useState<{
    name: string | null
    mobile: string
    address: string | null
    id_card_number: string | null
    email: string | null
    photo_url: string | null
    id_proof_url: string | null
  } | null>(null)
  const [error, setError] = useState('')

  const lookup = async () => {
    setError('')
    try {
      const g = await api.get<typeof guest>(`/lodge/guests/by-mobile/${encodeURIComponent(mobile.trim())}`)
      setGuest(g)
      if (!g) setError('Guest not found')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Guest Lookup</h1>
      {error && <div className="error-banner">{error}</div>}
      <div className="panel d-flex gap-2">
        <input className="input" placeholder="Mobile" value={mobile} onChange={(e) => setMobile(e.target.value)} />
        <button type="button" className="btn btn-primary" onClick={() => void lookup()}>Lookup</button>
      </div>
      {guest && (
        <div className="checkin-layout mt-3">
          <div className="panel">
            <p><b>Name:</b> {guest.name}</p>
            <p><b>Mobile:</b> {guest.mobile}</p>
            <p><b>ID:</b> {guest.id_card_number}</p>
            <p><b>Address:</b> {guest.address}</p>
            <p><b>Email:</b> {guest.email}</p>
          </div>
          <div className="panel">
            {guest.photo_url && (
              <>
                <img src={guest.photo_url} alt="" className="doc-img" />
                <button
                  type="button"
                  className="btn mt-2"
                  onClick={() => printDocumentImage(guest.photo_url!, `${guest.name || guest.mobile} — Photo`)}
                >
                  Print photo
                </button>
              </>
            )}
            {guest.id_proof_url && (
              <>
                <img src={guest.id_proof_url} alt="" className="doc-img mt-2" />
                <button
                  type="button"
                  className="btn btn-primary mt-2"
                  onClick={() => printDocumentImage(guest.id_proof_url!, `${guest.name || guest.mobile} — ID proof`)}
                >
                  Print ID
                </button>
              </>
            )}
            {!guest.photo_url && !guest.id_proof_url && (
              <div className="empty-hint">No documents on file</div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}