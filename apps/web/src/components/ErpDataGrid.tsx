import {
  isValidElement,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type PointerEvent as ReactPointerEvent,
} from 'react'
import { useAuth } from '../auth/AuthContext'
import './erp-data-grid.css'

export type ErpGridRowKind = 'group' | 'subtotal' | 'total'

export type ErpGridColumn<Row> = {
  key: string
  label: string
  align?: 'left' | 'right' | 'center'
  value: (row: Row) => ReactNode
  sortValue?: (row: Row) => string | number | null | undefined
  filterValue?: (row: Row) => string | number | null | undefined
}

export type ErpGridSort = { key: string; direction: 'asc' | 'desc' } | null

export type ErpGridQuery = {
  filters: Record<string, string>
  sort: ErpGridSort
}

export type ErpGridRemoteState = {
  page: number
  pageSize: number
  total: number
  query: ErpGridQuery
  onPageChange: (page: number) => void
  onQueryChange: (query: ErpGridQuery) => void
}

type Props<Row> = {
  columns: ErpGridColumn<Row>[]
  rows: Row[]
  storageKey: string
  rowKey?: (row: Row, index: number) => string
  rowKind?: (row: Row) => ErpGridRowKind | undefined
  emptyMessage?: string
  remote?: ErpGridRemoteState
  /** Fired for record-row clicks; ignored for group/subtotal/total rows and clicks on interactive cell content. */
  onRowClick?: (row: Row) => void
}

type GridPreferences = {
  height: number
  widths: Record<string, number>
  order: string[]
}

type IndexedRow<Row> = {
  row: Row
  index: number
  kind?: ErpGridRowKind
}

type RowSegment<Row> = {
  before: IndexedRow<Row>[]
  records: IndexedRow<Row>[]
  after: IndexedRow<Row>[]
}

const DEFAULT_PAGE_SIZE = 10
const DEFAULT_HEIGHT = 440

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function readPreferences(key: string): GridPreferences {
  const fallback: GridPreferences = { height: DEFAULT_HEIGHT, widths: {}, order: [] }
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return fallback
    const saved: unknown = JSON.parse(raw)
    if (!saved || typeof saved !== 'object') return fallback
    const value = saved as Partial<GridPreferences>
    const widths =
      value.widths && typeof value.widths === 'object'
        ? Object.fromEntries(
            Object.entries(value.widths).filter(
              ([, width]) => typeof width === 'number' && Number.isFinite(width),
            ),
          )
        : {}
    return {
      height:
        typeof value.height === 'number' && Number.isFinite(value.height)
          ? clamp(value.height, 180, 1200)
          : DEFAULT_HEIGHT,
      widths,
      order: Array.isArray(value.order)
        ? value.order.filter((columnKey): columnKey is string => typeof columnKey === 'string')
        : [],
    }
  } catch (error) {
    console.warn('Could not read saved grid preferences.', error)
    return fallback
  }
}

function nodeText(value: ReactNode): string {
  if (value === null || value === undefined || typeof value === 'boolean') return ''
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  if (Array.isArray(value)) return value.map(nodeText).join(' ')
  if (isValidElement<{ children?: ReactNode }>(value)) return nodeText(value.props.children)
  return ''
}

function compareValues(a: string | number | null | undefined, b: string | number | null | undefined): number {
  if (a === null || a === undefined || a === '') return b === null || b === undefined || b === '' ? 0 : 1
  if (b === null || b === undefined || b === '') return -1
  if (typeof a === 'number' && typeof b === 'number') return a - b

  const left = String(a).trim()
  const right = String(b).trim()
  const leftDate = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(left)
  const rightDate = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(right)
  if (leftDate && rightDate) {
    const leftIso = `${leftDate[3]}${leftDate[2].padStart(2, '0')}${leftDate[1].padStart(2, '0')}`
    const rightIso = `${rightDate[3]}${rightDate[2].padStart(2, '0')}${rightDate[1].padStart(2, '0')}`
    return leftIso.localeCompare(rightIso)
  }
  const leftNumber = Number(left.replace(/[,\s$£€₹]/g, ''))
  const rightNumber = Number(right.replace(/[,\s$£€₹]/g, ''))
  if (left && right && Number.isFinite(leftNumber) && Number.isFinite(rightNumber)) {
    return leftNumber - rightNumber
  }
  return left.localeCompare(right, undefined, { numeric: true, sensitivity: 'base' })
}

function segmentRows<Row>(
  rows: Row[],
  rowKind?: (row: Row) => ErpGridRowKind | undefined,
): RowSegment<Row>[] {
  const segments: RowSegment<Row>[] = []
  let current: RowSegment<Row> = { before: [], records: [], after: [] }

  const hasRows = (segment: RowSegment<Row>) =>
    segment.before.length > 0 || segment.records.length > 0 || segment.after.length > 0

  rows.forEach((row, index) => {
    const kind = rowKind?.(row)
    const entry = { row, index, kind }
    if (kind === 'group') {
      if (hasRows(current)) segments.push(current)
      current = { before: [entry], records: [], after: [] }
    } else if (kind === 'subtotal' || kind === 'total') {
      current.after.push(entry)
      segments.push(current)
      current = { before: [], records: [], after: [] }
    } else {
      current.records.push(entry)
    }
  })

  if (hasRows(current)) segments.push(current)
  return segments
}

function ErpDataGridView<Row>({
  columns,
  rows,
  storageKey,
  rowKey,
  rowKind,
  emptyMessage = 'No records',
  remote,
  onRowClick,
  persistenceKey,
}: Props<Row> & { persistenceKey: string }) {
  const [preferences, setPreferences] = useState(() => readPreferences(persistenceKey))
  const [filters, setFilters] = useState<Record<string, string>>({})
  const [sort, setSort] = useState<{ key: string; direction: 'asc' | 'desc' } | null>(null)
  const [page, setPage] = useState(1)
  const draggedColumnRef = useRef<string | null>(null)
  const resizeRef = useRef<
    | { type: 'column'; key: string; pointerId: number; start: number; size: number }
    | { type: 'height'; pointerId: number; start: number; size: number }
    | null
  >(null)

  useEffect(() => {
    function resizePointerMove(event: PointerEvent) {
      const resize = resizeRef.current
      if (!resize || resize.pointerId !== event.pointerId) return
      if (resize.type === 'column') {
        const width = clamp(resize.size + event.clientX - resize.start, 72, 900)
        setPreferences((current) => ({
          ...current,
          widths: { ...current.widths, [resize.key]: Math.round(width) },
        }))
      } else {
        const height = clamp(resize.size + event.clientY - resize.start, 180, 1200)
        setPreferences((current) => ({ ...current, height: Math.round(height) }))
      }
    }

    function stopResize(event: PointerEvent) {
      if (resizeRef.current?.pointerId === event.pointerId) resizeRef.current = null
    }

    function stopResizeOnBlur() {
      resizeRef.current = null
    }

    window.addEventListener('pointermove', resizePointerMove)
    window.addEventListener('pointerup', stopResize)
    window.addEventListener('pointercancel', stopResize)
    window.addEventListener('blur', stopResizeOnBlur)
    return () => {
      window.removeEventListener('pointermove', resizePointerMove)
      window.removeEventListener('pointerup', stopResize)
      window.removeEventListener('pointercancel', stopResize)
      window.removeEventListener('blur', stopResizeOnBlur)
    }
  }, [])

  useEffect(() => {
    try {
      localStorage.setItem(persistenceKey, JSON.stringify(preferences))
    } catch (error) {
      console.warn('Could not save grid preferences.', error)
    }
  }, [persistenceKey, preferences])

  const orderedColumns = useMemo(() => {
    const byKey = new Map(columns.map((column) => [column.key, column]))
    const savedOrder = preferences.order.filter((key) => byKey.has(key))
    const savedKeys = new Set(savedOrder)
    return [
      ...savedOrder.map((key) => byKey.get(key)!),
      ...columns.filter((column) => !savedKeys.has(column.key)),
    ]
  }, [columns, preferences.order])

  const activeFilters = remote?.query.filters ?? filters
  const activeSort = remote?.query.sort ?? sort
  const pageSize = remote?.pageSize ?? DEFAULT_PAGE_SIZE

  const filteredSegments = useMemo(() => {
    const activeFilterEntries = Object.entries(activeFilters).filter(([, value]) => value.trim())
    return segmentRows(rows, rowKind).map((segment) => {
      const records = remote
        ? segment.records
        : segment.records.filter(({ row }) =>
        activeFilterEntries.every(([key, filter]) => {
          const column = orderedColumns.find((candidate) => candidate.key === key)
          if (!column) return true
          const value = column.filterValue
            ? String(column.filterValue(row) ?? '')
            : nodeText(column.value(row))
          return value.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase())
        }),
      )
      if (remote || !activeSort) return { ...segment, records }
      const column = orderedColumns.find((candidate) => candidate.key === activeSort.key)
      if (!column) return { ...segment, records }
      const sorted = [...records].sort((a, b) => {
        const left = column.sortValue
          ? column.sortValue(a.row)
          : nodeText(column.value(a.row))
        const right = column.sortValue
          ? column.sortValue(b.row)
          : nodeText(column.value(b.row))
        const order = compareValues(left, right)
        return activeSort.direction === 'asc' ? order : -order
      })
      return { ...segment, records: sorted }
    })
  }, [activeFilters, activeSort, orderedColumns, remote, rowKind, rows])

  const total = remote?.total ?? filteredSegments.reduce((count, segment) => count + segment.records.length, 0)
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const safePage = remote ? clamp(remote.page, 1, totalPages) : Math.min(page, totalPages)
  const firstRecord = (safePage - 1) * pageSize
  const lastRecord = Math.min(total, safePage * pageSize)

  useEffect(() => {
    setPage(1)
  }, [filters, sort, storageKey])

  const pageSegments = useMemo(() => {
    if (remote) {
      return filteredSegments.map((segment) => ({
        rows: [...segment.before, ...segment.records, ...segment.after],
      }))
    }
    let offset = 0
    return filteredSegments.flatMap((segment) => {
      const start = offset
      const end = offset + segment.records.length
      offset = end
      const from = Math.max(firstRecord, start)
      const to = Math.min(lastRecord, end)
      const records = segment.records.slice(Math.max(0, from - start), Math.max(0, to - start))

      if (records.length) {
        const includesLastRecord = to === end
        return [
          {
            rows: [
              ...segment.before,
              ...records,
              ...(includesLastRecord ? segment.after : []),
            ],
          },
        ]
      }

      if (segment.records.length === 0 && segment.after.length && total === 0) {
        return [{ rows: [...segment.before, ...segment.after] }]
      }
      if (segment.records.length === 0 && segment.after.length && safePage === totalPages) {
        return [{ rows: [...segment.before, ...segment.after] }]
      }
      return []
    })
  }, [filteredSegments, firstRecord, lastRecord, remote, safePage, total, totalPages])

  const hasActiveFilters = Object.values(activeFilters).some((value) => value.trim())
  const hasSummaryRows = rows.some((row) => rowKind?.(row))

  function changeSort(key: string) {
    if (remote) {
      const next: ErpGridSort =
        activeSort?.key === key
          ? { key, direction: activeSort.direction === 'asc' ? 'desc' : 'asc' }
          : { key, direction: 'asc' }
      remote.onQueryChange({ ...remote.query, sort: next })
      remote.onPageChange(1)
      return
    }
    setSort((current) =>
      current?.key === key
        ? { key, direction: current.direction === 'asc' ? 'desc' : 'asc' }
        : { key, direction: 'asc' },
    )
  }

  function changeFilter(key: string, value: string) {
    if (remote) {
      remote.onQueryChange({
        ...remote.query,
        filters: { ...activeFilters, [key]: value },
      })
      remote.onPageChange(1)
      return
    }
    setFilters((current) => ({ ...current, [key]: value }))
  }

  function resizePointerDown(
    event: ReactPointerEvent<HTMLButtonElement>,
    type: 'column' | 'height',
    key?: string,
  ) {
    event.preventDefault()
    event.stopPropagation()
    const parent = event.currentTarget.parentElement
    if (type === 'column' && key) {
      resizeRef.current = {
        type,
        key,
        pointerId: event.pointerId,
        start: event.clientX,
        size: preferences.widths[key] ?? parent?.getBoundingClientRect().width ?? 140,
      }
    } else {
      resizeRef.current = {
        type: 'height',
        pointerId: event.pointerId,
        start: event.clientY,
        size: preferences.height,
      }
    }
  }

  function reorderColumn(targetKey: string) {
    const sourceKey = draggedColumnRef.current
    draggedColumnRef.current = null
    if (!sourceKey || sourceKey === targetKey) return
    const sourceIndex = orderedColumns.findIndex((column) => column.key === sourceKey)
    const targetIndex = orderedColumns.findIndex((column) => column.key === targetKey)
    if (sourceIndex < 0 || targetIndex < 0) return
    const reordered = [...orderedColumns]
    const [moved] = reordered.splice(sourceIndex, 1)
    reordered.splice(targetIndex, 0, moved)
    setPreferences((current) => ({ ...current, order: reordered.map((column) => column.key) }))
  }

  function renderRow(entry: IndexedRow<Row>) {
    if (entry.kind === 'group') {
      return (
        <tr className="erp-grid-group-row" key={`group-${entry.index}`}>
          <td colSpan={orderedColumns.length}>
            {orderedColumns[0] ? orderedColumns[0].value(entry.row) : ''}
          </td>
        </tr>
      )
    }
    return (
      <tr
        className={entry.kind ? `erp-grid-${entry.kind}-row` : undefined}
        key={rowKey?.(entry.row, entry.index) ?? entry.index}
        style={onRowClick && !entry.kind ? { cursor: 'pointer' } : undefined}
        title={onRowClick && !entry.kind ? 'Click to open' : undefined}
        onClick={
          onRowClick && !entry.kind
            ? (event) => {
                const target = event.target as HTMLElement
                if (target.closest('button, a, input, select, textarea')) return
                onRowClick(entry.row)
              }
            : undefined
        }
      >
        {orderedColumns.map((column) => (
          <td
            key={column.key}
            style={{
              textAlign: column.align ?? 'left',
              width: preferences.widths[column.key],
            }}
          >
            {column.value(entry.row) ?? ''}
          </td>
        ))}
      </tr>
    )
  }

  return (
    <div className="erp-grid">
      {hasActiveFilters && hasSummaryRows ? (
        <p className="erp-grid-note">
          {remote
            ? 'Summary rows reflect the current server page.'
            : 'Summary rows show totals for the full report, not only filtered rows.'}
        </p>
      ) : null}
      <div className="erp-grid-viewport" style={{ height: preferences.height }}>
        <table className="erp-grid-table">
          <colgroup>
            {orderedColumns.map((column) => (
              <col key={column.key} style={{ width: preferences.widths[column.key] }} />
            ))}
          </colgroup>
          <thead>
            <tr>
              {orderedColumns.map((column) => {
                const isSorted = activeSort?.key === column.key
                return (
                  <th
                    key={column.key}
                    scope="col"
                    draggable
                    title="Drag to reorder this column"
                    onDragStart={(event) => {
                      draggedColumnRef.current = column.key
                      event.dataTransfer.effectAllowed = 'move'
                      event.dataTransfer.setData('text/plain', column.key)
                    }}
                    onDragOver={(event) => event.preventDefault()}
                    onDrop={(event) => {
                      event.preventDefault()
                      reorderColumn(column.key)
                    }}
                    onDragEnd={() => {
                      draggedColumnRef.current = null
                    }}
                  >
                    <button
                      type="button"
                      className="erp-grid-sort"
                      aria-label={`Sort by ${column.label}${isSorted ? ` ${activeSort.direction === 'asc' ? 'descending' : 'ascending'}` : ''}`}
                      onClick={() => changeSort(column.key)}
                    >
                      <span>{column.label}</span>
                      <span aria-hidden="true">{isSorted ? (activeSort.direction === 'asc' ? '▲' : '▼') : '↕'}</span>
                    </button>
                    <button
                      type="button"
                      className="erp-grid-column-resizer"
                      aria-label={`Resize ${column.label} column`}
                      onPointerDown={(event) => resizePointerDown(event, 'column', column.key)}
                      onKeyDown={(event) => {
                        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
                        event.preventDefault()
                        const delta = event.key === 'ArrowRight' ? 10 : -10
                        const width = clamp((preferences.widths[column.key] ?? 140) + delta, 72, 900)
                        setPreferences((current) => ({
                          ...current,
                          widths: { ...current.widths, [column.key]: width },
                        }))
                      }}
                    />
                  </th>
                )
              })}
            </tr>
            <tr className="erp-grid-filters">
              {orderedColumns.map((column) => (
                <th key={column.key}>
                  <input
                    type="search"
                    aria-label={`Filter ${column.label}`}
                    placeholder={`Filter ${column.label}`}
                    value={activeFilters[column.key] || ''}
                    onChange={(event) => changeFilter(column.key, event.target.value)}
                  />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {total === 0 && hasActiveFilters ? (
              <tr>
                <td colSpan={orderedColumns.length} className="erp-grid-empty">
                  No matching records
                </td>
              </tr>
            ) : pageSegments.length ? (
              pageSegments.flatMap((segment) => segment.rows.map(renderRow))
            ) : (
              <tr>
                <td colSpan={orderedColumns.length} className="erp-grid-empty">
                  {emptyMessage}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="erp-grid-print">
        <table className="erp-grid-table">
          <thead>
            <tr>
              {orderedColumns.map((column) => (
                <th key={column.key}>{column.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {filteredSegments.flatMap((segment) =>
              [...segment.before, ...segment.records, ...segment.after].map(renderRow),
            )}
          </tbody>
        </table>
      </div>
      <button
        type="button"
        className="erp-grid-height-resizer"
        aria-label="Resize report table height"
        title="Drag to resize table height"
        onPointerDown={(event) => resizePointerDown(event, 'height')}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
          event.preventDefault()
          const delta = event.key === 'ArrowDown' ? 20 : -20
          setPreferences((current) => ({
            ...current,
            height: clamp(current.height + delta, 180, 1200),
          }))
        }}
      >
        <span aria-hidden="true" />
      </button>
      <div className="erp-grid-pagination" aria-live="polite">
        <span>
          {total === 0
            ? 'No records'
            : `${firstRecord + 1}–${lastRecord} of ${total} records · ${pageSize} per page`}
        </span>
        <div>
          <button
            type="button"
            disabled={safePage <= 1}
            onClick={() => (remote ? remote.onPageChange(safePage - 1) : setPage(safePage - 1))}
          >
            Previous
          </button>
          <span>
            Page {safePage} of {totalPages}
          </span>
          <button
            type="button"
            disabled={safePage >= totalPages}
            onClick={() => (remote ? remote.onPageChange(safePage + 1) : setPage(safePage + 1))}
          >
            Next
          </button>
        </div>
      </div>
    </div>
  )
}

export function ErpDataGrid<Row>(props: Props<Row>) {
  const { product, user } = useAuth()
  const persistenceKey = `erp-grid:${product || 'default'}:${user?.id || 'anonymous'}:${props.storageKey}`
  return <ErpDataGridView key={persistenceKey} {...props} persistenceKey={persistenceKey} />
}
