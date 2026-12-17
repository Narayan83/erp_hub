import { useState, type FormEvent } from 'react'
import { api, ApiError } from '../../api/client'

function today() {
  return new Date().toISOString().slice(0, 10)
}

function monthStart() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

export function DailyCollectionReportPage() {
  const [day, setDay] = useState(today())
  const [data, setData] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState('')

  const load = async (e?: FormEvent) => {
    e?.preventDefault()
    setError('')
    try {
      setData(await api.get('/lodge/reports/daily-collection', { day }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  const d = data as {
    date?: string
    advance_total?: number
    bill_total?: number
    balance_collected?: number
    gst_total?: number
    advances?: { receipt_number: string; amount: number; stay_number?: string; guest?: string; mobile?: string }[]
    bills?: { bill_number: string; guest?: string; mobile?: string; total_amount: number; gst_amount: number; balance_amount: number }[]
  } | null

  return (
    <div className="page">
      <h1>Daily Collection Report</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void load(e)}>
        <label>
          Date
          <input className="input" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        <div className="d-flex align-items-end">
          <button type="submit" className="btn btn-primary">
            Load
          </button>
        </div>
      </form>
      {d && (
        <div className="panel mt-3">
          <div className="kpi-grid mb-3">
            <div className="kpi-card">
              <div className="kpi-label">Advances</div>
              <div className="kpi-value">₹ {d.advance_total}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Bills total</div>
              <div className="kpi-value">₹ {d.bill_total}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Balance</div>
              <div className="kpi-value">₹ {d.balance_collected}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">GST</div>
              <div className="kpi-value">₹ {d.gst_total}</div>
            </div>
          </div>
          <h4>Bills</h4>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Bill</th>
                  <th>Guest</th>
                  <th>Mobile</th>
                  <th>Total</th>
                  <th>GST</th>
                  <th>Balance</th>
                </tr>
              </thead>
              <tbody>
                {(d.bills || []).map((b, i) => (
                  <tr key={i}>
                    <td>{b.bill_number}</td>
                    <td>{b.guest}</td>
                    <td>{b.mobile}</td>
                    <td>₹ {b.total_amount}</td>
                    <td>₹ {b.gst_amount}</td>
                    <td>₹ {b.balance_amount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h4 className="mt-3">Advances</h4>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Receipt</th>
                  <th>Stay</th>
                  <th>Guest</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {(d.advances || []).map((a, i) => (
                  <tr key={i}>
                    <td>{a.receipt_number}</td>
                    <td>{a.stay_number}</td>
                    <td>
                      {a.guest} {a.mobile}
                    </td>
                    <td>₹ {a.amount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

export function GstDetailsReportPage() {
  const [dateFrom, setDateFrom] = useState(monthStart())
  const [dateTo, setDateTo] = useState(today())
  const [data, setData] = useState<{
    taxable_total: number
    gst_total: number
    rows: { date: string; bill_number: string; guest?: string; mobile?: string; taxable: number; gst: number; total: number }[]
  } | null>(null)
  const [error, setError] = useState('')

  const load = async (e?: FormEvent) => {
    e?.preventDefault()
    setError('')
    try {
      setData(await api.get('/lodge/reports/gst-details', { date_from: dateFrom, date_to: dateTo }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>GST Details Report</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void load(e)}>
        <label>
          From
          <input className="input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label>
          To
          <input className="input" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        <div className="span-2">
          <button type="submit" className="btn btn-primary">
            Load
          </button>
        </div>
      </form>
      {data && (
        <div className="panel mt-3">
          <p>
            Taxable: <b>₹ {data.taxable_total}</b> · GST: <b>₹ {data.gst_total}</b>
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Bill</th>
                  <th>Guest</th>
                  <th>Mobile</th>
                  <th>Taxable</th>
                  <th>GST</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r, i) => (
                  <tr key={i}>
                    <td>{r.date}</td>
                    <td>{r.bill_number}</td>
                    <td>{r.guest}</td>
                    <td>{r.mobile}</td>
                    <td>₹ {r.taxable}</td>
                    <td>₹ {r.gst}</td>
                    <td>₹ {r.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

export function RoomCollectionReportPage() {
  const [dateFrom, setDateFrom] = useState(monthStart())
  const [dateTo, setDateTo] = useState(today())
  const [data, setData] = useState<{
    total_amount: number
    rows: { room_number: string; nights: number; amount: number; bills: number }[]
  } | null>(null)
  const [error, setError] = useState('')

  const load = async (e?: FormEvent) => {
    e?.preventDefault()
    setError('')
    try {
      setData(await api.get('/lodge/reports/room-collection', { date_from: dateFrom, date_to: dateTo }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Room-wise Collection</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void load(e)}>
        <label>
          From
          <input className="input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label>
          To
          <input className="input" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        <div className="span-2">
          <button type="submit" className="btn btn-primary">
            Load
          </button>
        </div>
      </form>
      {data && (
        <div className="panel mt-3">
          <p>
            Total: <b>₹ {data.total_amount}</b>
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Room</th>
                  <th>Nights</th>
                  <th>Bills</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.room_number}>
                    <td>{r.room_number}</td>
                    <td>{r.nights}</td>
                    <td>{r.bills}</td>
                    <td>₹ {r.amount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

export function DaywiseCollectionReportPage() {
  const [dateFrom, setDateFrom] = useState(monthStart())
  const [dateTo, setDateTo] = useState(today())
  const [data, setData] = useState<{
    total_amount: number
    gst_total: number
    rows: { date: string; bills: number; total_amount: number; gst_amount: number; advance_total: number; balance_amount: number }[]
  } | null>(null)
  const [error, setError] = useState('')

  const load = async (e?: FormEvent) => {
    e?.preventDefault()
    setError('')
    try {
      setData(await api.get('/lodge/reports/daywise-collection', { date_from: dateFrom, date_to: dateTo }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Day-wise Collection</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void load(e)}>
        <label>
          From
          <input className="input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </label>
        <label>
          To
          <input className="input" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </label>
        <div className="span-2">
          <button type="submit" className="btn btn-primary">
            Load
          </button>
        </div>
      </form>
      {data && (
        <div className="panel mt-3">
          <p>
            Total: <b>₹ {data.total_amount}</b> · GST: <b>₹ {data.gst_total}</b>
          </p>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Bills</th>
                  <th>Total</th>
                  <th>GST</th>
                  <th>Advance</th>
                  <th>Balance</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.date}>
                    <td>{r.date}</td>
                    <td>{r.bills}</td>
                    <td>₹ {r.total_amount}</td>
                    <td>₹ {r.gst_amount}</td>
                    <td>₹ {r.advance_total}</td>
                    <td>₹ {r.balance_amount}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}