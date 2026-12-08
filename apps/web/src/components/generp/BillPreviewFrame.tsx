import { useCallback, useLayoutEffect, useRef, useState } from 'react'

const PX_PER_MM = 96 / 25.4

export function BillPreviewFrame({
  html,
  widthMm,
  heightMm,
  maxScale = 1,
  fitMode = 'width',
  zoomFactor = 1,
}: {
  html: string
  widthMm: number
  heightMm: number
  /** Allow the sheet to grow past true size so it fills the available width. */
  maxScale?: number
  /** `contain` also shrinks to the available height so the whole page stays on screen. */
  fitMode?: 'width' | 'contain'
  /** Multiplier applied to the automatically fitted preview scale. */
  zoomFactor?: number
}) {
  const wrapRef = useRef<HTMLDivElement | null>(null)
  const frameRef = useRef<HTMLIFrameElement | null>(null)
  const [scale, setScale] = useState(1)
  const [overflows, setOverflows] = useState(false)
  const pageW = Math.max(40, widthMm)
  const pageH = Math.max(40, heightMm || widthMm * 1.414)

  const fit = useCallback(() => {
    const wrap = wrapRef.current
    const frame = frameRef.current
    if (!wrap) return
    // The stage fills the preview well. Measuring the sheet itself kept the
    // page at its own size and left the rest of the window empty.
    const well = wrap.parentElement
    const availW = Math.max(1, (well?.clientWidth || wrap.clientWidth) - 16)
    const availH = Math.max(1, (well?.clientHeight || wrap.clientHeight) - 16)
    const pagePxW = Math.max(1, pageW * PX_PER_MM)
    const pagePxH = Math.max(1, pageH * PX_PER_MM)
    const sx = availW / pagePxW
    const sy = availH > 40 ? availH / pagePxH : sx
    const fitScale = Math.min(maxScale, Math.max(0.15, fitMode === 'contain' ? Math.min(sx, sy) : sx))
    const next = Math.min(maxScale, Math.max(0.15, fitScale * zoomFactor))
    setScale((prev) => (Math.abs(prev - next) > 0.008 ? next : prev))
    if (!frame) return
    const doc = frame.contentDocument
    if (!doc) return
    const px = Math.max(doc.documentElement?.scrollHeight || 0, doc.body?.scrollHeight || 0)
    if (px < 1) return
    setOverflows(px > pagePxH + 8)
  }, [maxScale, pageW, pageH, fitMode, zoomFactor])

  useLayoutEffect(() => {
    const wrap = wrapRef.current
    const frame = frameRef.current
    if (!wrap || !frame) return
    fit()
    const ro = new ResizeObserver(() => fit())
    ro.observe(wrap)
    if (wrap.parentElement) ro.observe(wrap.parentElement)
    frame.addEventListener('load', fit)
    return () => {
      ro.disconnect()
      frame.removeEventListener('load', fit)
    }
  }, [fit, html, pageW, pageH])

  return (
    <div ref={wrapRef} className={`tpl-preview-stage${fitMode === 'contain' ? ' is-contain' : ''}`}>
      <div
        className="tpl-preview-scaled"
        style={{
          width: Math.round(pageW * PX_PER_MM * scale),
          height: Math.round(pageH * PX_PER_MM * scale),
          overflow: 'hidden',
          flex: 'none',
        }}
      >
        <iframe
          ref={frameRef}
          title="Print preview"
          className="tpl-preview-frame"
          scrolling="no"
          style={{
            width: Math.round(pageW * PX_PER_MM),
            height: Math.round(pageH * PX_PER_MM),
            transform: `scale(${scale})`,
            transformOrigin: 'top left',
            border: 0,
            display: 'block',
            background: '#fff',
          }}
          srcDoc={html || '<p style="padding:12px;font-family:sans-serif;color:#64748b">Updating preview…</p>'}
        />
        {overflows && (
          <div className="tpl-preview-pagebreak" style={{ top: `calc(${pageH}mm * ${scale} - 1px)` }}>
            <span>Page 1 ends here</span>
          </div>
        )}
      </div>
    </div>
  )
}
