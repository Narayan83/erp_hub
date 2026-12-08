import { useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { LedgerModal } from '../components/LedgerModal'
import type { ScheduleRow } from '../types'
import { ErpDataGrid, type ErpGridQuery } from '../../components/ErpDataGrid'

type List = { items: ScheduleRow[]; total: number; page: number; page_size: number }
const PAGE_SIZE = 10

export function ShareSchedulePage() {
  const [rows, setRows] = useState<ScheduleRow[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState<ErpGridQuery>({
    filters: {},
    sort: { key: 'acno', direction: 'asc' },
  })
  const [open, setOpen] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const columns = useMemo(
    () => [
      {
        key: 'acno',
        label: 'ACNO',
        value: (row: ScheduleRow) => (
          <button className="linkish" type="button" onClick={() => setOpen(row.acno)}>
            {row.acno}
          </button>
        ),
        sortValue: (row: ScheduleRow) => row.acno,
        filterValue: (row: ScheduleRow) => row.acno,
      },
      {
        key: 'name',
        label: 'Name',
        value: (row: ScheduleRow) => (
          <>
            {row.name_en}
            <div className="kn muted">{row.name_kn}</div>
          </>
        ),
        sortValue: (row: ScheduleRow) => row.name_en,
        filterValue: (row: ScheduleRow) => `${row.name_en} ${row.name_kn}`,
      },
      {
        key: 'mobile',
        label: 'Mobile',
        value: (row: ScheduleRow) => row.mobile,
        sortValue: (row: ScheduleRow) => row.mobile,
        filterValue: (row: ScheduleRow) => row.mobile,
      },
      {
        key: 'share_nos',
        label: 'Shares',
        value: (row: ScheduleRow) => row.share_nos,
        sortValue: (row: ScheduleRow) => row.share_nos,
        filterValue: (row: ScheduleRow) => row.share_nos,
      },
      {
        key: 'addition',
        label: 'Addition',
        align: 'right' as const,
        value: (row: ScheduleRow) => row.addition_amount.toFixed(2),
        sortValue: (row: ScheduleRow) => row.addition_amount,
        filterValue: (row: ScheduleRow) => row.addition_amount.toFixed(2),
      },
      {
        key: 'deletion',
        label: 'Deletion',
        align: 'right' as const,
        value: (row: ScheduleRow) => row.deletion_amount.toFixed(2),
        sortValue: (row: ScheduleRow) => row.deletion_amount,
        filterValue: (row: ScheduleRow) => row.deletion_amount.toFixed(2),
      },
      {
        key: 'balance',
        label: 'Balance',
        align: 'right' as const,
        value: (row: ScheduleRow) => row.balance.toFixed(2),
        sortValue: (row: ScheduleRow) => row.balance,
        filterValue: (row: ScheduleRow) => row.balance.toFixed(2),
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
        .get<List>('/reports/share-schedule', {
          q: search.trim(),
          page,
          page_size: PAGE_SIZE,
          f_acno: query.filters.acno,
          f_name: query.filters.name,
          f_mobile: query.filters.mobile,
          f_share_nos: query.filters.share_nos,
          f_addition: query.filters.addition,
          f_deletion: query.filters.deletion,
          f_balance: query.filters.balance,
          sort_by: query.sort?.key ?? 'acno',
          sort_dir: query.sort?.direction ?? 'asc',
        })
        .then((result) => {
          if (!active) return
          setRows(result.items)
          setTotal(result.total)
          setPage(result.page)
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
  }, [page, query, search])

  function onQueryChange(next: ErpGridQuery) {
    setPage(1)
    setQuery(next)
  }

  return (
    <div>
      <h1>Share schedule</h1>
      <p className="hint">Click an account number to open that member ledger.</p>
      {error && <div className="error">{error}</div>}
      <div className="toolbar">
        <input
          className="input search"
          placeholder="Search ACNO, name, mobile…"
          value={search}
          onChange={(event) => {
            setPage(1)
            setSearch(event.target.value)
          }}
        />
        <span>{busy ? 'Loading…' : `${total} members`}</span>
      </div>
      <ErpDataGrid
        storageKey="kramcop-share-schedule"
        columns={columns}
        rows={rows}
        rowKey={(row) => String(row.acno)}
        remote={{
          page,
          pageSize: PAGE_SIZE,
          total,
          query,
          onPageChange: setPage,
          onQueryChange,
        }}
        emptyMessage={busy ? 'Loading…' : 'No members'}
      />
      {open != null && <LedgerModal acno={open} onClose={() => setOpen(null)} />}
    </div>
  )
}
