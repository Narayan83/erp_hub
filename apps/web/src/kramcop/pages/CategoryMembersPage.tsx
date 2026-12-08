import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { ErpDataGrid, type ErpGridQuery } from '../../components/ErpDataGrid'
import type { Category, Member, MemberList } from '../types'

export function CategoryMembersPage() {
  const [categories, setCategories] = useState<Category[]>([])
  const [code, setCode] = useState('')
  const [rows, setRows] = useState<Member[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState<ErpGridQuery>({
    filters: {},
    sort: { key: 'acno', direction: 'asc' },
  })
  const [busy, setBusy] = useState(false)
  const [printRows, setPrintRows] = useState<Member[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get<Category[]>('/categories')
      .then((list) => {
        setCategories(list)
        const def = list.find((c) => c.is_default) ?? list[0]
        if (def) setCode(def.code)
      })
      .catch((err: Error) => setError(err.message))
  }, [])

  useEffect(() => {
    if (!code) return
    let active = true
    const timer = window.setTimeout(() => {
      setBusy(true)
      setError('')
      void api
        .get<MemberList>('/members', {
          category: code,
          page,
          page_size: 10,
          f_acno: query.filters.acno,
          f_name_en: query.filters.name_en,
          f_name_kn: query.filters.name_kn,
          f_village: query.filters.village,
          f_mobile: query.filters.mobile,
          sort_by: query.sort?.key ?? 'acno',
          sort_dir: query.sort?.direction ?? 'asc',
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
  }, [code, page, query])

  const columns = useMemo(
    () => [
      {
        key: 'acno',
        label: 'ACNO',
        value: (member: Member) => member.acno,
        sortValue: (member: Member) => member.acno,
        filterValue: (member: Member) => member.acno,
      },
      {
        key: 'name_en',
        label: 'Name',
        value: (member: Member) => member.name_en,
        sortValue: (member: Member) => member.name_en,
        filterValue: (member: Member) => member.name_en,
      },
      {
        key: 'name_kn',
        label: 'Kannada',
        value: (member: Member) => <span className="kn">{member.name_kn}</span>,
        sortValue: (member: Member) => member.name_kn,
        filterValue: (member: Member) => member.name_kn,
      },
      {
        key: 'village',
        label: 'Village',
        value: (member: Member) => <span className="kn">{member.village_kn || member.village_en}</span>,
        sortValue: (member: Member) => member.village_kn || member.village_en,
        filterValue: (member: Member) => `${member.village_kn} ${member.village_en}`,
      },
      {
        key: 'mobile',
        label: 'Mobile',
        value: (member: Member) => member.mobile,
        sortValue: (member: Member) => member.mobile,
        filterValue: (member: Member) => member.mobile,
      },
    ],
    [],
  )

  const onQueryChange = useCallback((next: ErpGridQuery) => {
    setPage(1)
    setQuery(next)
  }, [])

  async function printAll() {
    if (!code || busy) return
    setBusy(true)
    setError('')
    try {
      const first = await api.get<MemberList>('/members', {
        category: code,
        page: 1,
        page_size: 200,
        sort_by: 'acno',
        sort_dir: 'asc',
      })
      const pageCount = Math.ceil(first.total / 200)
      const rest = await Promise.all(
        Array.from({ length: Math.max(0, pageCount - 1) }, (_, index) =>
          api.get<MemberList>('/members', {
            category: code,
            page: index + 2,
            page_size: 200,
            sort_by: 'acno',
            sort_dir: 'asc',
          }),
        ),
      )
      setPrintRows([...(first.items || []), ...rest.flatMap((result) => result.items || [])])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to prepare print report')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!printRows) return
    const cleanup = () => setPrintRows(null)
    window.addEventListener('afterprint', cleanup)
    window.print()
    return () => window.removeEventListener('afterprint', cleanup)
  }, [printRows])

  return (
    <div>
      <h1>Category-wise members</h1>
      {error && <div className="error">{error}</div>}
      <div className="toolbar">
        <label>
          Category
          <select
            className="input"
            value={code}
            onChange={(e) => {
              setCode(e.target.value)
              setPage(1)
            }}
          >
            {categories.map((c) => (
              <option key={c.id} value={c.code}>
                {c.code} · {c.name_en}
              </option>
            ))}
          </select>
        </label>
        <span>{busy ? 'Loading…' : `${total} members`}</span>
        <button className="btn" type="button" disabled={busy || !total} onClick={() => void printAll()}>
          Print
        </button>
      </div>
      {error && <div className="error">{error}</div>}
      <div className="no-print">
        <ErpDataGrid
          storageKey={`kramcop-category-members-${code || 'default'}`}
          columns={columns}
          rows={rows}
          rowKey={(member) => member.id}
          remote={{
            page,
            pageSize: 10,
            total,
            query,
            onPageChange: setPage,
            onQueryChange,
          }}
          emptyMessage={busy ? 'Loading…' : 'No members in this category'}
        />
      </div>
      {printRows ? (
        <div className="print-only">
          <h1>Category-wise members — {categories.find((category) => category.code === code)?.name_en || code}</h1>
          <table>
            <thead>
              <tr>
                <th>ACNO</th>
                <th>Name</th>
                <th>Kannada</th>
                <th>Village</th>
                <th>Mobile</th>
              </tr>
            </thead>
            <tbody>
              {printRows.map((member) => (
                <tr key={member.id}>
                  <td>{member.acno}</td>
                  <td>{member.name_en}</td>
                  <td className="kn">{member.name_kn}</td>
                  <td className="kn">{member.village_kn || member.village_en}</td>
                  <td>{member.mobile}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  )
}
