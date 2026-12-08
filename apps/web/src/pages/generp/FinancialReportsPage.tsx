import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from '../../api/client'
import { ExportFormatButtons } from '../../components/generp/ExportFormatButtons'
import { ErpDataGrid, type ErpGridColumn } from '../../components/ErpDataGrid'
import { downloadExcel } from '../../lib/generp/exportExcel'
import { fmt, todayISO } from '../../lib/generp/saleBillMath'
import type { CashbookLedgerStatement } from '../../generpTypes'

function money(v: unknown) {
  return fmt(Number(v || 0))
}

function firstOfMonthISO() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

function fyStartISO(iso?: string) {
  const d = iso ? new Date(iso) : new Date()
  const y = d.getMonth() + 1 >= 4 ? d.getFullYear() : d.getFullYear() - 1
  return `${y}-04-01`
}

type DrillLedger = {
  kind: 'ledger'
  title: string
  ledgerId: string
  fromDate: string
  toDate: string
}

type DrillVoucher = {
  kind: 'voucher'
  title: string
  voucherId: string
}

type DrillStep = DrillLedger | DrillVoucher

type TrialBalance = {
  from_date: string
  to_date: string
  rows: Array<{
    ledger_id: string
    ledger_code: string
    ledger_name: string
    group_name: string
    ledger_type: string
    opening_debit: string | number
    opening_credit: string | number
    period_debit: string | number
    period_credit: string | number
    closing_debit: string | number
    closing_credit: string | number
  }>
  totals: Record<string, string | number>
}

type TrialBalanceGridRow = {
  gridId: string
  gridKind?: 'total'
  ledger_id: string
  ledger_code: string
  ledger_name: string
  group_name: string
  opening_debit: string | number
  opening_credit: string | number
  period_debit: string | number
  period_credit: string | number
  closing_debit: string | number
  closing_credit: string | number
}

type ProfitLoss = {
  from_date: string
  to_date: string
  income: Array<{
    ledger_id: string
    ledger_code: string
    ledger_name: string
    amount: string | number
  }>
  expense: Array<{
    ledger_id: string
    ledger_code: string
    ledger_name: string
    amount: string | number
  }>
  total_income: string | number
  total_expense: string | number
  net_profit: string | number
  net_loss: string | number
  net: string | number
}

type BalanceSheet = {
  as_of: string
  fy_from: string
  assets: Array<{
    ledger_id: string | null
    ledger_code: string
    ledger_name: string
    group_name: string
    amount: string | number
    is_pl_plug?: boolean
  }>
  liabilities: Array<{
    ledger_id: string | null
    ledger_code: string
    ledger_name: string
    group_name: string
    amount: string | number
    is_pl_plug?: boolean
  }>
  total_assets: string | number
  total_liabilities: string | number
}

type ReceiptPayment = {
  from_date: string
  to_date: string
  entries: Array<{
    id: string
    voucher_id: string
    voucher_no: string
    voucher_date: string
    entry_type: string
    ledger_code: string
    ledger_id: string
    party_code?: string | null
    narration?: string | null
    amount: string | number
  }>
  total_receipt: string | number
  total_payment: string | number
  net: string | number
}

type VoucherDetail = {
  id: string
  voucher_no: string
  voucher_date: string
  source_type: string
  party_code?: string | null
  party_name?: string | null
  narration?: string | null
  lines: Array<{
    id: string
    ledger_id: string
    ledger_code: string
    ledger_name: string
    debit_amount: string | number
    credit_amount: string | number
    narration?: string | null
  }>
}

function AmountLink({
  value,
  onClick,
  disabled,
}: {
  value: unknown
  onClick?: () => void
  disabled?: boolean
}) {
  const n = Number(value || 0)
  if (!n || disabled || !onClick) {
    return <span className="text-end d-block">{money(n)}</span>
  }
  return (
    <button type="button" className="rmp-amount-link text-end" onClick={onClick}>
      {money(n)}
    </button>
  )
}

type AmountReportGridRow = {
  gridId: string
  gridKind?: 'total'
  ledger_id: string | null
  ledger_code: string
  ledger_name: string
  group_name: string
  amount: string | number
  is_pl_plug?: boolean
}

function amountReportColumns(
  onOpen: (row: AmountReportGridRow) => void,
  includeGroup = true,
): ErpGridColumn<AmountReportGridRow>[] {
  return [
    {
      key: 'ledger',
      label: 'Ledger',
      value: (row) => `${row.ledger_code}${row.ledger_name ? ` — ${row.ledger_name}` : ''}`,
    },
    ...(includeGroup ? [{ key: 'group', label: 'Group', value: (row: AmountReportGridRow) => row.group_name }] : []),
    {
      key: 'amount',
      label: 'Amount',
      align: 'right',
      value: (row) =>
        row.gridKind === 'total' ? (
          money(row.amount)
        ) : (
          <AmountLink value={row.amount} disabled={!row.ledger_id || !!row.is_pl_plug} onClick={() => onOpen(row)} />
        ),
      sortValue: (row) => Number(row.amount || 0),
    },
  ]
}

function DrillPanel({
  stack,
  onBack,
  onClear,
  onOpenVoucher,
  children,
}: {
  stack: DrillStep[]
  onBack: () => void
  onClear: () => void
  onOpenVoucher?: (voucherId: string, title: string) => void
  children: ReactNode
}) {
  if (!stack.length) return null
  return (
    <div className="fin-drill">
      <div className="fin-drill-bar">
        <button type="button" className="btn" onClick={onBack}>
          ← Back
        </button>
        <button type="button" className="btn" onClick={onClear}>
          Close drill-down
        </button>
        <div className="fin-crumb">
          {stack.map((s, i) => (
            <span key={`${s.kind}-${i}`}>
              {i > 0 ? ' › ' : ''}
              <strong>{s.title}</strong>
            </span>
          ))}
        </div>
      </div>
      {children}
      {onOpenVoucher ? null : null}
    </div>
  )
}

function useDrill() {
  const [stack, setStack] = useState<DrillStep[]>([])
  const [ledgerData, setLedgerData] = useState<CashbookLedgerStatement | null>(null)
  const [voucherData, setVoucherData] = useState<VoucherDetail | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const loadTop = useCallback(async (step: DrillStep) => {
    setBusy(true)
    setError('')
    try {
      if (step.kind === 'ledger') {
        const data = await api.get<CashbookLedgerStatement>(`/cashbook/ledger/${step.ledgerId}`, {
          from_date: step.fromDate,
          to_date: step.toDate,
        })
        setLedgerData(data)
        setVoucherData(null)
      } else {
        const data = await api.get<VoucherDetail>(`/financial-reports/voucher/${step.voucherId}`)
        setVoucherData(data)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Drill-down failed')
    } finally {
      setBusy(false)
    }
  }, [])

  const openLedger = async (ledgerId: string, title: string, fromDate: string, toDate: string) => {
    const step: DrillLedger = { kind: 'ledger', title, ledgerId, fromDate, toDate }
    setStack((s) => [...s, step])
    await loadTop(step)
  }

  const openVoucher = async (voucherId: string, title: string) => {
    const step: DrillVoucher = { kind: 'voucher', title, voucherId }
    setStack((s) => [...s, step])
    await loadTop(step)
  }

  const back = async () => {
    setStack((prev) => {
      const next = prev.slice(0, -1)
      const top = next[next.length - 1]
      if (top) void loadTop(top)
      else {
        setLedgerData(null)
        setVoucherData(null)
      }
      return next
    })
  }

  const clear = () => {
    setStack([])
    setLedgerData(null)
    setVoucherData(null)
    setError('')
  }

  return {
    stack,
    ledgerData,
    voucherData,
    error,
    busy,
    openLedger,
    openVoucher,
    back,
    clear,
  }
}

function DrillBody({
  drill,
}: {
  drill: ReturnType<typeof useDrill>
}) {
  const entries = drill.ledgerData?.entries || []
  const ledgerColumns: ErpGridColumn<(typeof entries)[number]>[] = [
    { key: 'date', label: 'Date', value: (entry) => String(entry.voucher_date || '').slice(0, 10), sortValue: (entry) => String(entry.voucher_date || '') },
    {
      key: 'voucher',
      label: 'Voucher',
      value: (entry) => (
        <button
          type="button"
          className="rmp-amount-link"
          onClick={() => void drill.openVoucher(entry.voucher_id, entry.voucher_no)}
        >
          {entry.voucher_no}
        </button>
      ),
      sortValue: (entry) => entry.voucher_no,
    },
    { key: 'party', label: 'Party', value: (entry) => entry.party_code || '' },
    { key: 'narration', label: 'Narration', value: (entry) => entry.line_narration || entry.narration || '' },
    { key: 'debit', label: 'Debit', align: 'right', value: (entry) => money(entry.debit_amount), sortValue: (entry) => Number(entry.debit_amount || 0) },
    { key: 'credit', label: 'Credit', align: 'right', value: (entry) => money(entry.credit_amount), sortValue: (entry) => Number(entry.credit_amount || 0) },
    { key: 'balance', label: 'Balance', align: 'right', value: (entry) => money(entry.running_balance), sortValue: (entry) => Number(entry.running_balance || 0) },
  ]
  const top = drill.stack[drill.stack.length - 1]
  if (!top) return null

  if (drill.busy) return <p className="hint">Loading…</p>
  if (drill.error) return <div className="error-banner">{drill.error}</div>

  if (top.kind === 'ledger' && drill.ledgerData) {
    const d = drill.ledgerData
    return (
      <div>
        <p className="hint" style={{ fontWeight: 700 }}>
          {d.ledger_code} — {d.ledger_name} | Opening {money(d.opening_balance)} | Dr{' '}
          {money(d.total_debit)} | Cr {money(d.total_credit)} | Closing {money(d.closing_balance)}
        </p>
        <ErpDataGrid
          storageKey="generp-financial-drill-ledger"
          columns={ledgerColumns}
          rows={entries}
          rowKey={(entry) => entry.id}
        />
      </div>
    )
  }

  if (top.kind === 'voucher' && drill.voucherData) {
    const v = drill.voucherData
    return (
      <div>
        <p className="hint" style={{ fontWeight: 700 }}>
          {v.voucher_no} | {String(v.voucher_date).slice(0, 10)} | {v.source_type}
          {v.party_code ? ` | ${v.party_code} ${v.party_name || ''}` : ''}
        </p>
        {v.narration && <p className="hint">{v.narration}</p>}
        <ErpDataGrid
          storageKey="generp-financial-drill-voucher"
          columns={[
            { key: 'ledger', label: 'Ledger', value: (line) => `${line.ledger_code} — ${line.ledger_name}` },
            { key: 'narration', label: 'Narration', value: (line) => line.narration || '' },
            { key: 'debit', label: 'Debit', align: 'right', value: (line) => money(line.debit_amount), sortValue: (line) => Number(line.debit_amount || 0) },
            { key: 'credit', label: 'Credit', align: 'right', value: (line) => money(line.credit_amount), sortValue: (line) => Number(line.credit_amount || 0) },
          ]}
          rows={v.lines}
          rowKey={(line) => line.id}
        />
      </div>
    )
  }

  return null
}

/* ---------- Trial Balance ---------- */
export function TrialBalancePage() {
  const [fromDate, setFromDate] = useState(fyStartISO())
  const [toDate, setToDate] = useState(todayISO())
  const [data, setData] = useState<TrialBalance | null>(null)
  const [error, setError] = useState('')
  const drill = useDrill()

  const refresh = async () => {
    setError('')
    drill.clear()
    try {
      const res = await api.get<TrialBalance>('/financial-reports/trial-balance', {
        from_date: fromDate,
        to_date: toDate,
      })
      setData(res)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load')
    }
  }

  useEffect(() => {
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const trialRows: TrialBalanceGridRow[] = [
    ...(data?.rows || []).map((row) => ({ ...row, gridId: row.ledger_id })),
    ...(data
      ? [
          {
            gridId: 'total',
            gridKind: 'total' as const,
            ledger_id: '',
            ledger_code: 'Total',
            ledger_name: '',
            group_name: '',
            opening_debit: Number(data.totals.opening_debit || 0),
            opening_credit: Number(data.totals.opening_credit || 0),
            period_debit: Number(data.totals.period_debit || 0),
            period_credit: Number(data.totals.period_credit || 0),
            closing_debit: Number(data.totals.closing_debit || 0),
            closing_credit: Number(data.totals.closing_credit || 0),
          },
        ]
      : []),
  ]
  const amountColumn = (
    key: keyof Pick<
      TrialBalanceGridRow,
      'opening_debit' | 'opening_credit' | 'period_debit' | 'period_credit' | 'closing_debit' | 'closing_credit'
    >,
    label: string,
    opening = false,
  ): ErpGridColumn<TrialBalanceGridRow> => ({
    key,
    label,
    align: 'right',
    value: (row) =>
      row.gridKind === 'total' ? (
        money(row[key])
      ) : (
        <AmountLink
          value={row[key]}
          onClick={() =>
            void drill.openLedger(
              row.ledger_id,
              opening ? `${row.ledger_code} (opening)` : row.ledger_code,
              fromDate,
              toDate,
            )
          }
        />
      ),
    sortValue: (row) => Number(row[key] || 0),
  })
  const trialColumns: ErpGridColumn<TrialBalanceGridRow>[] = [
    {
      key: 'ledger',
      label: 'Ledger',
      value: (row) => row.gridKind === 'total' ? 'Total' : `${row.ledger_code} — ${row.ledger_name}`,
    },
    { key: 'group', label: 'Group', value: (row) => row.group_name },
    amountColumn('opening_debit', 'Op. Dr', true),
    amountColumn('opening_credit', 'Op. Cr', true),
    amountColumn('period_debit', 'Dr'),
    amountColumn('period_credit', 'Cr'),
    amountColumn('closing_debit', 'Cl. Dr'),
    amountColumn('closing_credit', 'Cl. Cr'),
  ]

  return (
    <div className="modify-page">
      <h2>Trial Balance</h2>
      <p className="modify-hint">
        Click any amount to open the ledger statement, then click a voucher number to see the entry
        lines.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <span className="field-label">From</span>
        <input className="input" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <span className="field-label">To</span>
        <input className="input" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <button type="button" className="btn btn-primary" onClick={() => void refresh()}>
          Refresh
        </button>
        {data && (
          <ExportFormatButtons
            onExport={(format) =>
              downloadExcel(
                `trial-balance-${fromDate}-to-${toDate}`,
                {
                  name: 'Trial Balance',
                  headers: ['Ledger', 'Group', 'Op. Dr', 'Op. Cr', 'Dr', 'Cr', 'Cl. Dr', 'Cl. Cr'],
                  rows: [
                    ...data.rows.map((r) => [
                      `${r.ledger_code} — ${r.ledger_name}`,
                      r.group_name,
                      Number(r.opening_debit || 0),
                      Number(r.opening_credit || 0),
                      Number(r.period_debit || 0),
                      Number(r.period_credit || 0),
                      Number(r.closing_debit || 0),
                      Number(r.closing_credit || 0),
                    ]),
                    [
                      'Total',
                      '',
                      Number(data.totals.opening_debit || 0),
                      Number(data.totals.opening_credit || 0),
                      Number(data.totals.period_debit || 0),
                      Number(data.totals.period_credit || 0),
                      Number(data.totals.closing_debit || 0),
                      Number(data.totals.closing_credit || 0),
                    ],
                  ],
                },
                format,
              )
            }
          />
        )}
      </div>

      {drill.stack.length > 0 ? (
        <DrillPanel stack={drill.stack} onBack={() => void drill.back()} onClear={drill.clear}>
          <DrillBody drill={drill} />
        </DrillPanel>
      ) : (
        data && (
          <>
            <ErpDataGrid
              storageKey="generp-trial-balance-report"
              columns={trialColumns}
              rows={trialRows}
              rowKey={(row) => row.gridId}
              rowKind={(row) => row.gridKind}
            />
          </>
        )
      )}
    </div>
  )
}

/* ---------- P&L ---------- */
export function ProfitAndLossPage() {
  const [fromDate, setFromDate] = useState(fyStartISO())
  const [toDate, setToDate] = useState(todayISO())
  const [data, setData] = useState<ProfitLoss | null>(null)
  const [error, setError] = useState('')
  const drill = useDrill()

  const refresh = async () => {
    setError('')
    drill.clear()
    try {
      setData(
        await api.get<ProfitLoss>('/financial-reports/profit-and-loss', {
          from_date: fromDate,
          to_date: toDate,
        }),
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load')
    }
  }

  useEffect(() => {
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const incomeRows: AmountReportGridRow[] = [
    ...(data?.income || []).map((row) => ({ ...row, gridId: row.ledger_id, group_name: '' })),
    ...(data
      ? [{
          gridId: 'income-total',
          gridKind: 'total' as const,
          ledger_id: null,
          ledger_code: 'Total Income',
          ledger_name: '',
          group_name: '',
          amount: data.total_income,
        }]
      : []),
  ]
  const expenseRows: AmountReportGridRow[] = [
    ...(data?.expense || []).map((row) => ({ ...row, gridId: row.ledger_id, group_name: '' })),
    ...(data
      ? [{
          gridId: 'expense-total',
          gridKind: 'total' as const,
          ledger_id: null,
          ledger_code: 'Total Expense',
          ledger_name: '',
          group_name: '',
          amount: data.total_expense,
        }]
      : []),
  ]
  const profitColumns = amountReportColumns(
    (row) => void drill.openLedger(row.ledger_id || '', row.ledger_code, fromDate, toDate),
    false,
  )

  return (
    <div className="modify-page">
      <h2>Profit &amp; Loss Account</h2>
      <p className="modify-hint">Click an amount to drill into that ledger’s entries for the period.</p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <span className="field-label">From</span>
        <input className="input" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <span className="field-label">To</span>
        <input className="input" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <button type="button" className="btn btn-primary" onClick={() => void refresh()}>
          Refresh
        </button>
        {data && (
          <ExportFormatButtons
            onExport={(format) =>
              downloadExcel(
                `profit-and-loss-${fromDate}-to-${toDate}`,
                [
                  {
                    name: 'Income',
                    headers: ['Ledger', 'Amount'],
                    rows: [
                      ...data.income.map((r) => [
                        `${r.ledger_code} — ${r.ledger_name}`,
                        Number(r.amount || 0),
                      ]),
                      ['Total income', Number(data.total_income || 0)],
                      ['Net profit', Number(data.net_profit || 0)],
                    ],
                  },
                  {
                    name: 'Expense',
                    headers: ['Ledger', 'Amount'],
                    rows: [
                      ...data.expense.map((r) => [
                        `${r.ledger_code} — ${r.ledger_name}`,
                        Number(r.amount || 0),
                      ]),
                      ['Total expense', Number(data.total_expense || 0)],
                      ['Net loss', Number(data.net_loss || 0)],
                    ],
                  },
                ],
                format,
              )
            }
          />
        )}
      </div>

      {drill.stack.length > 0 ? (
        <DrillPanel stack={drill.stack} onBack={() => void drill.back()} onClear={drill.clear}>
          <DrillBody drill={drill} />
        </DrillPanel>
      ) : (
        data && (
          <div className="fin-two-col">
            <div className="settings-box">
              <div className="settings-box-title">Income</div>
              <ErpDataGrid
                storageKey="generp-profit-loss-income"
                columns={profitColumns}
                rows={incomeRows}
                rowKey={(row) => row.gridId}
                rowKind={(row) => row.gridKind}
              />
            </div>
            <div className="settings-box">
              <div className="settings-box-title">Expense</div>
              <ErpDataGrid
                storageKey="generp-profit-loss-expense"
                columns={profitColumns}
                rows={expenseRows}
                rowKey={(row) => row.gridId}
                rowKind={(row) => row.gridKind}
              />
            </div>
            <p className="hint" style={{ fontWeight: 700, gridColumn: '1 / -1' }}>
              {Number(data.net) >= 0
                ? `Net Profit: ${money(data.net_profit)}`
                : `Net Loss: ${money(data.net_loss)}`}
            </p>
          </div>
        )
      )}
    </div>
  )
}

/* ---------- Balance Sheet ---------- */
export function BalanceSheetPage() {
  const [asOf, setAsOf] = useState(todayISO())
  const [data, setData] = useState<BalanceSheet | null>(null)
  const [error, setError] = useState('')
  const drill = useDrill()

  const refresh = async () => {
    setError('')
    drill.clear()
    try {
      setData(await api.get<BalanceSheet>('/financial-reports/balance-sheet', { as_of: asOf }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load')
    }
  }

  useEffect(() => {
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const openRow = (ledgerId: string | null, code: string, isPlug?: boolean) => {
    if (!ledgerId || isPlug) return
    const from = data?.fy_from || fyStartISO(asOf)
    void drill.openLedger(ledgerId, code, from, asOf)
  }

  const assetRows: AmountReportGridRow[] = [
    ...(data?.assets || []).map((row, index) => ({ ...row, gridId: `asset-${index}`, group_name: row.group_name || '' })),
    ...(data
      ? [{
          gridId: 'assets-total',
          gridKind: 'total' as const,
          ledger_id: null,
          ledger_code: 'Total Assets',
          ledger_name: '',
          group_name: '',
          amount: data.total_assets,
        }]
      : []),
  ]
  const liabilityRows: AmountReportGridRow[] = [
    ...(data?.liabilities || []).map((row, index) => ({ ...row, gridId: `liability-${index}`, group_name: row.group_name || '' })),
    ...(data
      ? [{
          gridId: 'liabilities-total',
          gridKind: 'total' as const,
          ledger_id: null,
          ledger_code: 'Total Liabilities',
          ledger_name: '',
          group_name: '',
          amount: data.total_liabilities,
        }]
      : []),
  ]
  const balanceColumns = amountReportColumns((row) =>
    openRow(row.ledger_id, row.ledger_code, row.is_pl_plug),
  )

  return (
    <div className="modify-page">
      <h2>Balance Sheet</h2>
      <p className="modify-hint">
        Click an amount to see the ledger movements that make up the balance, then open the voucher
        for the full entry.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <span className="field-label">As of</span>
        <input className="input" type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} />
        <button type="button" className="btn btn-primary" onClick={() => void refresh()}>
          Refresh
        </button>
        {data && (
          <ExportFormatButtons
            onExport={(format) =>
              downloadExcel(
                `balance-sheet-${asOf}`,
                [
                  {
                    name: 'Assets',
                    headers: ['Ledger', 'Group', 'Amount'],
                    rows: [
                      ...data.assets.map((r) => [
                        `${r.ledger_code} — ${r.ledger_name}`,
                        r.group_name,
                        Number(r.amount || 0),
                      ]),
                      ['Total assets', '', Number(data.total_assets || 0)],
                    ],
                  },
                  {
                    name: 'Liabilities',
                    headers: ['Ledger', 'Group', 'Amount'],
                    rows: [
                      ...data.liabilities.map((r) => [
                        `${r.ledger_code} — ${r.ledger_name}`,
                        r.group_name,
                        Number(r.amount || 0),
                      ]),
                      ['Total liabilities', '', Number(data.total_liabilities || 0)],
                    ],
                  },
                ],
                format,
              )
            }
          />
        )}
      </div>

      {drill.stack.length > 0 ? (
        <DrillPanel stack={drill.stack} onBack={() => void drill.back()} onClear={drill.clear}>
          <DrillBody drill={drill} />
        </DrillPanel>
      ) : (
        data && (
          <div className="fin-two-col">
            <div className="settings-box">
              <div className="settings-box-title">Assets</div>
              <ErpDataGrid
                storageKey="generp-balance-sheet-assets"
                columns={balanceColumns}
                rows={assetRows}
                rowKey={(row) => row.gridId}
                rowKind={(row) => row.gridKind}
              />
            </div>
            <div className="settings-box">
              <div className="settings-box-title">Liabilities &amp; Equity</div>
              <ErpDataGrid
                storageKey="generp-balance-sheet-liabilities"
                columns={balanceColumns}
                rows={liabilityRows}
                rowKey={(row) => row.gridId}
                rowKind={(row) => row.gridKind}
              />
            </div>
          </div>
        )
      )}
    </div>
  )
}

/* ---------- Receipt & Payment ---------- */
export function ReceiptPaymentReportPage() {
  const [fromDate, setFromDate] = useState(firstOfMonthISO())
  const [toDate, setToDate] = useState(todayISO())
  const [entryType, setEntryType] = useState<'all' | 'receipt' | 'payment'>('all')
  const [data, setData] = useState<ReceiptPayment | null>(null)
  const [error, setError] = useState('')
  const drill = useDrill()

  const refresh = async () => {
    setError('')
    drill.clear()
    try {
      setData(
        await api.get<ReceiptPayment>('/financial-reports/receipt-payment', {
          from_date: fromDate,
          to_date: toDate,
          entry_type: entryType,
        }),
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load')
    }
  }

  useEffect(() => {
    void refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const receiptColumns: ErpGridColumn<ReceiptPayment['entries'][number]>[] = [
    { key: 'date', label: 'Date', value: (entry) => String(entry.voucher_date || '').slice(0, 10), sortValue: (entry) => entry.voucher_date },
    {
      key: 'voucher',
      label: 'Voucher',
      value: (entry) => (
        <button
          type="button"
          className="rmp-amount-link"
          onClick={() => void drill.openVoucher(entry.voucher_id, entry.voucher_no)}
        >
          {entry.voucher_no}
        </button>
      ),
      sortValue: (entry) => entry.voucher_no,
    },
    { key: 'entry_type', label: 'Type', value: (entry) => entry.entry_type },
    { key: 'ledger_code', label: 'Cash/Bank', value: (entry) => entry.ledger_code },
    { key: 'party_code', label: 'Party', value: (entry) => entry.party_code || '' },
    { key: 'narration', label: 'Narration', value: (entry) => entry.narration || '' },
    {
      key: 'amount',
      label: 'Amount',
      align: 'right',
      value: (entry) => (
        <AmountLink
          value={entry.amount}
          onClick={() => void drill.openLedger(entry.ledger_id, entry.ledger_code, fromDate, toDate)}
        />
      ),
      sortValue: (entry) => Number(entry.amount || 0),
    },
  ]

  return (
    <div className="modify-page">
      <h2>Receipt &amp; Payment</h2>
      <p className="modify-hint">
        Cash/Bank receipts (debit) and payments (credit). Click amount or voucher to drill down.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <span className="field-label">From</span>
        <input className="input" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        <span className="field-label">To</span>
        <input className="input" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        <span className="field-label">Type</span>
        <select
          className="input"
          value={entryType}
          onChange={(e) => setEntryType(e.target.value as 'all' | 'receipt' | 'payment')}
        >
          <option value="all">All</option>
          <option value="receipt">Receipt</option>
          <option value="payment">Payment</option>
        </select>
        <button type="button" className="btn btn-primary" onClick={() => void refresh()}>
          Refresh
        </button>
        {data && (
          <ExportFormatButtons
            onExport={(format) =>
              downloadExcel(
                `receipt-payment-${fromDate}-to-${toDate}`,
                {
                  name: 'Receipt Payment',
                  headers: ['Date', 'Voucher', 'Type', 'Ledger', 'Party', 'Narration', 'Amount'],
                  rows: [
                    ...data.entries.map((e) => [
                      String(e.voucher_date || '').slice(0, 10),
                      e.voucher_no,
                      e.entry_type,
                      e.ledger_code,
                      e.party_code || '',
                      e.narration || '',
                      Number(e.amount || 0),
                    ]),
                    ['Total receipt', '', '', '', '', '', Number(data.total_receipt || 0)],
                    ['Total payment', '', '', '', '', '', Number(data.total_payment || 0)],
                    ['Net', '', '', '', '', '', Number(data.net || 0)],
                  ],
                },
                format,
              )
            }
          />
        )}
      </div>

      {drill.stack.length > 0 ? (
        <DrillPanel stack={drill.stack} onBack={() => void drill.back()} onClear={drill.clear}>
          <DrillBody drill={drill} />
        </DrillPanel>
      ) : (
        data && (
          <>
            <p className="hint" style={{ fontWeight: 700 }}>
              Receipts {money(data.total_receipt)} | Payments {money(data.total_payment)} | Net{' '}
              {money(data.net)}
            </p>
            <ErpDataGrid
              storageKey="generp-receipt-payment-report"
              columns={receiptColumns}
              rows={data.entries}
              rowKey={(entry) => entry.id}
              emptyMessage="No entries"
            />
          </>
        )
      )}
    </div>
  )
}
