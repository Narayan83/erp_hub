import { FormEvent, useEffect, useMemo, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { fetchBlob } from '../shared/hmsKit'
import { errMsg } from '../shared/hmsShared'

type PatientHit = { id: string; patient_no: string; full_name: string }

type RecordDoc = {
  id: string
  document_date?: string | null
  original_name?: string | null
  source?: string | null
  doctor_name?: string | null
  created_at?: string | null
}

type Props = {
  patientId?: string | null
  patientNo?: string | null
  patientName?: string | null
}

function isImageName(name: string | null | undefined, source: string | null | undefined) {
  const lower = (name || '').toLowerCase()
  return source === 'PAD' || /\.(png|jpe?g|webp|gif|bmp)$/.test(lower)
}

function escapeHtml(value: string) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

export function PatientRecordsViewer({ patientId, patientNo, patientName }: Props) {
  const [query, setQuery] = useState('')
  const [hits, setHits] = useState<PatientHit[]>([])
  const [active, setActive] = useState<PatientHit | null>(
    patientId ? { id: patientId, patient_no: patientNo || '', full_name: patientName || '' } : null,
  )
  const [source, setSource] = useState<'ALL' | 'SCAN' | 'PAD'>('ALL')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [docs, setDocs] = useState<RecordDoc[]>([])
  const [thumbs, setThumbs] = useState<Record<string, string>>({})
  const [selected, setSelected] = useState<string[]>([])
  const [preview, setPreview] = useState<RecordDoc | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!patientId) return
    setActive({ id: patientId, patient_no: patientNo || '', full_name: patientName || '' })
  }, [patientId, patientNo, patientName])

  useEffect(() => {
    if (!active?.id) {
      setDocs([])
      return
    }
    let cancelled = false
    setBusy(true)
    setError(null)
    void api
      .get<RecordDoc[]>('/hospital/patient-documents', {
        patient_id: active.id,
        source: source === 'ALL' ? undefined : source,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      })
      .then((rows) => {
        if (cancelled) return
        const sorted = [...rows].sort((a, b) => {
          const byDate = String(b.document_date || '').localeCompare(String(a.document_date || ''))
          return byDate || String(b.created_at || '').localeCompare(String(a.created_at || ''))
        })
        setDocs(sorted)
        setSelected([])
      })
      .catch((reason) => {
        if (!cancelled) {
          setDocs([])
          setError(errMsg(reason))
        }
      })
      .finally(() => {
        if (!cancelled) setBusy(false)
      })
    return () => {
      cancelled = true
    }
  }, [active?.id, source, dateFrom, dateTo])

  useEffect(() => {
    let cancelled = false
    const created: string[] = []
    void (async () => {
      const next: Record<string, string> = {}
      for (const doc of docs) {
        if (!isImageName(doc.original_name, doc.source)) continue
        try {
          const blob = await fetchBlob(`/hospital/patient-documents/${doc.id}/file`)
          if (cancelled) return
          if (!blob.type.startsWith('image/') && doc.source !== 'PAD') continue
          const url = URL.createObjectURL(blob.type ? blob : new Blob([blob], { type: 'image/png' }))
          created.push(url)
          next[doc.id] = url
          if (!cancelled) setThumbs((current) => ({ ...current, [doc.id]: url }))
        } catch {
          /* thumbnail is optional */
        }
      }
      if (!cancelled) setThumbs(next)
    })()
    return () => {
      cancelled = true
      created.forEach((url) => URL.revokeObjectURL(url))
    }
  }, [docs])

  const allChecked = docs.length > 0 && docs.every((doc) => selected.includes(doc.id))
  const selectedDocs = useMemo(() => docs.filter((doc) => selected.includes(doc.id)), [docs, selected])

  async function search(event: FormEvent) {
    event.preventDefault()
    const text = query.trim()
    if (!text) return
    setError(null)
    setBusy(true)
    try {
      const data = await api.get<{ items?: PatientHit[] }>('/hospital/patients', {
        search: text,
        page: 1,
        page_size: 20,
      })
      const items = data.items || []
      setHits(items)
      if (items.length === 1) setActive(items[0])
      if (!items.length) setError('No patient matched that number or name.')
    } catch (reason) {
      setError(errMsg(reason))
    } finally {
      setBusy(false)
    }
  }

  function toggle(id: string, checked: boolean) {
    setSelected((current) => (checked ? [...current, id] : current.filter((item) => item !== id)))
  }

  async function printSelected() {
    if (!active || !selectedDocs.length) return
    const pages: string[] = []
    for (const doc of selectedDocs) {
      const header = escapeHtml(
        `${active.full_name || patientName || ''} · ${active.patient_no || patientNo || ''} · ${doc.document_date || ''} · ${doc.doctor_name || ''}`,
      )
      if (isImageName(doc.original_name, doc.source)) {
        const blob = await fetchBlob(`/hospital/patient-documents/${doc.id}/file`)
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(String(reader.result))
          reader.onerror = () => reject(reader.error)
          reader.readAsDataURL(blob)
        })
        pages.push(`<section class="page"><header>${header}</header><img src="${dataUrl}" alt="" /></section>`)
      } else {
        pages.push(`<section class="page"><header>${header}</header><p>${escapeHtml(doc.original_name || 'Document')}</p></section>`)
      }
    }
    const win = window.open('', '_blank', 'noopener,noreferrer')
    if (!win) {
      setError('Allow pop-ups to print the selected records.')
      return
    }
    win.document.write(`<!doctype html><html><head><title>Patient records</title><style>
      @page { size: A4; margin: 12mm; }
      body { margin: 0; font-family: Arial, sans-serif; color: #0f172a; }
      .page { page-break-after: always; }
      .page:last-child { page-break-after: auto; }
      header { font-size: 12px; margin-bottom: 8px; }
      img { width: 100%; max-height: 250mm; object-fit: contain; }
    </style></head><body>${pages.join('')}</body></html>`)
    win.document.close()
    win.focus()
    win.onload = () => win.print()
  }

  return (
    <div>
      {!patientId && (
        <form className="hms-toolbar" onSubmit={(event) => void search(event)}>
          <label>Patient</label>
          <input
            className="hms-field"
            style={{ width: 260 }}
            placeholder="Patient number or name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="hms-btn hms-btn-primary" type="submit" disabled={busy}>
            Search
          </button>
        </form>
      )}
      {!patientId && hits.length > 1 && (
        <div className="hms-table-wrap" style={{ maxHeight: 140 }}>
          <table className="hms-table">
            <thead>
              <tr>
                <th>Patient No</th>
                <th>Name</th>
              </tr>
            </thead>
            <tbody>
              {hits.map((hit) => (
                <tr key={hit.id} className={active?.id === hit.id ? 'active' : ''} onClick={() => setActive(hit)}>
                  <td>{hit.patient_no}</td>
                  <td>{hit.full_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {active && (
        <div className="hms-box" style={{ marginTop: 8 }}>
          <div className="hms-box-title">
            {active.patient_no} — {active.full_name}
          </div>
        </div>
      )}
      {error && <div className="hms-error">{error}</div>}
      <div className="hms-toolbar">
        <label>Source</label>
        <select className="hms-field" style={{ width: 120 }} value={source} onChange={(e) => setSource(e.target.value as 'ALL' | 'SCAN' | 'PAD')}>
          <option value="ALL">All</option>
          <option value="SCAN">Scan</option>
          <option value="PAD">Pad</option>
        </select>
        <label>From</label>
        <input className="hms-field" style={{ width: 150 }} type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <label>To</label>
        <input className="hms-field" style={{ width: 150 }} type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <button className="hms-btn" type="button" disabled={!docs.length} onClick={() => setSelected(docs.map((doc) => doc.id))}>
          Select All
        </button>
        <button className="hms-btn" type="button" disabled={!selected.length} onClick={() => setSelected([])}>
          Deselect All
        </button>
        <button className="hms-btn hms-btn-primary" type="button" disabled={!selectedDocs.length} onClick={() => void printSelected()}>
          Print Selected
        </button>
        <span>{busy ? 'Loading…' : `${docs.length} record${docs.length === 1 ? '' : 's'}`}</span>
        {allChecked && docs.length > 0 ? <span>All selected</span> : null}
      </div>
      <div className="hms-record-grid">
        {docs.map((doc) => {
          const badge = (doc.source || 'SCAN').toUpperCase()
          return (
            <div key={doc.id} className="hms-record-card">
              <label className="hms-record-check">
                <input
                  type="checkbox"
                  checked={selected.includes(doc.id)}
                  onChange={(e) => toggle(doc.id, e.target.checked)}
                />
                <span className={`hms-source-badge ${badge === 'PAD' ? 'pad' : 'scan'}`}>{badge === 'PAD' ? 'Pad' : 'Scan'}</span>
              </label>
              {thumbs[doc.id] ? (
                <img src={thumbs[doc.id]} alt={doc.original_name || 'Record'} onClick={() => setPreview(doc)} />
              ) : (
                <button className="hms-record-fallback" type="button" onClick={() => setPreview(doc)}>
                  {doc.original_name || badge}
                </button>
              )}
              <div>{doc.document_date}</div>
              <div>{doc.doctor_name || '—'}</div>
            </div>
          )
        })}
      </div>
      {active && !busy && !docs.length && <p className="hint">No scan or pad images for this patient.</p>}
      {preview && (
        <div className="hms-lightbox" onClick={() => setPreview(null)}>
          <div onClick={(event) => event.stopPropagation()}>
            {thumbs[preview.id] ? (
              <img src={thumbs[preview.id]} alt={preview.original_name || 'Record'} />
            ) : (
              <div className="hms-box">
                <p>
                  {preview.document_date} · {preview.doctor_name || '—'} · {preview.original_name}
                </p>
                <button
                  className="hms-btn"
                  type="button"
                  onClick={() => {
                    void fetchBlob(`/hospital/patient-documents/${preview.id}/file`).then((blob) => {
                      const url = URL.createObjectURL(blob)
                      window.open(url, '_blank', 'noopener,noreferrer')
                    })
                  }}
                >
                  Open file
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export function PatientRecordsDialog({
  open,
  onClose,
  patientId,
  patientNo,
  patientName,
}: Props & { open: boolean; onClose: () => void }) {
  if (!open) return null
  return (
    <div className="hms-modal-backdrop" onClick={onClose}>
      <div className="hms-modal hms-records-modal" onClick={(event) => event.stopPropagation()}>
        <div className="hms-toolbar">
          <strong>Patient Records</strong>
          <button className="hms-btn" type="button" onClick={onClose}>
            Close
          </button>
        </div>
        <PatientRecordsViewer patientId={patientId} patientNo={patientNo} patientName={patientName} />
      </div>
    </div>
  )
}
