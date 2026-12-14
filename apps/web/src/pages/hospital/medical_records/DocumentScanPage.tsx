import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../../api/client'
import './DocumentScanPage.css'

type Props = { title: string; scannerName: string }
type ScannerDevice = { device_id: string; name: string; source: 'client' | 'server' }
type Patient = {
  id: string
  patient_no: string
  first_name?: string | null
  middle_name?: string | null
  last_name?: string | null
  full_name?: string | null
  patient_name?: string | null
}
type Document = {
  id: string
  original_name?: string | null
  file_path?: string | null
  page_count?: number | null
  file_size_bytes?: number | null
  scanner_name?: string | null
  remarks?: string | null
  document_date?: string | null
  created_at?: string | null
}
type PendingDocument = {
  id: string
  file: File
  source: string
  scannerName?: string
  pageCount?: number
  status: 'Pending' | 'Uploading' | 'Error'
}
type DocumentRow =
  | { kind: 'pending'; key: string; document: PendingDocument }
  | { kind: 'history'; key: string; document: Document }
type Preview = { url: string; name: string; type: string }

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '/api/v1'
const SCANNER_AGENT_BASE = 'http://127.0.0.1:8765'
const ALLOWED_EXTENSIONS = new Set(['.pdf', '.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp'])

function documentType(name: string) {
  const extension = name.toLowerCase().split('.').pop()
  if (extension === 'pdf') return 'application/pdf'
  if (extension === 'jpg' || extension === 'jpeg') return 'image/jpeg'
  if (extension === 'png') return 'image/png'
  if (extension === 'tif' || extension === 'tiff') return 'image/tiff'
  if (extension === 'bmp') return 'image/bmp'
  if (extension === 'webp') return 'image/webp'
  return 'application/octet-stream'
}

function patientDisplayName(patient: Patient) {
  const name = [patient.first_name, patient.middle_name, patient.last_name].filter(Boolean).join(' ')
  return name || patient.full_name || patient.patient_name || ''
}

function formatBytes(bytes: number) {
  return Math.floor(bytes / 1024).toLocaleString()
}

function getSavedScanner(): ScannerDevice | null {
  const device_id = localStorage.getItem('hms_scanner_device_id')
  const name = localStorage.getItem('hms_scanner_device_name')
  const savedSource = localStorage.getItem('hms_scanner_source')
  const source = savedSource === 'client' ? 'client' : 'server'
  return device_id && name ? { device_id, name, source } : null
}

function scannerKey(device: ScannerDevice) {
  return `${device.source}:${device.device_id}`
}

async function responseError(response: Response) {
  const text = await response.text()
  let message = text || response.statusText || 'Request failed'
  try {
    const payload = JSON.parse(text) as { detail?: unknown }
    if (typeof payload.detail === 'string') message = payload.detail
  } catch {
    // Keep the response text when the server did not return JSON.
  }
  return message
}

export function DocumentScanPage({ title, scannerName }: Props) {
  const [patientId, setPatientId] = useState('')
  const [patient, setPatient] = useState<Patient | null>(null)
  const [history, setHistory] = useState<Document[]>([])
  const [pending, setPending] = useState<PendingDocument[]>([])
  const [selectedKeys, setSelectedKeys] = useState<string[]>([])
  const [activeKey, setActiveKey] = useState<string | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [previewError, setPreviewError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [scannerHelp, setScannerHelp] = useState(false)
  const [scanner, setScanner] = useState<ScannerDevice | null>(getSavedScanner)
  const [scannerDevices, setScannerDevices] = useState<ScannerDevice[]>([])
  const [scannerChoiceId, setScannerChoiceId] = useState('')
  const [scannerLoading, setScannerLoading] = useState(false)
  const [scannerError, setScannerError] = useState<string | null>(null)
  const [viewAll, setViewAll] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const selectionAnchor = useRef<string | null>(null)

  const rows = useMemo<DocumentRow[]>(
    () => [
      ...pending.map((document) => ({ kind: 'pending' as const, key: `pending:${document.id}`, document })),
      ...history.map((document) => ({ kind: 'history' as const, key: `history:${document.id}`, document })),
    ],
    [pending, history],
  )
  const activeRow = rows.find((row) => row.key === activeKey) ?? null
  const activeName = activeRow
    ? activeRow.kind === 'pending'
      ? activeRow.document.file.name
      : activeRow.document.original_name || activeRow.document.file_path?.split(/[\\/]/).pop() || 'Document'
    : ''

  useEffect(() => {
    let cancelled = false
    let objectUrl: string | null = null
    setPreview(null)
    setPreviewError(null)
    if (!activeRow) return

    const showPreview = async () => {
      try {
        let blob: Blob
        let name: string
        if (activeRow.kind === 'pending') {
          blob = activeRow.document.file
          name = activeRow.document.file.name
        } else {
          name = activeRow.document.original_name || 'document.pdf'
          const token = localStorage.getItem('erp_token')
          const response = await fetch(
            `${API_BASE}/hospital/patient-documents/${encodeURIComponent(activeRow.document.id)}/file`,
            { headers: token ? { Authorization: `Bearer ${token}` } : {} },
          )
          if (!response.ok) {
            const body = await response.text()
            throw new Error(body || response.statusText || 'Could not load document')
          }
          blob = await response.blob()
        }
        if (cancelled) return
        const type = documentType(name)
        objectUrl = URL.createObjectURL(new Blob([blob], { type }))
        setPreview({ url: objectUrl, name, type })
      } catch (reason) {
        if (!cancelled) {
          setPreviewError(reason instanceof Error ? reason.message : String(reason))
        }
      }
    }

    void showPreview()
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [activeKey, activeRow])

  async function loadHistory(patientRecord: Patient) {
    const documents = await api.get<Document[]>('/hospital/patient-documents', {
      patient_id: patientRecord.id,
    })
    const sorted = [...documents].sort((a, b) => {
      const dateOrder = String(b.document_date || '').localeCompare(String(a.document_date || ''))
      return dateOrder || String(b.created_at || '').localeCompare(String(a.created_at || ''))
    })
    setHistory(sorted)
    setSelectedKeys((keys) => keys.filter((key) => key.startsWith('pending:')))
    setActiveKey((current) => {
      if (current?.startsWith('pending:')) return current
      return current && sorted.some((document) => `history:${document.id}` === current)
        ? current
        : sorted[0]
          ? `history:${sorted[0].id}`
          : null
    })
    setStatus(`${patientDisplayName(patientRecord) || patientRecord.patient_no}: ${sorted.length} saved document(s) (latest on top).`)
  }

  async function lookupPatient(event?: FormEvent) {
    event?.preventDefault()
    const requestedId = patientId.trim()
    setError(null)
    setStatus('')
    if (!requestedId) {
      setPatient(null)
      setHistory([])
      setPending([])
      setSelectedKeys([])
      setActiveKey(null)
      return
    }

    setBusy(true)
    try {
      const result = await api.get<{ items: Patient[] }>('/hospital/patients/search', {
        patient_no: requestedId,
        page: 1,
        page_size: 20,
      })
      const match = result.items?.find(
        (candidate) => candidate.patient_no.trim().toLowerCase() === requestedId.toLowerCase(),
      )
      if (!match) {
        setPatient(null)
        setHistory([])
        setPending([])
        setSelectedKeys([])
        setActiveKey(null)
        throw new Error(`No patient found for ID '${requestedId}'.`)
      }

      const changedPatient = patient?.id !== match.id
      if (changedPatient) {
        setPending([])
        setSelectedKeys([])
        setActiveKey(null)
      }
      setPatient(match)
      setPatientId(match.patient_no)
      await loadHistory(match)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setBusy(false)
    }
  }

  function requirePatient() {
    if (!patient || patient.patient_no.trim().toLowerCase() !== patientId.trim().toLowerCase()) {
      setError('Enter a valid Patient ID and press Lookup first.')
      return false
    }
    return true
  }

  function openFilePicker() {
    if (!requirePatient()) return
    fileInput.current?.click()
  }

  async function importFiles(
    files: File[],
    source: string,
    scannedBy?: string,
    pageCount = 1,
  ) {
    if (!files.length || !patient) return
    const validFiles = files.filter((file) => {
      const extension = `.${file.name.split('.').pop()?.toLowerCase() || ''}`
      return ALLOWED_EXTENSIONS.has(extension)
    })
    const rejected = files.filter((file) => !validFiles.includes(file))
    if (rejected.length) {
      setError(`Unsupported file type: ${rejected.map((file) => file.name).join(', ')}`)
    } else {
      setError(null)
    }
    if (!validFiles.length) return

    const added = validFiles.map((file) => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      file,
      source,
      scannerName: scannedBy,
      pageCount,
      status: 'Pending' as const,
    }))
    const newestFirst: PendingDocument[] = [...added].reverse()
    setPending((current) => [...newestFirst, ...current])
    setSelectedKeys(added.map((item) => `pending:${item.id}`))
    setActiveKey(`pending:${added[added.length - 1].id}`)
    await submitDocuments(added)
  }

  async function onFilesSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files || [])
    event.target.value = ''
    await importFiles(files, 'File import')
  }

  async function openScannerDialog() {
    setScannerHelp(true)
    setScannerLoading(true)
    setScannerError(null)
    const devices: ScannerDevice[] = []
    let clientAgentError: string | null = null
    try {
      const response = await fetch(`${SCANNER_AGENT_BASE}/scanners`, {
        headers: { Accept: 'application/json' },
      })
      if (!response.ok) throw new Error(await responseError(response))
      const result = await response.json() as { items?: Array<{ device_id: string; name: string }> }
      devices.push(...(result.items || []).map((device) => ({ ...device, source: 'client' as const })))
    } catch (reason) {
      const detail = reason instanceof Error ? reason.message : String(reason)
      clientAgentError = `Client helper unavailable. Start HospitalScannerAgent.exe and allow ${window.location.origin} in its config. ${detail}`
    }

    try {
      const serverDevices = await api.get<Array<Omit<ScannerDevice, 'source'>>>(
        '/hospital/patient-documents/scanners',
      )
      devices.push(...serverDevices.map((device) => ({ ...device, source: 'server' as const })))
    } catch (reason) {
      if (!devices.some((device) => device.source === 'client')) {
        const detail = reason instanceof Error ? reason.message : String(reason)
        clientAgentError = [clientAgentError, `Server scanner discovery failed: ${detail}`]
          .filter(Boolean)
          .join(' ')
      }
    }

    setScannerDevices(devices)
    const selected = devices.find(
      (device) => device.device_id === scanner?.device_id && device.source === scanner.source,
    )
    setScannerChoiceId(selected ? scannerKey(selected) : devices[0] ? scannerKey(devices[0]) : '')
    if (scanner && !selected) {
      setScanner(null)
      localStorage.removeItem('hms_scanner_device_id')
      localStorage.removeItem('hms_scanner_device_name')
      localStorage.removeItem('hms_scanner_source')
    }
    setScannerError(clientAgentError)
    setScannerLoading(false)
  }

  function chooseScanner() {
    const selected = scannerDevices.find((device) => scannerKey(device) === scannerChoiceId)
    if (!selected) return
    setScanner(selected)
    localStorage.setItem('hms_scanner_device_id', selected.device_id)
    localStorage.setItem('hms_scanner_device_name', selected.name)
    localStorage.setItem('hms_scanner_source', selected.source)
    setScannerHelp(false)
    setError(null)
  }

  async function scanDocument() {
    if (!requirePatient()) return
    if (!scanner) {
      await openScannerDialog()
      return
    }

    setBusy(true)
    setError(null)
    try {
      const token = localStorage.getItem('erp_token')
      const scanUrl = scanner.source === 'client'
        ? `${SCANNER_AGENT_BASE}/scan`
        : `${API_BASE}/hospital/patient-documents/scan`
      const response = await fetch(scanUrl, {
        method: 'POST',
        headers: {
          Accept: 'application/pdf',
          'Content-Type': 'application/json',
          ...(scanner.source === 'server' && token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ scanner_id: scanner.device_id }),
      })
      if (!response.ok) {
        throw new Error(await responseError(response))
      }

      const filename = response.headers.get('X-Scanned-File-Name') || `scan_${Date.now()}.pdf`
      const pageCount = Number(response.headers.get('X-Scanned-Page-Count')) || 1
      const blob = await response.blob()
      const file = new File([blob], filename, { type: blob.type || 'application/pdf' })
      await importFiles([file], `Scanner: ${scanner.name}`, scanner.name, pageCount)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setBusy(false)
    }
  }

  async function submitDocuments(items: PendingDocument[]) {
    if (!patient || !items.length) return
    setBusy(true)
    setError(null)
    let submitted = 0
    const failures: string[] = []
    const submittedIds: string[] = []
    for (const item of items) {
      const id = item.id
      setPending((current) =>
        current.map((document) => document.id === id ? { ...document, status: 'Uploading' } : document),
      )
      const formData = new FormData()
      formData.append('patient_id', patient.id)
      formData.append('file', item.file)
      formData.append('source', 'SCAN')
      formData.append('scanner_name', item.scannerName || scannerName)
      formData.append('document_date', new Date().toISOString().slice(0, 10))
      formData.append('original_name', item.file.name)
      formData.append('page_count', String(item.pageCount || 1))
      try {
        await api.upload<Document>('/hospital/patient-documents', formData)
        setPending((current) => current.filter((document) => document.id !== id))
        submittedIds.push(id)
        submitted += 1
      } catch (reason) {
        const message = reason instanceof Error ? reason.message : String(reason)
        setPending((current) =>
          current.map((document) => document.id === id ? { ...document, status: 'Error' } : document),
        )
        failures.push(`${item.file.name}: ${message}`)
      }
    }
    setSelectedKeys((current) => current.filter((key) => !submittedIds.includes(key.slice('pending:'.length))))
    if (activeKey?.startsWith('pending:') && submittedIds.includes(activeKey.slice('pending:'.length))) {
      setActiveKey(null)
    }

    try {
      await loadHistory(patient)
    } catch (reason) {
      failures.push(`Could not refresh document history: ${reason instanceof Error ? reason.message : String(reason)}`)
    }
    setBusy(false)
    if (failures.length) {
      setError(`Saved ${submitted} document(s). ${failures.join(' ')}`)
    }
  }

  function selectRow(event: React.MouseEvent<HTMLTableRowElement>, key: string) {
    const currentIndex = rows.findIndex((row) => row.key === key)
    const anchorIndex = rows.findIndex((row) => row.key === selectionAnchor.current)
    if (event.shiftKey && anchorIndex >= 0) {
      const start = Math.min(anchorIndex, currentIndex)
      const end = Math.max(anchorIndex, currentIndex)
      setSelectedKeys(rows.slice(start, end + 1).map((row) => row.key))
    } else if (event.ctrlKey || event.metaKey) {
      setSelectedKeys((current) =>
        current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
      )
      selectionAnchor.current = key
    } else {
      setSelectedKeys([key])
      selectionAnchor.current = key
    }
    setActiveKey(key)
  }

  function removeSelected() {
    const selectedPendingIds = new Set(
      selectedKeys.filter((key) => key.startsWith('pending:')).map((key) => key.slice('pending:'.length)),
    )
    if (!selectedPendingIds.size) {
      setError('Select pending (unsaved) rows to remove. Saved history cannot be removed here.')
      return
    }
    setPending((current) => current.filter((item) => !selectedPendingIds.has(item.id)))
    setSelectedKeys([])
    setActiveKey(null)
    setError(null)
  }

  function selectedRows() {
    return rows.filter((row) => selectedKeys.includes(row.key))
  }

  async function getFile(row: DocumentRow) {
    if (row.kind === 'pending') {
      return {
        blob: row.document.file,
        name: row.document.file.name,
        type: documentType(row.document.file.name),
      }
    }
    const name = row.document.original_name || 'document.pdf'
    const token = localStorage.getItem('erp_token')
    const response = await fetch(
      `${API_BASE}/hospital/patient-documents/${encodeURIComponent(row.document.id)}/file`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    )
    if (!response.ok) {
      const body = await response.text()
      throw new Error(body || response.statusText || `Could not download ${name}`)
    }
    return {
      blob: new Blob([await response.blob()], { type: documentType(name) }),
      name,
      type: documentType(name),
    }
  }

  async function downloadRows(selected: DocumentRow[]) {
    if (!selected.length) {
      setError('Select one or more documents first.')
      return
    }
    setError(null)
    const failures: string[] = []
    for (const row of selected) {
      try {
        const file = await getFile(row)
        const url = URL.createObjectURL(file.blob)
        const link = window.document.createElement('a')
        link.href = url
        link.download = file.name
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      } catch (reason) {
        failures.push(reason instanceof Error ? reason.message : String(reason))
      }
    }
    if (failures.length) setError(`Could not download: ${failures.join(' ')}`)
  }

  async function printRows(selected: DocumentRow[]) {
    if (!selected.length) {
      setError('Select one or more documents first.')
      return
    }
    const printWindow = window.open('', '_blank')
    if (!printWindow) {
      setError('Allow pop-ups to print documents.')
      return
    }
    setError(null)
    const urls: string[] = []
    try {
      const files = await Promise.all(selected.map((row) => getFile(row)))
      const sections = files.map((file) => {
        const url = URL.createObjectURL(file.blob)
        urls.push(url)
        return `<iframe src="${url}" title="Document preview"></iframe>`
      })
      printWindow.document.write(
        `<html><head><title>Print Documents</title><style>html,body{margin:0}iframe{display:block;width:100%;height:100vh;border:0;page-break-after:always}</style></head><body>${sections.join('')}</body></html>`,
      )
      printWindow.document.close()
      printWindow.onload = () => printWindow.print()
      window.setTimeout(() => urls.forEach((url) => URL.revokeObjectURL(url)), 60000)
    } catch (reason) {
      printWindow.close()
      setError(reason instanceof Error ? reason.message : String(reason))
    }
  }

  function openExternally() {
    if (!preview) {
      setError(previewError || 'Select a document first.')
      return
    }
    window.open(preview.url, '_blank', 'noopener,noreferrer')
  }

  function renderPreview() {
    if (!preview) {
      return <div className="document-scan-preview-empty">{previewError || 'Select a document to preview'}</div>
    }
    if (preview.type.startsWith('image/')) {
      return <img className="document-scan-preview-image" src={preview.url} alt={preview.name} />
    }
    if (preview.type === 'application/pdf') {
      return <iframe className="document-scan-preview-frame" src={preview.url} title={preview.name} />
    }
    return <div className="document-scan-preview-empty">Preview unavailable for this file. Use Open Externally.</div>
  }

  return (
    <div className="hms-page document-scan-page">
      <h1>{title}</h1>
      {error && <div className="hms-error">{error}</div>}
      <div className="document-scan-scanner-row">
        <span>Scanner</span>
        <strong>
          {scanner
            ? `${scanner.name} (${scanner.source === 'client' ? 'This PC' : 'ERP server'})`
            : 'Not selected — click Select Scanner'}
        </strong>
        <button className="hms-btn" type="button" onClick={() => void openScannerDialog()}>
          Select Scanner
        </button>
      </div>
      <form className="document-scan-patient-row" onSubmit={(event) => void lookupPatient(event)}>
        <label htmlFor="document-scan-patient-id">Patient ID</label>
        <input
          id="document-scan-patient-id"
          className="hms-field"
          placeholder="Enter Patient ID"
          value={patientId}
          onChange={(event) => setPatientId(event.target.value)}
        />
        <button className="hms-btn" type="submit" disabled={busy}>Lookup</button>
        <label htmlFor="document-scan-patient-name">Patient Name</label>
        <input
          id="document-scan-patient-name"
          className="hms-field"
          placeholder="Patient name"
          value={patient ? patientDisplayName(patient) : ''}
          readOnly
        />
      </form>
      <p className="document-scan-hint">
        Enter Patient ID and press Lookup (or Enter) to load saved history (latest first). Scan / Add from File saves immediately — documents remain available after logout.
      </p>
      <input
        ref={fileInput}
        className="document-scan-hidden-input"
        type="file"
        accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.bmp,.webp"
        multiple
        onChange={(event) => void onFilesSelected(event)}
      />
      <div className="document-scan-actions">
        <button className="hms-btn" type="button" disabled={busy} onClick={() => void scanDocument()}>Scan</button>
        <button className="hms-btn" type="button" disabled={busy} onClick={openFilePicker}>Add from File</button>
        <button
          className="hms-btn"
          type="button"
          disabled={busy || !selectedRows().some((row) => row.kind === 'pending')}
          onClick={() => void submitDocuments(selectedRows().filter((row) => row.kind === 'pending').map((row) => row.document))}
        >
          Submit Selected
        </button>
        <button className="hms-btn" type="button" disabled={busy || !pending.length} onClick={() => void submitDocuments(pending)}>
          Submit All
        </button>
        <button className="hms-btn" type="button" disabled={!selectedKeys.some((key) => key.startsWith('pending:'))} onClick={removeSelected}>
          Remove Selected
        </button>
      </div>
      <div className="document-scan-actions">
        <button className="hms-btn" type="button" disabled={!rows.length} onClick={() => setViewAll(true)}>View All</button>
        <button className="hms-btn" type="button" disabled={!selectedKeys.length} onClick={() => void downloadRows(selectedRows())}>Download Selected</button>
        <button className="hms-btn" type="button" disabled={!rows.length} onClick={() => void downloadRows(rows)}>Download All</button>
        <button className="hms-btn" type="button" disabled={!selectedKeys.length} onClick={() => void printRows(selectedRows().slice(0, 1))}>Print Single</button>
        <button className="hms-btn" type="button" disabled={!selectedKeys.length} onClick={() => void printRows(selectedRows())}>Print Selected</button>
        <button className="hms-btn" type="button" disabled={!rows.length} onClick={() => void printRows(rows)}>Print All</button>
      </div>
      {status && <div className="document-scan-status">{status}</div>}
      <div className="document-scan-split">
        <section className="document-scan-list">
          <div className="document-scan-section-title">Documents — new scans + old history (latest on top)</div>
          <div className="document-scan-table-wrap">
            <table className="hms-table">
              <thead>
                <tr>
                  <th>Slno</th>
                  <th>File</th>
                  <th>Pages</th>
                  <th>Size (KB)</th>
                  <th>Status</th>
                  <th>Source</th>
                  <th>Date</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => {
                  const pendingRow = row.kind === 'pending'
                  const name = row.kind === 'pending'
                    ? row.document.file.name
                    : row.document.original_name || row.document.file_path?.split(/[\\/]/).pop() || 'Document'
                  const size = row.kind === 'pending' ? row.document.file.size : row.document.file_size_bytes || 0
                  const pages = row.kind === 'pending' ? 1 : row.document.page_count || ''
                  const documentStatus = row.kind === 'pending' ? row.document.status : 'Saved'
                  const source = row.kind === 'pending' ? row.document.source : row.document.scanner_name || 'History'
                  const documentDate = row.kind === 'pending'
                    ? new Date().toISOString().slice(0, 10)
                    : String(row.document.document_date || '').slice(0, 10)
                  return (
                    <tr
                      key={row.key}
                      className={`${selectedKeys.includes(row.key) ? 'active' : ''} ${pendingRow ? '' : 'document-scan-history-row'}`}
                      onClick={(event) => selectRow(event, row.key)}
                      aria-selected={selectedKeys.includes(row.key)}
                    >
                      <td>{index + 1}</td>
                      <td title={name}>{name}</td>
                      <td>{pages}</td>
                      <td>{formatBytes(size)}</td>
                      <td>{documentStatus}</td>
                      <td>{source}</td>
                      <td>{documentDate}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {!rows.length && <div className="document-scan-no-rows">No documents loaded</div>}
          </div>
        </section>
        <section className="document-scan-preview">
          <div className="document-scan-preview-heading">
            <span>Preview{activeName ? ` — ${activeName}` : ''}</span>
            <button className="hms-btn" type="button" onClick={openExternally} disabled={!preview}>Open Externally</button>
          </div>
          <div className="document-scan-preview-content">{renderPreview()}</div>
        </section>
      </div>

      {scannerHelp && (
        <div className="document-scan-modal-backdrop" role="presentation" onClick={() => setScannerHelp(false)}>
          <section className="document-scan-modal" role="dialog" aria-modal="true" aria-labelledby="scanner-help-title" onClick={(event) => event.stopPropagation()}>
            <h2 id="scanner-help-title">Select Scanner</h2>
            <p>Choose a scanner on this PC using HospitalScannerAgent, or a scanner attached to the ERP server.</p>
            {scannerError && <div className="hms-error">{scannerError}</div>}
            {scannerLoading ? (
              <p>Detecting scanners…</p>
            ) : scannerDevices.length ? (
              <div className="document-scan-scanner-field">
                <label htmlFor="document-scan-scanner-choice">Scanner</label>
                <select
                  id="document-scan-scanner-choice"
                  className="hms-field"
                  value={scannerChoiceId}
                  onChange={(event) => setScannerChoiceId(event.target.value)}
                >
                  {scannerDevices.map((device) => (
                    <option key={scannerKey(device)} value={scannerKey(device)}>
                      {device.source === 'client' ? 'This PC' : 'ERP server'} — {device.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : !scannerError ? (
              <p>No Windows scanners detected. Start HospitalScannerAgent on the client PC or connect a WIA scanner to the ERP server, then refresh.</p>
            ) : null}
            <div className="document-scan-modal-actions">
              <button className="hms-btn" type="button" onClick={() => setScannerHelp(false)}>Close</button>
              <button className="hms-btn" type="button" disabled={scannerLoading} onClick={() => void openScannerDialog()}>
                Refresh
              </button>
              <button
                className="hms-btn hms-btn-primary"
                type="button"
                disabled={!scannerDevices.length || !scannerChoiceId || scannerLoading}
                onClick={chooseScanner}
              >
                Select
              </button>
            </div>
          </section>
        </div>
      )}

      {viewAll && (
        <div className="document-scan-modal-backdrop" role="presentation" onClick={() => setViewAll(false)}>
          <section className="document-scan-view-all" role="dialog" aria-modal="true" aria-labelledby="view-all-title" onClick={(event) => event.stopPropagation()}>
            <header>
              <h2 id="view-all-title">View All Scanned Documents</h2>
              <button className="hms-btn" type="button" onClick={() => setViewAll(false)}>Close</button>
            </header>
            <div className="document-scan-view-all-list">
              {rows.map((row) => (
                <button
                  className={row.key === activeKey ? 'active' : ''}
                  key={row.key}
                  type="button"
                  onClick={() => {
                    setActiveKey(row.key)
                    setSelectedKeys([row.key])
                  }}
                >
                  {row.kind === 'pending' ? row.document.file.name : row.document.original_name || 'Document'}
                </button>
              ))}
            </div>
            <div className="document-scan-view-all-preview">{renderPreview()}</div>
          </section>
        </div>
      )}
    </div>
  )
}
