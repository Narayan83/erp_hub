import { useCallback, useEffect, useRef, useState } from 'react'

type Props = {
  onCapture: (dataUrl: string) => void
  label?: string
  /** `user` = front camera (face), `environment` = rear / document scanner */
  facingMode?: 'user' | 'environment'
  disabled?: boolean
}

/** Capture a still frame from the device webcam (works in browser / WebView). */
export function WebcamCapture({
  onCapture,
  label = 'Take photo',
  facingMode = 'user',
  disabled = false,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [active, setActive] = useState(false)
  const [error, setError] = useState('')
  const streamRef = useRef<MediaStream | null>(null)

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    setActive(false)
  }, [])

  useEffect(() => () => stop(), [stop])

  const start = async () => {
    setError('')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facingMode } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
      setActive(true)
    } catch {
      setError('Camera not available. Allow camera permission or upload a file instead.')
    }
  }

  const snap = () => {
    const video = videoRef.current
    if (!video) return
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0)
    const dataUrl = canvas.toDataURL('image/jpeg', 0.85)
    onCapture(dataUrl)
    stop()
  }

  return (
    <div className="webcam-box">
      {error && <div className="error-banner">{error}</div>}
      {!active ? (
        <button type="button" className="btn" onClick={() => void start()} disabled={disabled}>
          {label}
        </button>
      ) : (
        <div className="webcam-live">
          <video ref={videoRef} playsInline muted className="webcam-video" />
          <div className="d-flex gap-2 mt-2">
            <button type="button" className="btn btn-primary" onClick={snap}>
              Capture
            </button>
            <button type="button" className="btn" onClick={stop}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
