import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../../api/client'
import { ExportFormatButtons } from '../../components/generp/ExportFormatButtons'
import { ErpDataGrid, type ErpGridColumn } from '../../components/ErpDataGrid'
import { downloadExcel } from '../../lib/generp/exportExcel'
import { fmt } from '../../lib/generp/saleBillMath'
import type { StockBalance } from '../../generpTypes'

export function StockBalancesPage() {
  const [query, setQuery] = useState('')
  const [rows, setRows] = useState<StockBalance[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (q?: string) => {
    setBusy(true)
    setError('')
    try {
      const data = await api.get<StockBalance[]>('/stock/stock-balances', {
        q: q?.trim() || undefined,
      })
      setRows(data)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load balances')
      setRows([])
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const columns: ErpGridColumn<StockBalance>[] = [
    { key: 'product_code', label: 'Code', value: (row) => row.product_code || '—' },
    { key: 'product_name', label: 'Product', value: (row) => row.product_name || '—' },
    { key: 'unit', label: 'Unit', value: (row) => row.unit || '—' },
    {
      key: 'current_stock',
      label: 'Current Stock',
      align: 'right',
      value: (row) => fmt(Number(row.current_stock), 3),
      sortValue: (row) => Number(row.current_stock || 0),
    },
  ]

  return (
    <div className="settings-page">
      <h2>Consolidated Stock</h2>
      <p className="hint">Current stock on hand for all active products.</p>
      {error && <div className="error-banner">{error}</div>}

      <div className="settings-box" style={{ marginBottom: 16 }}>
        <div className="settings-field-row">
          <label className="settings-field" style={{ flex: 1 }}>
            <span>Search</span>
            <input
              className="input"
              placeholder="Product code or name…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void load(query)
              }}
            />
          </label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load(query)}>
              Search
            </button>
            {rows.length > 0 && (
              <ExportFormatButtons
                onExport={(format) =>
                  downloadExcel(
                    'consolidated-stock',
                    {
                      name: 'Consolidated Stock',
                      headers: ['Code', 'Product', 'Unit', 'Current Stock'],
                      rows: rows.map((r) => [
                        r.product_code || '',
                        r.product_name || '',
                        r.unit || '',
                        Number(r.current_stock || 0),
                      ]),
                    },
                    format,
                  )
                }
              />
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <ErpDataGrid
          storageKey="generp-consolidated-stock"
          columns={columns}
          rows={rows}
          rowKey={(row) => row.product_id}
          emptyMessage="No products found."
        />
      </div>
    </div>
  )
}
