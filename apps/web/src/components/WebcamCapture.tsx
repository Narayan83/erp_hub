import { useState } from 'react'

type WebcamCaptureProps = {
  onCapture: (dataUrl: string) => void
  label: string
  facingMode?: 'user' | 'environment'
  disabled?: boolean
}

export function WebcamCapture({ onCapture, label, facingMode = 'user', disabled }: WebcamCaptureProps) {
  const [active, setActive] = useState(false)

  const handleCapture = () => {
    if (disabled) return
    setActive(false)
    void onCapture('')
  }

  return (
    <div className="webcam-capture" aria-label={label}>
      <button type="button" className="btn btn-sm" disabled={disabled} onClick={() => setActive(true)}>
        {label}
      </button>
      {active && (
        <div className="webcam-preview">
          <video autoPlay playsInline className="webcam-video" />
          <button type="button" className="btn btn-sm" onClick={handleCapture}>
            Capture
          </button>
          <button type="button" className="btn btn-sm" onClick={() => setActive(false)}>
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
