import { PointerEvent, useEffect, useRef, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { todayIso } from '../shared/hmsShared'

type Tool = 'pen' | 'eraser'
type PageState = { undo: string[]; hasInk: boolean }

const COLORS = [
  { id: 'black', value: '#111111', label: 'Black' },
  { id: 'blue', value: '#1d4ed8', label: 'Blue' },
  { id: 'red', value: '#b91c1c', label: 'Red' },
]

const WIDTH = 1200
const HEIGHT = 780

type Props = {
  patientId: string
  opdBillId?: string | null
  singleServiceBillId?: string | null
  canWrite: boolean
  doctorId?: string
  onSaved?: () => void
}

function lineWidth(event: PointerEvent<HTMLCanvasElement>, thickness: number, canvas: HTMLCanvasElement) {
  const scale = canvas.width / Math.max(canvas.getBoundingClientRect().width, 1)
  const pressure = event.pointerType === 'pen' && event.pressure > 0 ? event.pressure : 1
  return Math.max(1, thickness * pressure * scale)
}

export function WritingPad({ patientId, opdBillId, singleServiceBillId, canWrite, doctorId, onSaved }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const drawing = useRef(false)
  const pages = useRef<PageState[]>([{ undo: [], hasInk: false }])
  const [tool, setTool] = useState<Tool>('pen')
  const [color, setColor] = useState(COLORS[0].value)
  const [thickness, setThickness] = useState(3)
  const [pageIndex, setPageIndex] = useState(0)
  const [pageCount, setPageCount] = useState(1)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const toolRef = useRef(tool)
  const colorRef = useRef(color)
  const thicknessRef = useRef(thickness)
  toolRef.current = tool
  colorRef.current = color
  thicknessRef.current = thickness

  function context() {
    const canvas = canvasRef.current
    if (!canvas) return null
    return canvas.getContext('2d')
  }

  function fillWhite() {
    const canvas = canvasRef.current
    const ctx = context()
    if (!canvas || !ctx) return
    ctx.globalCompositeOperation = 'source-over'
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
  }

  function drawSnapshot(url: string) {
    const canvas = canvasRef.current
    const ctx = context()
    if (!canvas || !ctx) return
    const image = new Image()
    image.onload = () => {
      ctx.globalCompositeOperation = 'source-over'
      ctx.clearRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
    }
    image.src = url
  }

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    canvas.width = WIDTH
    canvas.height = HEIGHT
    fillWhite()
  }, [])

  function point(event: PointerEvent<HTMLCanvasElement>) {
    const canvas = event.currentTarget
    const rect = canvas.getBoundingClientRect()
    return {
      x: ((event.clientX - rect.left) / Math.max(rect.width, 1)) * canvas.width,
      y: ((event.clientY - rect.top) / Math.max(rect.height, 1)) * canvas.height,
    }
  }

  function remember() {
    const canvas = canvasRef.current
    const page = pages.current[pageIndex]
    if (!canvas || !page) return
    page.undo.push(canvas.toDataURL('image/png'))
    if (page.undo.length > 40) page.undo.shift()
  }

  function onPointerDown(event: PointerEvent<HTMLCanvasElement>) {
    if (!canWrite) return
    event.preventDefault()
    const ctx = context()
    if (!ctx) return
    try {
      event.currentTarget.setPointerCapture(event.pointerId)
    } catch {
      // Ignore capture failures; drawing still proceeds via move/up events on the canvas
    }
    remember()
    drawing.current = true
    const where = point(event)
    ctx.lineCap = 'round'
    ctx.lineJoin = 'round'
    ctx.lineWidth = lineWidth(event, thicknessRef.current, event.currentTarget)
    ctx.strokeStyle = colorRef.current
    ctx.globalCompositeOperation = toolRef.current === 'eraser' ? 'destination-out' : 'source-over'
    ctx.beginPath()
    ctx.moveTo(where.x, where.y)
    ctx.lineTo(where.x + 0.01, where.y)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(where.x, where.y)
    if (toolRef.current === 'pen') pages.current[pageIndex].hasInk = true
  }

  function onPointerMove(event: PointerEvent<HTMLCanvasElement>) {
    if (!drawing.current || !canWrite) return
    event.preventDefault()
    const ctx = context()
    if (!ctx) return
    const where = point(event)
    ctx.lineWidth = lineWidth(event, thicknessRef.current, event.currentTarget)
    ctx.lineTo(where.x, where.y)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(where.x, where.y)
    if (toolRef.current === 'pen') pages.current[pageIndex].hasInk = true
  }

  function onPointerUp() {
    drawing.current = false
    const ctx = context()
    if (ctx) ctx.globalCompositeOperation = 'source-over'
  }

  function onPointerLeave() {
    drawing.current = false
  }

  function onLostPointerCapture() {
    drawing.current = false
  }

  function showPage(index: number) {
    const canvas = canvasRef.current
    if (!canvas) return
    const stack = pages.current[index]?.undo
    if (stack && stack.length) drawSnapshot(stack[stack.length - 1])
    else fillWhite()
  }

  function storeCurrent() {
    const canvas = canvasRef.current
    const page = pages.current[pageIndex]
    if (!canvas || !page) return
    const url = canvas.toDataURL('image/png')
    page.undo.push(url)
  }

  function undo() {
    const page = pages.current[pageIndex]
    if (!page || page.undo.length === 0) return
    page.undo.pop()
    const previous = page.undo[page.undo.length - 1]
    if (previous) drawSnapshot(previous)
    else {
      fillWhite()
      page.hasInk = false
    }
  }

  function clearPage() {
    remember()
    fillWhite()
    pages.current[pageIndex].hasInk = false
  }

  function addPage() {
    storeCurrent()
    pages.current.push({ undo: [], hasInk: false })
    const next = pages.current.length - 1
    setPageCount(pages.current.length)
    setPageIndex(next)
    fillWhite()
  }

  function gotoPage(index: number) {
    if (index === pageIndex) return
    storeCurrent()
    setPageIndex(index)
    showPage(index)
  }

  async function save() {
    const canvas = canvasRef.current
    if (!canvas || !canWrite) return
    storeCurrent()
    const payloads = pages.current
      .map((page, index) => ({ index, url: page.undo[page.undo.length - 1], hasInk: page.hasInk }))
      .filter((page) => page.hasInk && page.url)
    if (!payloads.length) {
      setError('Draw on a page before saving.')
      return
    }
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      for (const page of payloads) {
        const response = await fetch(page.url as string)
        const blob = await response.blob()
        const file = new File([blob], `pad-page-${page.index + 1}.png`, { type: 'image/png' })
        const form = new FormData()
        form.append('patient_id', patientId)
        if (doctorId) form.append('doctor_id', doctorId)
        form.append('file', file)
        form.append('source', 'PAD')
        form.append('original_name', file.name)
        form.append('page_count', '1')
        form.append('document_date', todayIso())
        form.append('remarks', `Writing pad page ${page.index + 1}`)
        if (opdBillId) form.append('opd_bill_id', opdBillId)
        if (singleServiceBillId) form.append('single_service_bill_id', singleServiceBillId)
        await api.upload('/hospital/patient-documents', form)
      }
      setOk(`Saved ${payloads.length} page${payloads.length === 1 ? '' : 's'}`)
      onSaved?.()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      {!canWrite && (
        <p className="hint">Billing users can view and print patient records. Writing on the pad is limited to the patient's doctor.</p>
      )}
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <div className="hms-toolbar">
        <button className={`hms-btn ${tool === 'pen' ? 'hms-btn-primary' : ''}`} type="button" disabled={!canWrite} onClick={() => setTool('pen')}>
          Pen
        </button>
        <button className={`hms-btn ${tool === 'eraser' ? 'hms-btn-primary' : ''}`} type="button" disabled={!canWrite} onClick={() => setTool('eraser')}>
          Eraser
        </button>
        <label>Thickness</label>
        <input
          type="range"
          min={1}
          max={16}
          value={thickness}
          disabled={!canWrite}
          onChange={(e) => setThickness(Number(e.target.value))}
        />
        {COLORS.map((item) => (
          <button
            key={item.id}
            className="hms-btn"
            type="button"
            disabled={!canWrite}
            title={item.label}
            style={{ background: item.value, color: '#fff', borderColor: color === item.value ? '#0f172a' : item.value }}
            onClick={() => {
              setColor(item.value)
              setTool('pen')
            }}
          >
            {item.label}
          </button>
        ))}
        <button className="hms-btn" type="button" disabled={!canWrite} onClick={undo}>
          Undo
        </button>
        <button className="hms-btn" type="button" disabled={!canWrite} onClick={clearPage}>
          Clear
        </button>
        <button className="hms-btn" type="button" disabled={!canWrite} onClick={addPage}>
          Add page
        </button>
        <span>
          Page {pageIndex + 1} of {pageCount}
        </span>
        {Array.from({ length: pageCount }, (_, index) => (
          <button key={index} className={`hms-btn ${index === pageIndex ? 'hms-btn-primary' : ''}`} type="button" onClick={() => gotoPage(index)}>
            {index + 1}
          </button>
        ))}
        <button className="hms-btn hms-btn-primary" type="button" disabled={!canWrite || busy} onClick={() => void save()}>
          {busy ? 'Saving…' : 'Save'}
        </button>
      </div>
      <canvas
        ref={canvasRef}
        className="hms-pad-canvas"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onPointerLeave={onPointerLeave}
        onLostPointerCapture={onLostPointerCapture}
      />
    </div>
  )
}
