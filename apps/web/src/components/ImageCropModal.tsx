import { useCallback, useRef, useState } from 'react'

type Props = {
  src: string
  title?: string
  onCancel: () => void
  onApply: (croppedDataUrl: string) => void
}

type Rect = { x: number; y: number; w: number; h: number }

/** Suggest a crop that trims large white platen margins around an ID card. */
function suggestContentRect(img: HTMLImageElement): Rect {
  const canvas = document.createElement('canvas')
  const maxW = 640
  const scale = Math.min(1, maxW / img.naturalWidth)
  const w = Math.max(1, Math.round(img.naturalWidth * scale))
  const h = Math.max(1, Math.round(img.naturalHeight * scale))
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    return { x: 0, y: 0, w: img.naturalWidth, h: img.naturalHeight }
  }
  ctx.drawImage(img, 0, 0, w, h)
  const data = ctx.getImageData(0, 0, w, h).data
  let minX = w
  let minY = h
  let maxX = 0
  let maxY = 0
  const threshold = 245
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4
      const r = data[i]
      const g = data[i + 1]
      const b = data[i + 2]
      if (r < threshold || g < threshold || b < threshold) {
        if (x < minX) minX = x
        if (y < minY) minY = y
        if (x > maxX) maxX = x
        if (y > maxY) maxY = y
      }
    }
  }
  if (maxX <= minX || maxY <= minY) {
    return { x: 0, y: 0, w: img.naturalWidth, h: img.naturalHeight }
  }
  const pad = Math.round(8 / scale)
  const nx = Math.max(0, Math.floor(minX / scale) - pad)
  const ny = Math.max(0, Math.floor(minY / scale) - pad)
  const nx2 = Math.min(img.naturalWidth, Math.ceil(maxX / scale) + pad)
  const ny2 = Math.min(img.naturalHeight, Math.ceil(maxY / scale) + pad)
  return { x: nx, y: ny, w: Math.max(1, nx2 - nx), h: Math.max(1, ny2 - ny) }
}

/**
 * Crop editor for scanned ID proofs (trim white platen around the card).
 */
export function ImageCropModal({ src, title = 'Crop ID proof', onCancel, onApply }: Props) {
  const imgRef = useRef<HTMLImageElement>(null)
  const [natural, setNatural] = useState({ w: 0, h: 0 })
  const [rect, setRect] = useState<Rect | null>(null)
  const [drag, setDrag] = useState<{
    mode: 'move' | 'new'
    startX: number
    startY: number
    orig: Rect
  } | null>(null)

  const onImgLoad = useCallback(() => {
    const img = imgRef.current
    if (!img) return
    setNatural({ w: img.naturalWidth, h: img.naturalHeight })
    setRect(suggestContentRect(img))
  }, [])

  const clientToImage = (clientX: number, clientY: number) => {
    const img = imgRef.current
    if (!img || !natural.w) return { x: 0, y: 0 }
    const box = img.getBoundingClientRect()
    const x = ((clientX - box.left) / box.width) * natural.w
    const y = ((clientY - box.top) / box.height) * natural.h
    return {
      x: Math.min(natural.w, Math.max(0, x)),
      y: Math.min(natural.h, Math.max(0, y)),
    }
  }

  const onPointerDown = (e: React.PointerEvent) => {
    if (!rect || !natural.w) return
    e.currentTarget.setPointerCapture(e.pointerId)
    const p = clientToImage(e.clientX, e.clientY)
    const inside =
      p.x >= rect.x && p.x <= rect.x + rect.w && p.y >= rect.y && p.y <= rect.y + rect.h
    if (inside) {
      setDrag({ mode: 'move', startX: p.x, startY: p.y, orig: { ...rect } })
    } else {
      setDrag({
        mode: 'new',
        startX: p.x,
        startY: p.y,
        orig: { x: p.x, y: p.y, w: 1, h: 1 },
      })
      setRect({ x: p.x, y: p.y, w: 1, h: 1 })
    }
  }

  const onPointerMove = (e: React.PointerEvent) => {
    if (!drag || !natural.w) return
    const p = clientToImage(e.clientX, e.clientY)
    if (drag.mode === 'move') {
      const dx = p.x - drag.startX
      const dy = p.y - drag.startY
      let nx = drag.orig.x + dx
      let ny = drag.orig.y + dy
      nx = Math.min(Math.max(0, nx), natural.w - drag.orig.w)
      ny = Math.min(Math.max(0, ny), natural.h - drag.orig.h)
      setRect({ ...drag.orig, x: nx, y: ny })
    } else {
      const x1 = Math.min(drag.startX, p.x)
      const y1 = Math.min(drag.startY, p.y)
      const x2 = Math.max(drag.startX, p.x)
      const y2 = Math.max(drag.startY, p.y)
      setRect({
        x: x1,
        y: y1,
        w: Math.max(1, x2 - x1),
        h: Math.max(1, y2 - y1),
      })
    }
  }

  const onPointerUp = () => setDrag(null)

  const autoCrop = () => {
    const img = imgRef.current
    if (!img) return
    setRect(suggestContentRect(img))
  }

  const apply = () => {
    const img = imgRef.current
    if (!img || !rect) return
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(rect.w))
    canvas.height = Math.max(1, Math.round(rect.h))
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(img, rect.x, rect.y, rect.w, rect.h, 0, 0, canvas.width, canvas.height)
    onApply(canvas.toDataURL('image/jpeg', 0.92))
  }

  return (
    <div className="doc-lightbox" role="dialog" aria-modal="true">
      <div className="doc-lightbox-inner crop-modal-inner" onClick={(e) => e.stopPropagation()}>
        <div className="doc-lightbox-head">
          <strong>{title}</strong>
          <div className="doc-actions">
            <button type="button" className="btn btn-sm" onClick={autoCrop}>
              Auto crop
            </button>
            <button type="button" className="btn btn-sm" onClick={onCancel}>
              Cancel
            </button>
            <button type="button" className="btn btn-sm btn-primary" onClick={apply} disabled={!rect}>
              Apply crop
            </button>
          </div>
        </div>
        <p className="ci-hint mb-2">
          Drag to select the ID card. <b>Auto crop</b> trims white margins, then click <b>Apply crop</b>.
        </p>
        <div
          className="crop-stage"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
        >
          <img
            key={src}
            ref={imgRef}
            src={src}
            alt="Crop"
            className="crop-source-img"
            onLoad={onImgLoad}
            draggable={false}
            crossOrigin={src.startsWith('data:') ? undefined : 'anonymous'}
          />
          {rect && natural.w > 0 && (
            <div
              className="crop-rect"
              style={{
                left: `${(rect.x / natural.w) * 100}%`,
                top: `${(rect.y / natural.h) * 100}%`,
                width: `${(rect.w / natural.w) * 100}%`,
                height: `${(rect.h / natural.h) * 100}%`,
              }}
            />
          )}
        </div>
      </div>
    </div>
  )
}
