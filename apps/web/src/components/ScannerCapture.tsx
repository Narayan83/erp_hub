import { useState } from 'react'

type ScannerCaptureProps = {
  onCapture: (dataUrl: string) => void
  label: string
  disabled?: boolean
}

export function ScannerCapture({ onCapture, label, disabled }: ScannerCaptureProps) {
  const [active, setActive] = useState(false)

  const handleScan = (file: File) => {
    const reader = new FileReader()
    reader.onload = () => {
      setActive(false)
      void onCapture(String(reader.result))
    }
    reader.readAsDataURL(file)
  }

  return (
    <div className="scanner-capture" aria-label={label}>
      <button type="button" className="btn btn-sm" disabled={disabled} onClick={() => setActive(true)}>
        {label}
      </button>
      {active && (
        <div className="scanner-upload">
          <input type="file" accept="image/*" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleScan(f) }} />
          <button type="button" className="btn btn-sm" onClick={() => setActive(false)}>
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
