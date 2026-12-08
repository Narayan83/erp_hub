import { useEffect, useMemo, useState } from 'react'
import { api, ApiError } from '../../api/client'
import { ExportFormatButtons } from '../../components/generp/ExportFormatButtons'
import { ErpDataGrid, type ErpGridColumn } from '../../components/ErpDataGrid'
import { downloadExcel, type SpreadsheetFormat } from '../../lib/generp/exportExcel'
import { fmt, todayISO } from '../../lib/generp/saleBillMath'
import type { Lot, Party, Product } from '../../generpTypes'

type Mode = 'barcode' | 'item' | 'movement'

type BarcodeRow = {
  date: string
  lot_name: string
  product_name: string
  product_code: string
  barcode: string
  cost_price: number
  sale_rate: number | null
  disc_pct: number | null
  net_sale_rate: number | null
  qty: number
  status: string
}

type BarcodeReport = {
  rows: BarcodeRow[]
  purchase_value: number
  sales_value: number
  margin: number
  margin_pct: number | null
}

type ItemRow = {
  product_id: string
  product_code: string
  product_name: string
  barcode_count: number
  qty_in: number
  qty_sold: number
  qty_remaining: number
  purchase_value: number
  sales_value: number
  balance_value: number
}

type MoveRow = {
  lot_name: string
  date: string | null
  product_code: string
  product_name: string
  p_qty: number
  p_rate: number
  p_amt: number
  pr_qty: number
  pr_rate: number
  pr_amt: number
  s_qty: number
  s_rate: number
  s_amt: number
  sr_qty: number
  sr_rate: number
  sr_amt: number
  ti_qty: number
  ti_rate: number
  ti_amt: number
  to_qty: number
  to_rate: number
  to_amt: number
  bal_qty: number
  bal_rate: number
  bal_amt: number
}

type MoveGridRow = MoveRow & { gridId: string; gridKind?: 'total' }

const TITLES: Record<Mode, string> = {
  barcode: 'Barcode Details',
  item: 'Item Code Stock',
  movement: 'Stock Report',
}

function n(v: number | null | undefined) {
  return v == null ? '' : fmt(v)
}

export function StockDetailReportsPage({ mode }: { mode: Mode }) {
  const [dateFrom, setDateFrom] = useState('2020-01-01')
  const [dateTo, setDateTo] = useState(todayISO())
  const [status, setStatus] = useState('not_sold')
  const [barcode, setBarcode] = useState('')
  const [hideRates, setHideRates] = useState(false)
  const [query, setQuery] = useState('')
  const [supplierId, setSupplierId] = useState('')
  const [productId, setProductId] = useState('')
  const [lotId, setLotId] = useState('')
  const [suppliers, setSuppliers] = useState<Party[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [lots, setLots] = useState<Lot[]>([])
  const [barcodeReport, setBarcodeReport] = useState<BarcodeReport | null>(null)
  const [itemRows, setItemRows] = useState<ItemRow[]>([])
  const [moveRows, setMoveRows] = useState<MoveRow[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void (async () => {
      const [parties, prods, lotRows] = await Promise.all([
        api.get<Party[]>('/parties', { party_type: 'vendor' }).catch(() => [] as Party[]),
        api.get<Product[]>('/products', { limit: 500 }).catch(() => [] as Product[]),
        api.get<Lot[]>('/stock/lots').catch(() => [] as Lot[]),
      ])
      setSuppliers(parties)
      setProducts(prods)
      setLots(lotRows)
    })()
  }, [])

  const load = async () => {
    setBusy(true)
    setError('')
    try {
      if (mode === 'barcode') {
        const data = await api.get<BarcodeReport>('/stock/reports/barcode-stock', {
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          status,
          barcode: barcode.trim() || undefined,
          hide_sale_rates: hideRates ? 'true' : 'false',
        })
        setBarcodeReport(data)
      } else if (mode === 'item') {
        const data = await api.get<ItemRow[]>('/stock/reports/item-stock', {
          q: query.trim() || undefined,
          product_id: productId || undefined,
        })
        setItemRows(data)
      } else {
        const data = await api.get<MoveRow[]>('/stock/reports/movement-stock', {
          supplier_id: supplierId || undefined,
          product_id: productId || undefined,
          lot_id: lotId || undefined,
          barcode: barcode.trim() || undefined,
        })
        setMoveRows(data)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load report')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    void load()
    // initial load only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])

  const exportReport = (format: SpreadsheetFormat) => {
    if (mode === 'barcode') {
      downloadExcel('barcode-stock', {
        name: 'Barcode Details',
        headers: ['Date', 'Lot', 'Product', 'Barcode', 'Cost', 'Sale rate', 'Disc %', 'Net sale', 'Qty'],
        rows: (barcodeReport?.rows || []).map((r) => [
          String(r.date || '').slice(0, 10),
          r.lot_name,
          r.product_name,
          r.barcode,
          r.cost_price,
          r.sale_rate ?? '',
          r.disc_pct ?? '',
          r.net_sale_rate ?? '',
          r.qty,
        ]),
      }, format)
      return
    }
    if (mode === 'item') {
      downloadExcel('item-stock', {
        name: 'Item Code Stock',
        headers: ['Code', 'Name', 'Barcodes', 'Qty in', 'Sold', 'Balance', 'Purchase value', 'Sales value'],
        rows: itemRows.map((r) => [
          r.product_code,
          r.product_name,
          r.barcode_count,
          r.qty_in,
          r.qty_sold,
          r.qty_remaining,
          r.purchase_value,
          r.sales_value,
        ]),
      }, format)
      return
    }
    downloadExcel('stock-report', {
      name: 'Stock Report',
      headers: [
        'Lot', 'Date', 'Code', 'Product',
        'P Qty', 'P Rate', 'P Amt',
        'PR Qty', 'PR Rate', 'PR Amt',
        'Sale Qty', 'Sale Rate', 'Sale Amt',
        'SR Qty', 'SR Rate', 'SR Amt',
        'In Qty', 'In Rate', 'In Amt',
        'Out Qty', 'Out Rate', 'Out Amt',
        'Bal Qty', 'Bal Rate', 'Bal Amt',
      ],
      rows: moveRows.map((r) => [
        r.lot_name, String(r.date || '').slice(0, 10), r.product_code, r.product_name,
        r.p_qty, r.p_rate, r.p_amt,
        r.pr_qty, r.pr_rate, r.pr_amt,
        r.s_qty, r.s_rate, r.s_amt,
        r.sr_qty, r.sr_rate, r.sr_amt,
        r.ti_qty, r.ti_rate, r.ti_amt,
        r.to_qty, r.to_rate, r.to_amt,
        r.bal_qty, r.bal_rate, r.bal_amt,
      ]),
    }, format)
  }

  const moveTotals = useMemo(() => {
    const keys = ['p_qty', 'p_amt', 'pr_qty', 'pr_amt', 's_qty', 's_amt', 'sr_qty', 'sr_amt', 'ti_qty', 'ti_amt', 'to_qty', 'to_amt', 'bal_qty', 'bal_amt'] as const
    const totals = Object.fromEntries(keys.map((k) => [k, 0])) as Record<(typeof keys)[number], number>
    for (const row of moveRows) {
      for (const k of keys) totals[k] += Number(row[k] || 0)
    }
    return totals
  }, [moveRows])

  const barcodeRows = (barcodeReport?.rows || []).map((row, index) => ({
    ...row,
    gridId: `${row.barcode}-${row.date}-${index}`,
  }))
  const barcodeColumns: ErpGridColumn<(typeof barcodeRows)[number]>[] = [
    { key: 'date', label: 'Date', value: (row) => String(row.date || '').slice(0, 10), sortValue: (row) => row.date },
    { key: 'lot_name', label: 'Lot Name', value: (row) => row.lot_name },
    { key: 'product_name', label: 'Product Name', value: (row) => row.product_name },
    { key: 'barcode', label: 'Barcode', value: (row) => row.barcode },
    { key: 'cost_price', label: 'Cost Price', align: 'right', value: (row) => fmt(row.cost_price), sortValue: (row) => row.cost_price },
    { key: 'sale_rate', label: 'Basic Sale Rate', align: 'right', value: (row) => n(row.sale_rate), sortValue: (row) => row.sale_rate },
    { key: 'disc_pct', label: 'Sale Discount %', align: 'right', value: (row) => n(row.disc_pct), sortValue: (row) => row.disc_pct },
    { key: 'net_sale_rate', label: 'Net Sale Rate', align: 'right', value: (row) => n(row.net_sale_rate), sortValue: (row) => row.net_sale_rate },
    { key: 'qty', label: 'Qty', align: 'right', value: (row) => fmt(row.qty, 0), sortValue: (row) => row.qty },
  ]
  const itemColumns: ErpGridColumn<ItemRow>[] = [
    { key: 'product_code', label: 'Code', value: (row) => row.product_code },
    { key: 'product_name', label: 'Name', value: (row) => row.product_name },
    { key: 'barcode_count', label: 'Barcodes', align: 'right', value: (row) => row.barcode_count, sortValue: (row) => row.barcode_count },
    { key: 'qty_in', label: 'Qty In', align: 'right', value: (row) => fmt(row.qty_in, 3), sortValue: (row) => row.qty_in },
    { key: 'qty_sold', label: 'Sold', align: 'right', value: (row) => fmt(row.qty_sold, 3), sortValue: (row) => row.qty_sold },
    { key: 'qty_remaining', label: 'Balance', align: 'right', value: (row) => fmt(row.qty_remaining, 3), sortValue: (row) => row.qty_remaining },
    { key: 'purchase_value', label: 'Purchase Value', align: 'right', value: (row) => fmt(row.purchase_value), sortValue: (row) => row.purchase_value },
    { key: 'sales_value', label: 'Sales Value', align: 'right', value: (row) => fmt(row.sales_value), sortValue: (row) => row.sales_value },
    { key: 'balance_value', label: 'Balance Value', align: 'right', value: (row) => fmt(row.balance_value), sortValue: (row) => row.balance_value },
  ]
  const moveGridRows: MoveGridRow[] = [
    ...moveRows.map((row, index) => ({ ...row, gridId: `row-${index}` })),
    {
      lot_name: 'Total',
      date: null,
      product_code: '',
      product_name: '',
      p_qty: moveTotals.p_qty,
      p_rate: 0,
      p_amt: moveTotals.p_amt,
      pr_qty: moveTotals.pr_qty,
      pr_rate: 0,
      pr_amt: moveTotals.pr_amt,
      s_qty: moveTotals.s_qty,
      s_rate: 0,
      s_amt: moveTotals.s_amt,
      sr_qty: moveTotals.sr_qty,
      sr_rate: 0,
      sr_amt: moveTotals.sr_amt,
      ti_qty: moveTotals.ti_qty,
      ti_rate: 0,
      ti_amt: moveTotals.ti_amt,
      to_qty: moveTotals.to_qty,
      to_rate: 0,
      to_amt: moveTotals.to_amt,
      bal_qty: moveTotals.bal_qty,
      bal_rate: 0,
      bal_amt: moveTotals.bal_amt,
      gridId: 'total',
      gridKind: 'total',
    },
  ]
  const movementColumn = (
    key: keyof MoveRow,
    label: string,
    precision = 2,
  ): ErpGridColumn<MoveGridRow> => ({
    key,
    label,
    align: 'right',
    value: (row) =>
      row.gridKind === 'total' && key.endsWith('_rate')
        ? ''
        : fmt(Number(row[key] || 0), precision),
    sortValue: (row) => Number(row[key] || 0),
  })
  const movementColumns: ErpGridColumn<MoveGridRow>[] = [
    { key: 'lot_name', label: 'Lot', value: (row) => row.lot_name },
    { key: 'date', label: 'Date', value: (row) => String(row.date || '').slice(0, 10), sortValue: (row) => row.date || '' },
    { key: 'product_code', label: 'Code', value: (row) => row.product_code },
    { key: 'product_name', label: 'Product', value: (row) => row.product_name },
    movementColumn('p_qty', 'Purchase Qty', 0),
    movementColumn('p_rate', 'Purchase Rate'),
    movementColumn('p_amt', 'Purchase Amount'),
    movementColumn('pr_qty', 'Purchase Return Qty', 0),
    movementColumn('pr_rate', 'Purchase Return Rate'),
    movementColumn('pr_amt', 'Purchase Return Amount'),
    movementColumn('s_qty', 'Sales Qty', 0),
    movementColumn('s_rate', 'Sales Rate'),
    movementColumn('s_amt', 'Sales Amount'),
    movementColumn('sr_qty', 'Sales Return Qty', 0),
    movementColumn('sr_rate', 'Sales Return Rate'),
    movementColumn('sr_amt', 'Sales Return Amount'),
    movementColumn('ti_qty', 'Transfer In Qty', 0),
    movementColumn('ti_rate', 'Transfer In Rate'),
    movementColumn('ti_amt', 'Transfer In Amount'),
    movementColumn('to_qty', 'Transfer Out Qty', 0),
    movementColumn('to_rate', 'Transfer Out Rate'),
    movementColumn('to_amt', 'Transfer Out Amount'),
    movementColumn('bal_qty', 'Balance Qty', 0),
    movementColumn('bal_rate', 'Balance Rate'),
    movementColumn('bal_amt', 'Balance Amount'),
  ]

  return (
    <div className="settings-page">
      <div className="settings-title-row">
        <h2>{TITLES[mode]}</h2>
        <ExportFormatButtons disabled={busy} onExport={exportReport} />
      </div>
      {error && <div className="error-banner">{error}</div>}

      {mode === 'barcode' ? (
        <>
          <div className="settings-field-row">
            <label className="settings-field">
              <span>From</span>
              <input className="input" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            </label>
            <label className="settings-field">
              <span>To</span>
              <input className="input" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
            </label>
            <label className="settings-field">
              <span>Barcode</span>
              <input className="input" value={barcode} onChange={(e) => setBarcode(e.target.value)} />
            </label>
          </div>
          <div className="settings-field-row" style={{ alignItems: 'center' }}>
            {(['not_sold', 'sold', 'transferred', 'all'] as const).map((key) => (
              <label key={key} style={{ marginRight: 12 }}>
                <input type="radio" name="bc-status" checked={status === key} onChange={() => setStatus(key)} />{' '}
                {key === 'not_sold' ? 'Not sold' : key === 'sold' ? 'Sold' : key === 'transferred' ? 'Transferred' : 'All'}
              </label>
            ))}
            <label>
              <input type="checkbox" checked={hideRates} onChange={(e) => setHideRates(e.target.checked)} /> Non sales rates
            </label>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load()}>
              View
            </button>
          </div>
          <ErpDataGrid
            storageKey="generp-barcode-stock-report"
            columns={barcodeColumns}
            rows={barcodeRows}
            rowKey={(row) => row.gridId}
          />
          {barcodeReport ? (
            <div className="settings-field-row">
              <span>Total Purchase Value {fmt(barcodeReport.purchase_value)}</span>
              <span>Total Sales Value {fmt(barcodeReport.sales_value)}</span>
              <span>Total Margin {fmt(barcodeReport.margin)}</span>
              <span>Total Margin % {barcodeReport.margin_pct == null ? '--------' : fmt(barcodeReport.margin_pct)}</span>
            </div>
          ) : null}
        </>
      ) : null}

      {mode === 'item' ? (
        <>
          <div className="settings-field-row">
            <label className="settings-field">
              <span>Item</span>
              <input className="input" placeholder="Code or name" value={query} onChange={(e) => setQuery(e.target.value)} />
            </label>
            <label className="settings-field">
              <span>Product</span>
              <select className="input" value={productId} onChange={(e) => setProductId(e.target.value)}>
                <option value="">All</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} {p.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load()}>
              View
            </button>
          </div>
          <ErpDataGrid
            storageKey="generp-item-stock-report"
            columns={itemColumns}
            rows={itemRows}
            rowKey={(row) => row.product_id}
          />
        </>
      ) : null}

      {mode === 'movement' ? (
        <>
          <div className="settings-field-row">
            <label className="settings-field">
              <span>Supplier</span>
              <select className="input" value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
                <option value="">All</option>
                {suppliers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="settings-field">
              <span>Product</span>
              <select className="input" value={productId} onChange={(e) => setProductId(e.target.value)}>
                <option value="">All</option>
                {products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="settings-field">
              <span>Lot</span>
              <select className="input" value={lotId} onChange={(e) => setLotId(e.target.value)}>
                <option value="">All</option>
                {lots.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.code} {l.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="settings-field">
              <span>Barcode</span>
              <input className="input" value={barcode} onChange={(e) => setBarcode(e.target.value)} />
            </label>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load()}>
              Stock report
            </button>
          </div>
          <ErpDataGrid
            storageKey="generp-stock-movement-report"
            columns={movementColumns}
            rows={moveGridRows}
            rowKey={(row) => row.gridId}
            rowKind={(row) => row.gridKind}
          />
        </>
      ) : null}
    </div>
  )
}
