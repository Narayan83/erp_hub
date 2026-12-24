import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'

type Props = {
  onCapture: (dataUrl: string) => void
  label?: string
  disabled?: boolean
}

type WiaDevice = { id: string; name: string; type?: number; source?: string }

type ScannersResponse = {
  available: boolean
  platform: string
  devices: WiaDevice[]
  hint?: string
  scan_pictures_path?: string
}

/**
 * Scan ID via Windows WIA + Canon Pictures import fallback.
 * Canon Color Scan often saves the real JPEG under Pictures while WIA returns blank.
 */
export function ScannerCapture({ onCapture, label = 'Scan ID', disabled = false }: Props) {
  const [devices, setDevices] = useState<WiaDevice[]>([])
  const [deviceId, setDeviceId] = useState('')
  const [available, setAvailable] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [info, setInfo] = useState('')
  const [picturesPath, setPicturesPath] = useState('')

  const refresh = useCallback(async () => {
    setError('')
    try {
      const res = await api.get<ScannersResponse>('/lodge/scanners')
      setAvailable(!!res.available)
      setDevices(res.devices || [])
      setPicturesPath(res.scan_pictures_path || '')
      setDeviceId((prev) => {
        if (prev && res.devices?.some((d) => d.id === prev)) return prev
        const canon = res.devices?.find((d) => /canon|mf3010|scan/i.test(d.name))
        return canon?.id || res.devices?.[0]?.id || ''
      })
    } catch (e) {
      setAvailable(false)
      setDevices([])
      setError(e instanceof ApiError ? e.message : 'Could not list scanners')
    }
  }, [])

  useEffect(() => {
    if (!disabled) void refresh()
  }, [disabled, refresh])

  const startScan = async () => {
    setError('')
    setInfo('Color Scan opening… put ID on glass, click Start, wait until finished.')
    setBusy(true)
    try {
      const res = await api.post<{ data_url: string }>('/lodge/scanners/acquire', {
        device_id: deviceId || null,
      })
      if (!res.data_url) throw new Error('Empty scan')
      onCapture(res.data_url)
      setError('')
      setInfo('Scan imported.')
    } catch (e) {
      setInfo('')
      setError(
        e instanceof ApiError
          ? e.message
          : 'Scan failed. Try Import from Pictures after Color Scan saves the JPEG.',
      )
    } finally {
      setBusy(false)
    }
  }

  const importLatest = async () => {
    setError('')
    setInfo('Looking for latest JPEG in Pictures…')
    setBusy(true)
    try {
      const res = await api.post<{ data_url: string; path?: string }>(
        '/lodge/scanners/import-latest?minutes=60',
        {},
      )
      if (!res.data_url) throw new Error('Empty')
      onCapture(res.data_url)
      setError('')
      setInfo(res.path ? `Imported: ${res.path}` : 'Imported from Pictures.')
    } catch (e) {
      setInfo('')
      setError(e instanceof ApiError ? e.message : 'No recent scan in Pictures')
    } finally {
      setBusy(false)
    }
  }

  const openPictures = async () => {
    try {
      await api.post('/lodge/scanners/open-pictures', {})
    } catch {
      /* ignore */
    }
  }

  return (
    <div className="webcam-box scanner-box">
      {error && <div className="error-banner">{error}</div>}
      {info && !error && <p className="ci-hint">{info}</p>}
      <div className="scanner-pick">
        <label className="scanner-device-label">
          <span>Windows scanner (Canon MF / flatbed)</span>
          <select
            className="input input-sm"
            value={deviceId}
            disabled={disabled || busy || devices.length === 0}
            onChange={(e) => setDeviceId(e.target.value)}
          >
            {devices.length === 0 && <option value="">No scanner listed — click Refresh</option>}
            {devices.map((d) => (
              <option key={d.id || 'wia-dialog'} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <p className="ci-hint">
          <b>Recommended for Canon:</b> Scan ID → Color Scan (Platen Glass → Start) → if preview is blank, click{' '}
          <b>Import from Pictures</b>. After import, crop the ID card before saving.
        </p>
        {picturesPath && (
          <p className="ci-hint">
            Pictures folder: <code>{picturesPath}</code> (change in Lodge Settings)
          </p>
        )}
        <div className="doc-actions">
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => void startScan()}
            disabled={disabled || busy || !available}
          >
            {busy ? 'Working…' : label}
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={() => void importLatest()}
            disabled={disabled || busy}
          >
            Import from Pictures
          </button>
          <button type="button" className="btn btn-sm" onClick={() => void openPictures()} disabled={disabled || busy}>
            Open Pictures
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void refresh()}
            disabled={disabled || busy}
            title="Refresh scanner list"
          >
            Refresh
          </button>
        </div>
      </div>
    </div>
  )
}
