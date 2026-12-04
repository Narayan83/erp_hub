import { FormEvent, useEffect, useState } from 'react'
import { api } from '../../api/client'
import './billing/hms-master.css'

type Patient = {
  id: string
  patient_no: string
  full_name: string
  gender: string
  age?: string | null
  mobile?: string | null
  phone?: string | null
  contact_address1?: string | null
  is_active: boolean
}

type Page = { items: Patient[]; total: number; page: number }

const PAGE_SIZE = 15

export function PatientListPage() {
  const [rows, setRows] = useState<Patient[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load(nextPage: number, nextSearch: string) {
    setBusy(true)
    setError(null)
    try {
      const data = await api.get<Page>('/hospital/patients', {
        page: nextPage,
        page_size: PAGE_SIZE,
        search: nextSearch.trim() || undefined,
      })
      setRows(data.items || [])
      setTotal(data.total ?? 0)
      setPage(data.page || nextPage)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    void load(1, '')
  }, [])

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const from = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1
  const to = Math.min(page * PAGE_SIZE, total)

  function onSearch(e: FormEvent) {
    e.preventDefault()
    void load(1, search)
  }

  return (
    <div className="hms-page">
      <h1>Patient List</h1>
      {error && <div className="hms-error">{error}</div>}

      <form className="hms-toolbar" onSubmit={onSearch}>
        <input
          className="hms-field"
          style={{ width: 280 }}
          placeholder="Search no / name / mobile"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <button className="hms-btn hms-btn-primary" type="submit" disabled={busy}>
          {busy ? '…' : 'Search'}
        </button>
        <span style={{ color: 'var(--hms-muted)' }}>
          {total} patient{total === 1 ? '' : 's'}
        </span>
      </form>

      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr>
              <th>Patient No</th>
              <th>Name</th>
              <th>Sex</th>
              <th>Age</th>
              <th>Mobile</th>
              <th>Phone</th>
              <th>Village</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ color: 'var(--hms-muted)' }}>
                  {busy ? 'Loading…' : 'No patients found.'}
                </td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id} style={r.is_active ? undefined : { color: 'var(--hms-muted)' }}>
                  <td>{r.patient_no}</td>
                  <td>{r.full_name}</td>
                  <td>{r.gender}</td>
                  <td>{r.age}</td>
                  <td>{r.mobile}</td>
                  <td>{r.phone}</td>
                  <td>{r.contact_address1}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="hms-actions">
        <button className="hms-btn" type="button" disabled={busy || page <= 1} onClick={() => void load(page - 1, search)}>
          Prev
        </button>
        <span style={{ alignSelf: 'center', color: 'var(--hms-muted)' }}>
          Page {page} / {totalPages}
          {total > 0 ? ` · ${from}–${to} of ${total}` : ''}
        </span>
        <button
          className="hms-btn"
          type="button"
          disabled={busy || page >= totalPages}
          onClick={() => void load(page + 1, search)}
        >
          Next
        </button>
      </div>
    </div>
  )
}
