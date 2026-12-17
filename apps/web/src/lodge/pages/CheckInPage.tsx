import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import { PrintPreview } from '../../components/PrintPreview'
import { WebcamCapture } from '../../components/WebcamCapture'
import { ScannerCapture } from '../../components/ScannerCapture'
import { ImageCropModal } from '../../components/ImageCropModal'
import { printDocumentImage } from '../../lib/printDocument'

type Guest = {
  id: string
  mobile: string
  name: string | null
  address: string | null
  id_card_number: string | null
  email: string | null
  photo_url: string | null
  id_proof_url: string | null
}

type Room = {
  id: string
  room_number: string
  room_type_name: string | null
  base_tariff: number
  ac_tariff: number
  status: string
  floor?: string | null
}

type PaymentMode = { id: string; name: string; code: string }

type BookingOpt = {
  id: string
  booking_number: string
  status: string
  arrival_date: string
  arrival_time: string | null
  departure_date: string
  departure_time: string | null
  advance_total: number
  guest?: Guest | null
  booked_by?: string | null
  email?: string | null
  number_of_adults: number
  number_of_children: number
  rooms: { room_id: string; tariff: number; is_ac: boolean; room_number?: string | null }[]
}

function todayStr() {
  return new Date().toISOString().slice(0, 10)
}

function nowTime() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** Cache-bust media URLs so replaced scans show immediately. */
function mediaSrc(url: string | null | undefined, stamp?: string | number) {
  if (!url) return ''
  const sep = url.includes('?') ? '&' : '?'
  return `${url}${sep}v=${stamp ?? Date.now()}`
}

function dataUrlToFile(dataUrl: string, filename: string): File {
  const [header, data] = dataUrl.split(',', 2)
  const mime = /data:([^;]+)/.exec(header || '')?.[1] || 'image/jpeg'
  const bin = atob(data || '')
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  return new File([bytes], filename, { type: mime })
}

export function CheckInPage() {
  const [searchParams] = useSearchParams()
  const preselectRoom = searchParams.get('room') || ''
  const preselectBooking = searchParams.get('booking') || ''

  const [mobile, setMobile] = useState('')
  const [guest, setGuest] = useState<Guest | null>(null)
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [idCard, setIdCard] = useState('')
  const [email, setEmail] = useState('')
  const [bookedBy, setBookedBy] = useState('')
  const [arrivalDate, setArrivalDate] = useState(todayStr())
  const [arrivalTime, setArrivalTime] = useState(nowTime())
  const [expectedDate, setExpectedDate] = useState(() => {
    const d = new Date()
    d.setDate(d.getDate() + 1)
    return d.toISOString().slice(0, 10)
  })
  const [expectedTime, setExpectedTime] = useState('12:00')
  const [bookingId, setBookingId] = useState('')
  const [bookings, setBookings] = useState<BookingOpt[]>([])
  const [availMsg, setAvailMsg] = useState('')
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
  const [lookupDone, setLookupDone] = useState(false)
  const [isExistingGuest, setIsExistingGuest] = useState(false)
  const [mediaStamp, setMediaStamp] = useState(() => Date.now())
  const [viewDoc, setViewDoc] = useState<{ title: string; url: string } | null>(null)
  const [cropSrc, setCropSrc] = useState<string | null>(null)
  const idFileRef = useRef<HTMLInputElement>(null)
  const photoFileRef = useRef<HTMLInputElement>(null)
  const appliedBookingRef = useRef(false)

  useEffect(() => {
    void (async () => {
      try {
        const [r, pm, bks] = await Promise.all([
          api.get<Room[]>('/lodge/rooms', { status: 'vacant' }),
          api.get<PaymentMode[]>('/payment-modes'),
          api.get<BookingOpt[]>('/lodge/bookings', { status: 'booked' }).catch(() => [] as BookingOpt[]),
        ])
        setRooms(r)
        setPaymentModes(pm)
        setBookings(bks)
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
        if (preselectRoom && r.some((x) => x.id === preselectRoom)) {
          setSelected({ [preselectRoom]: true })
        }
      } catch (e) {
        setError(e instanceof ApiError ? e.message : 'Load failed')
      }
    })()
  }, [preselectRoom])

  useEffect(() => {
    const ids = Object.keys(selected).filter((id) => selected[id])
    if (!ids.length || !arrivalDate || !expectedDate) {
      setAvailMsg('')
      return
    }
    const timer = window.setTimeout(() => {
      void api
        .post<{ ok: boolean; message?: string | null }>('/lodge/room-availability', {
          room_ids: ids,
          from_date: arrivalDate,
          from_time: arrivalTime ? `${arrivalTime}:00` : null,
          to_date: expectedDate,
          to_time: expectedTime ? `${expectedTime}:00` : null,
          exclude_booking_id: bookingId || null,
        })
        .then((res) => setAvailMsg(res.ok ? '' : res.message || 'This stay clashes with a booking'))
        .catch(() => setAvailMsg(''))
    }, 400)
    return () => window.clearTimeout(timer)
  }, [selected, arrivalDate, arrivalTime, expectedDate, expectedTime, bookingId])

  const applyBooking = (id: string) => {
    setBookingId(id)
    const bk = bookings.find((x) => x.id === id)
    if (!bk) return
    const g = bk.guest
    if (g) {
      setGuest(g)
      setMobile(g.mobile)
      setName(g.name || '')
      setAddress(g.address || '')
      setIdCard(g.id_card_number || '')
      setEmail(g.email || '')
      setIsExistingGuest(true)
      setLookupDone(true)
    }
    setBookedBy(bk.booked_by || '')
    setArrivalDate(bk.arrival_date)
    setArrivalTime((bk.arrival_time || '12:00').slice(0, 5))
    setExpectedDate(bk.departure_date)
    setExpectedTime((bk.departure_time || '12:00').slice(0, 5))
    setAdults(bk.number_of_adults || 1)
    setChildren(bk.number_of_children || 0)
    setAdvance(0)
    const sel: Record<string, boolean> = {}
    const t: Record<string, number> = { ...tariffs }
    const ac: Record<string, boolean> = { ...acFlags }
    bk.rooms.forEach((rm) => {
      sel[rm.room_id] = true
      t[rm.room_id] = rm.tariff
      ac[rm.room_id] = !!rm.is_ac
    })
    setSelected(sel)
    setTariffs(t)
    setAcFlags(ac)
  }

  useEffect(() => {
    if (appliedBookingRef.current) return
    if (preselectBooking && bookings.length) {
      appliedBookingRef.current = true
      applyBooking(preselectBooking)
    }
  }, [preselectBooking, bookings])

  const toggleRoom = (id: string) => {
    setSelected((s) => ({ ...s, [id]: !s[id] }))
  }

  const setRoomAc = (id: string, isAc: boolean) => {
    const room = rooms.find((x) => x.id === id)
    if (!room) return
    setAcFlags((a) => ({ ...a, [id]: isAc }))
    const rate = isAc ? Number(room.ac_tariff || room.base_tariff) : Number(room.base_tariff)
    setTariffs((t) => ({ ...t, [id]: rate }))
  }

  const ensureGuest = async (fillDetails = false): Promise<Guest | null> => {
    const m = mobile.trim()
    if (m.length < 5) {
      setError('Enter mobile number first')
      return null
    }
    try {
      const existing = await api.get<Guest | null>(`/lodge/guests/by-mobile/${encodeURIComponent(m)}`)
      const g = existing
        ? existing
        : await api.post<Guest>('/lodge/guests/ensure', { mobile: m })
      setGuest(g)
      setIsExistingGuest(!!existing)
      setMediaStamp(Date.now())
      if (fillDetails && existing) {
        setName(g.name || '')
        setAddress(g.address || '')
        setIdCard(g.id_card_number || '')
        setEmail(g.email || '')
      }
      return g
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not prepare guest for documents')
      return null
    }
  }

  const lookup = async () => {
    setError('')
    setLookupDone(false)
    if (!mobile.trim()) {
      setError('Mobile number is mandatory')
      return
    }
    try {
      const g = await ensureGuest(true)
      if (!g) return
      setLookupDone(true)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Lookup failed')
    }
  }

  // Unlock documents as soon as a mobile number is entered; prepare guest row in the background
  useEffect(() => {
    const m = mobile.trim()
    if (m.length < 10) {
      if (guest && guest.mobile !== m) {
        setGuest(null)
        setLookupDone(false)
        setIsExistingGuest(false)
      }
      return
    }
    if (guest?.mobile === m) return
    const t = window.setTimeout(() => {
      void ensureGuest(true)
    }, 400)
    return () => window.clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mobile])

  const applyGuestDocs = (g: Guest) => {
    setGuest({ ...g })
    setMediaStamp(Date.now())
    setViewDoc(null)
  }

  const resolveGuestId = async (): Promise<string | null> => {
    const m = mobile.trim()
    if (guest?.id && guest.mobile === m) return guest.id
    const g = await ensureGuest(false)
    return g?.id ?? null
  }

  const uploadDataUrl = async (guestId: string, kind: 'photo' | 'id-proof', dataUrl: string) => {
    // Prefer multipart file — large scanner JPEGs as form data_url often fail/ truncate
    const file = dataUrlToFile(dataUrl, `${kind}-${Date.now()}.jpg`)
    return uploadFile(guestId, kind, file)
  }

  const uploadFile = async (guestId: string, kind: 'photo' | 'id-proof', file: File) => {
    const form = new FormData()
    form.append('file', file)
    const token = localStorage.getItem('erp_token')
    const res = await fetch(`/api/v1/lodge/guests/${guestId}/${kind}`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    })
    if (!res.ok) throw new Error('Upload failed')
    return (await res.json()) as Guest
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
    const adultCount = Number.isFinite(adults) ? adults : 0
    const childCount = Number.isFinite(children) ? Math.max(0, children) : 0
    if (adultCount < 1) {
      setError('Adults is required (at least 1)')
      return
    }
    if (childCount < 0 || Number.isNaN(childCount)) {
      setError('Children is required')
      return
    }
    setBusy(true)
    try {
      const res = await api.post<{
        stay: { guest: Guest; id: string }
        receipt_html: string | null
      }>('/lodge/check-in', {
        mobile: mobile.trim(),
        name: name || null,
        address: address || null,
        id_card_number: idCard || null,
        email: email || null,
        booked_by: bookedBy || null,
        arrival_date: arrivalDate,
        arrival_time: arrivalTime ? `${arrivalTime}:00` : null,
        number_of_guests: adultCount + childCount,
        number_of_adults: adultCount,
        number_of_children: childCount,
        rooms: roomIds.map((id) => ({
          room_id: id,
          tariff: tariffs[id],
          is_ac: !!acFlags[id],
        })),
        expected_checkout_date: expectedDate || null,
        expected_checkout_time: expectedTime ? `${expectedTime}:00` : null,
        booking_id: bookingId || null,
        advance_amount: Number(advance) || 0,
        payment_mode_id: paymentModeId || null,
      })
      setGuest(res.stay.guest)
      if (res.receipt_html) setReceiptHtml(res.receipt_html)
      else alert('Checked in successfully.')
      const r = await api.get<Room[]>('/lodge/rooms', { status: 'vacant' })
      setRooms(r)
      setSelected({})
      setAdvance(0)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Check-in failed')
    } finally {
      setBusy(false)
    }
  }

  const savePhoto = async (dataUrl: string) => {
    const id = await resolveGuestId()
    if (!id) {
      setError('Enter mobile number to attach photo')
      return
    }
    try {
      applyGuestDocs(await uploadDataUrl(id, 'photo', dataUrl))
    } catch {
      setError('Photo upload failed')
    }
  }

  const saveIdProof = async (dataUrl: string) => {
    const id = await resolveGuestId()
    if (!id) {
      setError('Enter mobile number to attach ID proof')
      return
    }
    try {
      applyGuestDocs(await uploadDataUrl(id, 'id-proof', dataUrl))
      setCropSrc(null)
    } catch {
      setError('ID scan failed — try Scan ID again or Upload scanned ID')
    }
  }

  /** Open crop editor before saving ID (scan / import / upload). */
  const beginIdCrop = (dataUrl: string) => {
    setError('')
    setCropSrc(dataUrl)
  }

  const onFile = async (kind: 'photo' | 'id-proof', file: File | null) => {
    if (!file) return
    if (kind === 'id-proof') {
      const reader = new FileReader()
      reader.onload = () => {
        const result = reader.result
        if (typeof result === 'string') beginIdCrop(result)
      }
      reader.onerror = () => setError('Could not read ID image')
      reader.readAsDataURL(file)
      return
    }
    const id = await resolveGuestId()
    if (!id) return
    try {
      applyGuestDocs(await uploadFile(id, kind, file))
    } catch {
      setError('Photo upload failed')
    }
  }

  const selectedCount = Object.values(selected).filter(Boolean).length
  const docsEnabled = mobile.trim().length >= 10
  const photoSrc = mediaSrc(guest?.photo_url, mediaStamp)
  const idSrc = mediaSrc(guest?.id_proof_url, mediaStamp)

  return (
    <div className="page checkin-page">
      <div className="page-header compact">
        <div>
          <h1>Room Check-In</h1>
          <p className="text-muted mb-0 small">
            Mobile is mandatory · expected checkout is used to block clashes with future bookings
          </p>
        </div>
      </div>
      {error && <div className="error-banner">{error}</div>}

      <div className="checkin-layout">
        <form className="panel checkin-form" onSubmit={(e) => void onSubmit(e)}>
          {bookings.length > 0 && (
            <label className="ci-field ci-span-full">
              <span>Check in from booking</span>
              <select
                className="input input-sm"
                value={bookingId}
                onChange={(e) => {
                  const v = e.target.value
                  if (!v) {
                    setBookingId('')
                    return
                  }
                  applyBooking(v)
                }}
              >
                <option value="">Walk-in (no prior booking)</option>
                {bookings.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.booking_number} · {b.guest?.name || b.guest?.mobile} · {b.arrival_date}{' '}
                    {(b.arrival_time || '').slice(0, 5)} → {b.departure_date} {(b.departure_time || '').slice(0, 5)}
                    {b.advance_total ? ` · adv ₹${b.advance_total}` : ''}
                  </option>
                ))}
              </select>
              {bookingId ? (
                <span className="ci-hint">
                  Booking advance will be adjusted on this check-in and the booking will be closed.
                </span>
              ) : null}
            </label>
          )}
          <div className="ci-grid">
            <label className="ci-field ci-mobile">
              <span>
                Mobile <span className="req">*</span>
              </span>
              <div className="ci-inline">
                <input
                  className="input input-sm"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  required
                  inputMode="tel"
                  placeholder="10-digit mobile"
                  autoFocus
                />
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
              <textarea
                className="input address-area"
                rows={6}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Address line 1&#10;Address line 2&#10;Address line 3&#10;Address line 4"
              />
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
              <span>
                Adults <span className="req">*</span>
              </span>
              <input
                className="input input-sm"
                type="number"
                min={1}
                value={adults}
                onChange={(e) => setAdults(Number(e.target.value))}
                required
              />
            </label>
            <label className="ci-field">
              <span>
                Children <span className="req">*</span>
              </span>
              <input
                className="input input-sm"
                type="number"
                min={0}
                value={children}
                onChange={(e) => setChildren(Number(e.target.value))}
                required
              />
            </label>
            <label className="ci-field">
              <span>Arrival date</span>
              <input
                className="input input-sm"
                type="date"
                value={arrivalDate}
                onChange={(e) => setArrivalDate(e.target.value)}
                required
              />
            </label>
            <label className="ci-field">
              <span>Arrival time</span>
              <input
                className="input input-sm"
                type="time"
                value={arrivalTime}
                onChange={(e) => setArrivalTime(e.target.value)}
              />
            </label>
            <label className="ci-field">
              <span>Expected checkout date</span>
              <input
                className="input input-sm"
                type="date"
                value={expectedDate}
                onChange={(e) => setExpectedDate(e.target.value)}
              />
            </label>
            <label className="ci-field">
              <span>Expected checkout time</span>
              <input
                className="input input-sm"
                type="time"
                value={expectedTime}
                onChange={(e) => setExpectedTime(e.target.value)}
              />
            </label>
            <label className="ci-field">
              <span>Advance</span>
              <input
                className="input input-sm"
                type="number"
                min={0}
                value={advance}
                onChange={(e) => setAdvance(Number(e.target.value))}
              />
            </label>
            <label className="ci-field">
              <span>Payment</span>
              <select
                className="input input-sm"
                value={paymentModeId}
                onChange={(e) => setPaymentModeId(e.target.value)}
              >
                <option value="">—</option>
                {paymentModes.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {lookupDone && (
            <p className="ci-hint">
              {isExistingGuest
                ? 'Existing guest loaded — documents shown on the right.'
                : 'New guest — fill details and scan ID on the right.'}
            </p>
          )}

          <div className="ci-rooms-head">
            <h3>Available rooms</h3>
            <span className="ci-hint">{selectedCount} selected</span>
          </div>
          {availMsg && <div className="error-banner">{availMsg}</div>}
          <div className="ci-room-board">
            {rooms.map((r) => {
              const on = !!selected[r.id]
              const isAc = !!acFlags[r.id]
              return (
                <div key={r.id} className={`ci-room-pick ${on ? 'on' : ''}`}>
                  <button type="button" className="ci-room-btn" onClick={() => toggleRoom(r.id)}>
                    <strong>#{r.room_number}</strong>
                    <span>{r.room_type_name}</span>
                    <em>
                      Non-AC ₹{Number(r.base_tariff).toLocaleString('en-IN')} · AC ₹
                      {Number(r.ac_tariff || r.base_tariff).toLocaleString('en-IN')}
                    </em>
                  </button>
                  {on && (
                    <div className="ci-room-opts">
                      <div className="ci-ac-toggle">
                        <button
                          type="button"
                          className={`btn btn-sm ${!isAc ? 'btn-primary' : ''}`}
                          onClick={() => setRoomAc(r.id, false)}
                        >
                          Non-AC
                        </button>
                        <button
                          type="button"
                          className={`btn btn-sm ${isAc ? 'btn-primary' : ''}`}
                          onClick={() => setRoomAc(r.id, true)}
                        >
                          AC
                        </button>
                      </div>
                      <input
                        className="input input-sm ci-tariff"
                        type="number"
                        value={tariffs[r.id] ?? 0}
                        onChange={(e) => setTariffs((t) => ({ ...t, [r.id]: Number(e.target.value) }))}
                        title="Tariff / unit"
                      />
                    </div>
                  )}
                </div>
              )
            })}
            {rooms.length === 0 && <div className="empty-hint">No vacant rooms</div>}
          </div>

          <div className="ci-actions">
            <button className="btn btn-primary btn-sm" type="submit" disabled={busy}>
              {busy ? 'Saving…' : 'Check In'}
            </button>
          </div>
        </form>

        <aside className="panel guest-side">
          <h3>Guest documents</h3>
          <p className="ci-hint">
            {docsEnabled
              ? isExistingGuest
                ? 'Saved photo / ID shown below. You can scan or upload again to replace.'
                : 'Photo: camera. ID: Scan ID or upload scanned file.'
              : 'Enter mobile number to load / capture documents.'}
          </p>

          <div className={`doc-preview ${docsEnabled ? '' : 'doc-locked'}`}>
            <div className="doc-label">Photo (camera)</div>
            {photoSrc ? (
              <>
                <button
                  type="button"
                  className="doc-thumb-btn"
                  onClick={() => setViewDoc({ title: 'Guest photo', url: photoSrc })}
                >
                  <img key={photoSrc} src={photoSrc} alt="Guest" className="doc-img" />
                </button>
                <div className="doc-actions mt-2">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setViewDoc({ title: 'Guest photo', url: photoSrc })}
                  >
                    View photo
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => printDocumentImage(photoSrc, `${guest?.name || guest?.mobile} — Photo`)}
                  >
                    Print photo
                  </button>
                </div>
              </>
            ) : (
              <div className="empty-hint">{docsEnabled ? 'No photo yet' : 'Enter mobile to unlock'}</div>
            )}
            <div className="doc-actions mt-2">
              <WebcamCapture
                onCapture={(d) => void savePhoto(d)}
                label="Open camera"
                facingMode="user"
                disabled={!docsEnabled}
              />
              <button
                type="button"
                className="btn btn-sm"
                disabled={!docsEnabled}
                onClick={() => photoFileRef.current?.click()}
              >
                Upload file
              </button>
              <input
                ref={photoFileRef}
                type="file"
                accept="image/*"
                capture="user"
                hidden
                disabled={!docsEnabled}
                onChange={(e) => {
                  void onFile('photo', e.target.files?.[0] ?? null)
                  e.target.value = ''
                }}
              />
            </div>
          </div>

          <div className={`doc-preview mt-3 ${docsEnabled ? '' : 'doc-locked'}`}>
            <div className="doc-label">ID proof (scanner)</div>
            {idSrc ? (
              <>
                <button
                  type="button"
                  className="doc-thumb-btn"
                  onClick={() => setViewDoc({ title: 'ID proof', url: idSrc })}
                >
                  <img key={idSrc} src={idSrc} alt="ID proof" className="doc-img" />
                </button>
                <div className="doc-actions mt-2">
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setViewDoc({ title: 'ID proof', url: idSrc })}
                  >
                    View ID
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={!docsEnabled}
                    onClick={() => beginIdCrop(idSrc)}
                  >
                    Crop ID
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => printDocumentImage(idSrc, `${guest?.name || guest?.mobile} — ID proof`)}
                  >
                    Print ID
                  </button>
                </div>
              </>
            ) : (
              <div className="empty-hint">
                {docsEnabled ? 'No ID proof yet — scan or upload below' : 'Enter mobile to unlock'}
              </div>
            )}
            <div className="doc-actions mt-2 scanner-id-actions">
              <ScannerCapture
                onCapture={beginIdCrop}
                label="Scan ID"
                disabled={!docsEnabled}
              />
              <button
                type="button"
                className="btn btn-sm"
                disabled={!docsEnabled}
                onClick={() => idFileRef.current?.click()}
              >
                Upload scanned ID
              </button>
              <input
                ref={idFileRef}
                type="file"
                accept="image/*"
                hidden
                disabled={!docsEnabled}
                onChange={(e) => {
                  void onFile('id-proof', e.target.files?.[0] ?? null)
                  e.target.value = ''
                }}
              />
            </div>
          </div>
        </aside>
      </div>

      {cropSrc && (
        <ImageCropModal
          src={cropSrc}
          title="Crop ID proof"
          onCancel={() => setCropSrc(null)}
          onApply={(cropped) => void saveIdProof(cropped)}
        />
      )}

      {viewDoc && (
        <div className="doc-lightbox" role="dialog" aria-modal="true" onClick={() => setViewDoc(null)}>
          <div className="doc-lightbox-inner" onClick={(e) => e.stopPropagation()}>
            <div className="doc-lightbox-head">
              <strong>{viewDoc.title}</strong>
              <button type="button" className="btn btn-sm" onClick={() => setViewDoc(null)}>
                Close
              </button>
            </div>
            <img src={viewDoc.url} alt={viewDoc.title} className="doc-lightbox-img" />
          </div>
        </div>
      )}

      {receiptHtml && (
        <PrintPreview title="Advance Receipt" html={receiptHtml} onClose={() => setReceiptHtml(null)} />
      )}
    </div>
  )
}