import { useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { formatDateTime } from '../lib/dates'
import { ErpDataGrid, type ErpGridQuery } from '../../components/ErpDataGrid'

type Row = {
  id: string
  username: string
  action: string
  entity: string
  entity_id: string
  detail: string
  created_at: string
}
type Res = { items: Row[]; total: number; page: number }

const PAGE_SIZE = 10

export function AuditPage() {
  const [rows, setRows] = useState<Row[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState<ErpGridQuery>({
    filters: {},
    sort: { key: 'created_at', direction: 'desc' },
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const columns = useMemo(
    () => [
      {
        key: 'created_at',
        label: 'When',
        value: (row: Row) => formatDateTime(row.created_at),
        sortValue: (row: Row) => row.created_at,
        filterValue: (row: Row) => row.created_at,
      },
      {
        key: 'username',
        label: 'User',
        value: (row: Row) => row.username,
        sortValue: (row: Row) => row.username,
        filterValue: (row: Row) => row.username,
      },
      {
        key: 'action',
        label: 'Action',
        value: (row: Row) => row.action,
        sortValue: (row: Row) => row.action,
        filterValue: (row: Row) => row.action,
      },
      {
        key: 'entity',
        label: 'Entity',
        value: (row: Row) => row.entity,
        sortValue: (row: Row) => row.entity,
        filterValue: (row: Row) => row.entity,
      },
      {
        key: 'entity_id',
        label: 'Id',
        value: (row: Row) => row.entity_id,
        sortValue: (row: Row) => row.entity_id,
        filterValue: (row: Row) => row.entity_id,
      },
      {
        key: 'detail',
        label: 'Detail',
        value: (row: Row) => row.detail,
        sortValue: (row: Row) => row.detail,
        filterValue: (row: Row) => row.detail,
      },
    ],
    [],
  )

  useEffect(() => {
    let active = true
    const timer = window.setTimeout(() => {
      setBusy(true)
      setError('')
      void api
        .get<Res>('/audit', {
          page,
          page_size: PAGE_SIZE,
          f_created_at: query.filters.created_at,
          f_username: query.filters.username,
          f_action: query.filters.action,
          f_entity: query.filters.entity,
          f_entity_id: query.filters.entity_id,
          f_detail: query.filters.detail,
          sort_by: query.sort?.key ?? 'created_at',
          sort_dir: query.sort?.direction ?? 'desc',
        })
        .then((result) => {
          if (!active) return
          setRows(result.items)
          setTotal(result.total)
        })
        .catch((err: Error) => {
          if (!active) return
          setRows([])
          setTotal(0)
          setError(err.message)
        })
        .finally(() => {
          if (active) setBusy(false)
        })
    }, 250)
    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [page, query])

  function onQueryChange(next: ErpGridQuery) {
    setPage(1)
    setQuery(next)
  }

  return (
    <div>
      <h1>Audit trail</h1>
      {error && <div className="error">{error}</div>}
      <p className="hint">{busy ? 'Loading…' : `${total} events`}</p>
      <ErpDataGrid
        storageKey="kramcop-audit-trail"
        columns={columns}
        rows={rows}
        rowKey={(row) => row.id}
        remote={{
          page,
          pageSize: PAGE_SIZE,
          total,
          query,
          onPageChange: setPage,
          onQueryChange,
        }}
        emptyMessage={busy ? 'Loading…' : 'No audit events'}
      />
    </div>
  )
}
