import { ReactNode, useEffect, useRef, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { errMsg, unwrapList } from './hmsShared'

const API_BASE =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '/api/v1'

function authHeaders(): Record<string, string> {
  const t = localStorage.getItem('erp_token')
  return t ? { Authorization: `Bearer ${t}` } : {}
}

/** Authenticated binary GET (PDF / images). */
export async function fetchBlob(path: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}${path.startsWith('/') ? path : `/${path}`}`, {
    headers: authHeaders(),
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const j = JSON.parse(await res.text())
      if (typeof j?.detail === 'string') detail = j.detail
    } catch {
      /* not json */
    }
    throw new Error(detail)
  }
  return res.blob()
}

/** multipart POST — browser sets the boundary header itself. */
export async function uploadForm<T>(path: string, form: FormData): Promise<T> {
  const res = await fetch(`${API_BASE}${path.startsWith('/') ? path : `/${path}`}`, {
    method: 'POST',
    headers: { Accept: 'application/json', ...authHeaders() },
    body: form,
  })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) {
    const detail = data?.detail ?? res.statusText
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return data as T
}

export function Banner({ error, ok }: { error?: string | null; ok?: string | null }) {
  return (
    <>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
    </>
  )
}

export function FieldWrap({
  label,
  required,
  children,
}: {
  label: string
  required?: boolean
  children: ReactNode
}) {
  return (
    <div className="hms-field-wrap">
      <label>
        {label}
        {required ? ' *' : ''}
      </label>
      {children}
    </div>
  )
}

export function Box({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="hms-box">
      <div className="hms-box-title">{title}</div>
      <div style={{ marginTop: 4 }}>{children}</div>
    </div>
  )
}

/** Notice for desktop menus that have no backend endpoint yet. */
export function ApiPendingNotice({ children }: { children: ReactNode }) {
  return (
    <div
      className="hms-box"
      style={{ background: '#fffbeb', borderColor: '#f59e0b', color: '#78350f' }}
    >
      <div className="hms-box-title" style={{ background: '#fffbeb' }}>
        Backend pending
      </div>
      <div style={{ marginTop: 4 }}>{children}</div>
    </div>
  )
}

export type FoundPatient = {
  id: string
  patient_no: string
  full_name: string
  first_name?: string
  middle_name?: string | null
  last_name?: string | null
  mobile?: string | null
}

function patientName(p: FoundPatient): string {
  return (
    p.full_name ||
    [p.first_name, p.middle_name, p.last_name].filter(Boolean).join(' ')
  )
}

/** HMS-styled patient finder. Typing a name, number, or mobile opens a match list. */
export function PatientFind({
  onSelect,
  onClear,
  selected,
  label = 'Patient Id',
}: {
  onSelect: (p: FoundPatient) => void
  onClear?: () => void
  selected?: FoundPatient | null
  label?: string
}) {
  const [q, setQ] = useState(selected?.patient_no || '')
  const [hits, setHits] = useState<FoundPatient[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const req = useRef(0)

  useEffect(() => {
    if (!selected?.id) {
      setQ('')
      setHits([])
      setOpen(false)
      setErr(null)
      setBusy(false)
      return
    }
    setQ(selected.patient_no || '')
    setHits([])
    setOpen(false)
    setErr(null)
  }, [selected?.id, selected?.patient_no])

  useEffect(() => {
    const term = q.trim()
    const showingSelected =
      !!selected && term.toLowerCase() === (selected.patient_no || '').toLowerCase()
    if (!term || showingSelected) {
      req.current += 1
      setHits([])
      setOpen(false)
      setErr(null)
      setBusy(false)
      return
    }
    const id = ++req.current
    setBusy(true)
    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const rows = unwrapList<FoundPatient>(
            await api.get<unknown>('/hospital/patients', { search: term, page: 1, page_size: 15 }),
          )
          if (id !== req.current) return
          setHits(rows)
          setOpen(true)
          setActive(0)
          setErr(rows.length ? null : 'Patient not found')
        } catch (ex) {
          if (id !== req.current) return
          setHits([])
          setOpen(false)
          setErr(errMsg(ex))
        } finally {
          if (id === req.current) setBusy(false)
        }
      })()
    }, 250)
    return () => window.clearTimeout(timer)
  }, [q, selected?.id, selected?.patient_no])

  function pick(p: FoundPatient) {
    onSelect(p)
    setQ(p.patient_no || '')
    setHits([])
    setOpen(false)
    setErr(null)
  }

  function editQuery(value: string) {
    setQ(value)
    const term = value.trim().toLowerCase()
    if (selected && term !== (selected.patient_no || '').toLowerCase()) onClear?.()
  }

  return (
    <div>
      <div className="hms-toolbar" style={{ marginBottom: 4 }}>
        <label>{label}</label>
        <div className="hms-patient-find">
          <input
            className="hms-field"
            style={{ width: 220 }}
            placeholder="Patient no / name / mobile"
            value={q}
            autoComplete="off"
            role="combobox"
            aria-expanded={open}
            onChange={(e) => editQuery(e.target.value)}
            onFocus={() => {
              if (hits.length) setOpen(true)
            }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                setOpen(true)
                setActive((i) => Math.min(i + 1, Math.max(hits.length - 1, 0)))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setActive((i) => Math.max(i - 1, 0))
              } else if (e.key === 'Enter') {
                e.preventDefault()
                e.stopPropagation()
                if (open && hits[active]) pick(hits[active])
              } else if (e.key === 'Escape') {
                setOpen(false)
              }
            }}
          />
          {open && hits.length > 0 && (
            <ul className="hms-patient-find-list" role="listbox">
              {hits.map((p, i) => (
                <li key={p.id} role="option" aria-selected={i === active}>
                  <button
                    type="button"
                    className={i === active ? 'active' : ''}
                    onMouseDown={(e) => e.preventDefault()}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => pick(p)}
                  >
                    <b>{p.patient_no}</b>
                    <span>{patientName(p)}</span>
                    {p.mobile ? <em>{p.mobile}</em> : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {busy && <span className="hint">Searching…</span>}
        {selected && (
          <strong>
            {selected.patient_no} — {patientName(selected)}
          </strong>
        )}
      </div>
      {err && <div className="hms-error">{err}</div>}
    </div>
  )
}
