import {
  Children,
  cloneElement,
  isValidElement,
  PointerEvent as ReactPointerEvent,
  ReactElement,
  ReactNode,
  useCallback,
  useRef,
  useState,
} from 'react'

const ROW_PX = 18
const HEADER_PX = 18

type TableProps = {
  children?: ReactNode
  className?: string
  style?: React.CSSProperties
  title?: string
  'data-hms-column-key'?: string
}

type Props = {
  children: ReactNode
  /** Visible body rows at rest (default 7). */
  defaultRows?: number
  minRows?: number
  maxRows?: number
  className?: string
}

function getNodeText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node).trim()
  if (Array.isArray(node)) return node.map(getNodeText).join(' ')
  if (isValidElement<{ children?: ReactNode }>(node)) return getNodeText(node.props.children)
  return ''
}

function getColumnKeys(headerCells: ReactNode[]): string[] {
  const counts = new Map<string, number>()
  return headerCells.map((cell, index) => {
    const label = isValidElement<TableProps>(cell) ? getNodeText(cell.props.children) : ''
    const base = label || `Column ${index + 1}`
    const count = counts.get(base) || 0
    counts.set(base, count + 1)
    return count ? `${base} ${count + 1}` : base
  })
}

function readWidth(cell: ReactNode): number | undefined {
  if (!isValidElement<TableProps>(cell)) return undefined
  const width = cell.props.style?.width
  if (typeof width === 'number') return width
  if (typeof width === 'string' && /^\d+(\.\d+)?(px)?$/.test(width)) return Number.parseFloat(width)
  return undefined
}

export function ResizableScrollTable({
  children,
  defaultRows = 7,
  minRows = 4,
  maxRows = 24,
  className = '',
}: Props) {
  const [rows, setRows] = useState(defaultRows)
  const [columnOrder, setColumnOrder] = useState<string[]>([])
  const [columnWidths, setColumnWidths] = useState<Record<string, number>>({})
  const startY = useRef(0)
  const startRows = useRef(defaultRows)
  const dragColumn = useRef<{
    key: string
    pointerId: number
    startX: number
    startY: number
    targetKey: string | null
    moved: boolean
  } | null>(null)
  const resizeColumn = useRef<{ key: string; startX: number; startWidth: number; pointerId: number } | null>(null)

  const height = HEADER_PX + rows * ROW_PX

  const tableChild = Children.toArray(children).find(
    (child): child is ReactElement<TableProps> => isValidElement<TableProps>(child) && child.type === 'table',
  )
  const tableSections = tableChild ? Children.toArray(tableChild.props.children) : []
  const thead = tableSections.find((section) => isValidElement<TableProps>(section) && section.type === 'thead')
  const headerRow = isValidElement<TableProps>(thead)
    ? Children.toArray(thead.props.children).find(
        (row) => isValidElement<TableProps>(row) && row.type === 'tr',
      )
    : undefined
  const headerCells = isValidElement<TableProps>(headerRow) ? Children.toArray(headerRow.props.children) : []
  const columnKeys = getColumnKeys(headerCells)
  const order =
    columnOrder.length === columnKeys.length && columnKeys.every((key) => columnOrder.includes(key))
      ? columnOrder
      : columnKeys

  const reorderColumns = useCallback((fromKey: string, toKey: string) => {
    setColumnOrder((current) => {
      const base = current.length ? [...current] : [...columnKeys]
      const from = base.indexOf(fromKey)
      const to = base.indexOf(toKey)
      if (from < 0 || to < 0 || from === to) return base
      base.splice(to, 0, ...base.splice(from, 1))
      return base
    })
  }, [columnKeys])

  const resizeColumnTo = useCallback((key: string, width: number) => {
    setColumnWidths((current) => ({ ...current, [key]: Math.max(40, width) }))
  }, [])

  const onColumnPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0) return
    const key = getColumnKeyAtPointer(event.currentTarget, event.clientX, event.clientY)
    if (!key) return
    event.preventDefault()
    event.currentTarget.setPointerCapture(event.pointerId)
    dragColumn.current = {
      key,
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      targetKey: key,
      moved: false,
    }
  }

  const onColumnPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragColumn.current
    if (!drag || drag.pointerId !== event.pointerId) return
    if (!drag.moved && Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < 5) return
    drag.moved = true
    drag.targetKey = getColumnKeyAtPointer(event.currentTarget, event.clientX, event.clientY)
  }

  const onColumnPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragColumn.current
    if (!drag || drag.pointerId !== event.pointerId) return
    const targetKey = getColumnKeyAtPointer(event.currentTarget, event.clientX, event.clientY) || drag.targetKey
    if (drag.moved && targetKey) reorderColumns(drag.key, targetKey)
    dragColumn.current = null
  }

  const onColumnPointerCancel = () => {
    dragColumn.current = null
  }

  function renderTable() {
    if (!tableChild || !columnKeys.length || !headerRow) return children

    const keyByOriginalIndex = columnKeys
    const orderedIndexes = order.map((key) => keyByOriginalIndex.indexOf(key))
    const widthFor = (key: string, originalIndex: number) =>
      columnWidths[key] ?? readWidth(headerCells[originalIndex])

    const enhancedSections = tableSections.map((section) => {
      if (!isValidElement<TableProps>(section)) return section
      if (section.type !== 'thead' && section.type !== 'tbody' && section.type !== 'tfoot') return section

      const sectionRows = Children.toArray(section.props.children).map((row, rowIndex) => {
        if (!isValidElement<TableProps>(row) || row.type !== 'tr') return row
        const cells = Children.toArray(row.props.children)
        const orderedCells = orderedIndexes.map((originalIndex) => {
          const cell = cells[originalIndex]
          const key = keyByOriginalIndex[originalIndex]
          if (!isValidElement<TableProps>(cell)) return cell

          const width = widthFor(key, originalIndex)
          const style = {
            ...cell.props.style,
            ...(width === undefined ? {} : { width, minWidth: width }),
          }
          if (section.type === 'thead' && rowIndex === 0) {
            return cloneElement(cell, {
              key,
              className: `${cell.props.className || ''} hms-column-draggable`.trim(),
              'data-hms-column-key': key,
              style: { ...style, position: 'sticky', paddingRight: 10 },
              children: (
                <>
                  {cell.props.children}
                  <span
                    className="hms-column-resize-handle"
                    role="separator"
                    aria-orientation="vertical"
                    aria-label={`Resize ${getNodeText(cell.props.children)} column`}
                    title="Drag to resize column"
                    tabIndex={0}
                    onPointerDown={(event: ReactPointerEvent<HTMLSpanElement>) => {
                      event.preventDefault()
                      event.stopPropagation()
                      const handle = event.currentTarget
                      const startWidth = handle.parentElement?.getBoundingClientRect().width || 100
                      resizeColumn.current = { key, startX: event.clientX, startWidth, pointerId: event.pointerId }
                      handle.setPointerCapture(event.pointerId)
                    }}
                    onPointerMove={(event: ReactPointerEvent<HTMLSpanElement>) => {
                      const start = resizeColumn.current
                      if (!start || start.pointerId !== event.pointerId) return
                      resizeColumnTo(start.key, start.startWidth + event.clientX - start.startX)
                    }}
                    onPointerUp={(event: ReactPointerEvent<HTMLSpanElement>) => {
                      if (resizeColumn.current?.pointerId === event.pointerId) resizeColumn.current = null
                    }}
                    onPointerCancel={() => {
                      resizeColumn.current = null
                    }}
                    onKeyDown={(event: React.KeyboardEvent<HTMLSpanElement>) => {
                      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
                      event.preventDefault()
                      const currentWidth =
                        columnWidths[key] ?? event.currentTarget.parentElement?.getBoundingClientRect().width ?? 100
                      resizeColumnTo(key, currentWidth + (event.key === 'ArrowRight' ? 12 : -12))
                    }}
                  />
                </>
              ),
            })
          }
          const title = getNodeText(cell.props.children)
          return cloneElement(cell, {
            key,
            style,
            ...(title && !cell.props.title ? { title } : {}),
          })
        })
        return cloneElement(row, {}, orderedCells)
      })
      return cloneElement(section, {}, sectionRows)
    })

    return cloneElement(tableChild, {
      className: `${tableChild.props.className || ''} hms-interactive-table`.trim(),
      style: { ...tableChild.props.style, width: 'max-content', minWidth: '100%', tableLayout: 'fixed' },
      children: enhancedSections,
    })
  }

  const onPointerDown = useCallback(
    (e: ReactPointerEvent<HTMLDivElement>) => {
      e.preventDefault()
      startY.current = e.clientY
      startRows.current = rows
      const el = e.currentTarget
      el.setPointerCapture(e.pointerId)

      const onMove = (ev: PointerEvent) => {
        const delta = ev.clientY - startY.current
        const next = Math.round(startRows.current + delta / ROW_PX)
        setRows(Math.min(maxRows, Math.max(minRows, next)))
      }
      const onUp = (ev: PointerEvent) => {
        el.releasePointerCapture(ev.pointerId)
        window.removeEventListener('pointermove', onMove)
        window.removeEventListener('pointerup', onUp)
      }
      window.addEventListener('pointermove', onMove)
      window.addEventListener('pointerup', onUp)
    },
    [maxRows, minRows, rows],
  )

  return (
    <div className={`hms-resizable-table ${className}`.trim()}>
      <div
        className="hms-scroll-table-10"
        style={{ height, maxHeight: height }}
        onPointerDown={onColumnPointerDown}
        onPointerMove={onColumnPointerMove}
        onPointerUp={onColumnPointerUp}
        onPointerCancel={onColumnPointerCancel}
      >
        {renderTable()}
      </div>
      <div
        className="hms-table-resize-handle"
        role="separator"
        aria-orientation="horizontal"
        aria-label="Drag to resize grid"
        title="Drag to expand or shrink"
        onPointerDown={onPointerDown}
      >
        <span className="hms-table-resize-icon" aria-hidden>
          <svg width="14" height="10" viewBox="0 0 14 10" fill="none">
            <path d="M2 3h10M2 7h10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        </span>
      </div>
    </div>
  )
}

function getColumnKeyAtPointer(container: HTMLElement, x: number, y: number): string | null {
  const target = document.elementFromPoint(x, y)
  const header = target?.closest<HTMLElement>('[data-hms-column-key]')
  return header && container.contains(header) ? header.dataset.hmsColumnKey || null : null
}

type SplitProps = {
  children: ReactNode
  className?: string
}

export function ResizableBillSplit({ children, className = '' }: SplitProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const dragStart = useRef<{ x: number; width: number; pointerId: number } | null>(null)
  const [leftWidth, setLeftWidth] = useState<number | null>(null)

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    const container = containerRef.current
    const leftPanel = container?.firstElementChild
    if (!container || !leftPanel) return
    event.preventDefault()
    dragStart.current = {
      x: event.clientX,
      width: leftPanel.getBoundingClientRect().width,
      pointerId: event.pointerId,
    }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const start = dragStart.current
    const container = containerRef.current
    if (!start || start.pointerId !== event.pointerId || !container) return
    const maximum = container.getBoundingClientRect().width - 320
    setLeftWidth(Math.max(260, Math.min(maximum, start.width + event.clientX - start.x)))
  }

  const onPointerUp = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (dragStart.current?.pointerId === event.pointerId) dragStart.current = null
  }

  const onKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const leftPanel = containerRef.current?.firstElementChild
    if (!leftPanel || !containerRef.current) return
    const maximum = containerRef.current.getBoundingClientRect().width - 320
    const currentWidth = leftWidth ?? leftPanel.getBoundingClientRect().width
    setLeftWidth(Math.max(260, Math.min(maximum, currentWidth + (event.key === 'ArrowRight' ? 20 : -20))))
  }

  return (
    <div
      ref={containerRef}
      className={`hms-bill-split ${className}`.trim()}
      style={{ '--hms-bill-left-width': leftWidth === null ? '42%' : `${leftWidth}px` } as React.CSSProperties}
    >
      {Children.toArray(children).slice(0, 1)}
      <div
        className="hms-bill-split-handle"
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize billing panels"
        title="Drag to resize panels"
        tabIndex={0}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onKeyDown={onKeyDown}
      >
        <span aria-hidden="true" />
      </div>
      {Children.toArray(children).slice(1, 2)}
    </div>
  )
}
