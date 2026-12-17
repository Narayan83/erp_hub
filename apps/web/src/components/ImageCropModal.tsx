import { useState } from 'react'

type ImageCropModalProps = {
  src: string
  title: string
  onCancel: () => void
  onApply: (cropped: string) => void
}

export function ImageCropModal({ src, title, onCancel, onApply }: ImageCropModalProps) {
  const [cropped, setCropped] = useState(src)

  return (
    <div className="image-crop-modal" role="dialog" aria-modal="true" aria-label={title}>
      <div className="modal-overlay" onClick={onCancel} />
      <div className="modal-window">
        <header className="modal-header">
          <h3>{title}</h3>
          <button type="button" className="btn btn-sm" onClick={onCancel}>
            Cancel
          </button>
        </header>
        <div className="modal-body">
          <img src={cropped} alt={title} className="crop-preview" />
        </div>
        <footer className="modal-footer">
          <button type="button" className="btn btn-sm" onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="btn btn-primary" onClick={() => void onApply(cropped)}>
            Apply
          </button>
        </footer>
      </div>
    </div>
  )
}
