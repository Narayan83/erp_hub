import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { ErpDataGrid, type ErpGridColumn } from '../../components/ErpDataGrid'
import {
  ExpenseBreakdown,
  IncomeExpenseTrend,
  PartnerContributions,
  PhaseComparison,
} from '../components/FinancialCharts'
import type { Charts, Ledger, Project, ReportLedger, ReportSummary, Transaction } from '../types'

type ReportGridRow = {
  id: string
  cells: Record<string, ReactNode>
}

function money(v: number | string) {
  return Number(v || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })
}

export function SummaryReportPage() {
  const [rows, setRows] = useState<ReportSummary[]>([])
  const [ledgerRows, setLedgerRows] = useState<ReportLedger[]>([])
  const [transactions, setTransactions] = useState<Transaction[]>([])
  const [selectedProject, setSelectedProject] = useState<ReportSummary | null>(null)
  const [selectedPhase, setSelectedPhase] = useState<ReportSummary | null>(null)
  const [selectedLedger, setSelectedLedger] = useState<ReportLedger | null>(null)
  const [level, setLevel] = useState<'project' | 'phase' | 'ledger' | 'voucher'>('project')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    void (async () => {
      try {
        setRows(await api.get<ReportSummary[]>('/reports/summary', { by_phase: 0 }))
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load project report')
      }
    })()
  }, [])

  const openProject = async (project: ReportSummary) => {
    setError('')
    setLoading(true)
    try {
      const phases = await api.get<ReportSummary[]>('/reports/summary', {
        by_phase: 1,
        project_id: project.project_id || undefined,
      })
      setSelectedProject(project)
      setRows(phases)
      setLevel('phase')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load phase report')
    } finally {
      setLoading(false)
    }
  }

  const openPhase = async (phase: ReportSummary) => {
    if (!selectedProject?.project_id || !phase.phase_id) return
    setError('')
    setLoading(true)
    try {
      const ledgers = await api.get<ReportLedger[]>('/reports/ledger-summary', {
        project_id: selectedProject.project_id,
        phase_id: phase.phase_id,
      })
      setSelectedPhase(phase)
      setLedgerRows(ledgers)
      setLevel('ledger')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load ledger report')
    } finally {
      setLoading(false)
    }
  }

  const openLedger = async (ledger: ReportLedger) => {
    if (!selectedProject?.project_id || !selectedPhase?.phase_id) return
    setError('')
    setLoading(true)
    try {
      const vouchers = await api.get<Transaction[]>('/transactions', {
        project_id: selectedProject.project_id,
        phase_id: selectedPhase.phase_id,
        ledger_id: ledger.ledger_id,
      })
      setSelectedLedger(ledger)
      setTransactions(vouchers)
      setLevel('voucher')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load vouchers')
    } finally {
      setLoading(false)
    }
  }

  const showProjects = () => {
    setSelectedProject(null)
    setSelectedPhase(null)
    setSelectedLedger(null)
    setLevel('project')
  }

  const showPhases = () => {
    setSelectedPhase(null)
    setSelectedLedger(null)
    setLevel('phase')
  }

  const showLedgers = () => {
    setSelectedLedger(null)
    setLevel('ledger')
  }

  const profitOrLoss = (balance: number | string) => {
    const value = Number(balance || 0)
    return (
      <span className={value < 0 ? 'cf-loss' : 'cf-profit'}>
        {value < 0 ? 'Loss' : 'Profit'} ₹ {money(Math.abs(value))}
      </span>
    )
  }

  const reportRows: ReportGridRow[] =
    level === 'project'
      ? rows.map((row, index) => ({
          id: `${row.project_id || row.project_name || 'project'}-${index}`,
          cells: {
            name: (
              <button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openProject(row)}>
                {row.project_name}
              </button>
            ),
            income: `₹ ${money(row.receipts)}`,
            expense: `₹ ${money(row.payments)}`,
            balance: profitOrLoss(row.balance),
            count: row.txn_count,
          },
        }))
      : level === 'phase'
        ? rows.map((row, index) => ({
            id: `${row.phase_id || row.phase_name || 'phase'}-${index}`,
            cells: {
              name: (
                <button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openPhase(row)}>
                  {row.phase_name}
                </button>
              ),
              income: `₹ ${money(row.receipts)}`,
              expense: `₹ ${money(row.payments)}`,
              balance: profitOrLoss(row.balance),
              count: row.txn_count,
            },
          }))
        : level === 'ledger'
          ? ledgerRows.map((row) => ({
              id: row.ledger_id,
              cells: {
                name: (
                  <button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openLedger(row)}>
                    {row.ledger_code} — {row.ledger_name}
                  </button>
                ),
                income: `₹ ${money(row.receipts)}`,
                expense: `₹ ${money(row.payments)}`,
                balance: profitOrLoss(row.balance),
                count: row.txn_count,
              },
            }))
          : transactions.map((transaction) => ({
              id: transaction.id,
              cells: {
                name: transaction.txn_date,
                voucher: transaction.reference || `Voucher ${transaction.id.slice(0, 8)}`,
                type: <span className={`badge ${transaction.entry_type}`}>{transaction.entry_type}</span>,
                work: [transaction.work_type_name, transaction.party_name].filter(Boolean).join(' / ') || '—',
                income: transaction.entry_type === 'credit' ? `₹ ${money(transaction.amount)}` : '—',
                expense: transaction.entry_type === 'debit' ? `₹ ${money(transaction.amount)}` : '—',
                narration: transaction.narration || '—',
              },
            }))

  const reportColumns: ErpGridColumn<ReportGridRow>[] =
    level === 'voucher'
      ? [
          { key: 'name', label: 'Date', value: (row) => row.cells.name },
          { key: 'voucher', label: 'Voucher', value: (row) => row.cells.voucher },
          { key: 'type', label: 'Entry type', value: (row) => row.cells.type },
          { key: 'work', label: 'Work type / Party', value: (row) => row.cells.work },
          { key: 'income', label: 'Income', align: 'right', value: (row) => row.cells.income },
          { key: 'expense', label: 'Expense', align: 'right', value: (row) => row.cells.expense },
          { key: 'narration', label: 'Narration', value: (row) => row.cells.narration },
        ]
      : [
          {
            key: 'name',
            label: level === 'project' ? 'Project' : level === 'phase' ? 'Phase' : 'Ledger',
            value: (row) => row.cells.name,
          },
          { key: 'income', label: 'Income', align: 'right', value: (row) => row.cells.income },
          { key: 'expense', label: 'Expense', align: 'right', value: (row) => row.cells.expense },
          { key: 'balance', label: 'Profit / Loss', align: 'right', value: (row) => row.cells.balance },
          { key: 'count', label: 'Vouchers', align: 'right', value: (row) => row.cells.count },
        ]

  return (
    <div>
      <h1>Project income &amp; expense report</h1>
      <p className="hint">Drill down from project to phase, ledger, and individual vouchers.</p>
      {error && <div className="error">{error}</div>}
      <nav className="cf-report-breadcrumb" aria-label="Report drill-down">
        <button className="btn ghost" type="button" onClick={showProjects}>Projects</button>
        {selectedProject && (
          <>
            <span>›</span>
            <button className="btn ghost" type="button" onClick={showPhases}>{selectedProject.project_name}</button>
          </>
        )}
        {selectedPhase && (
          <>
            <span>›</span>
            <button className="btn ghost" type="button" onClick={showLedgers}>{selectedPhase.phase_name}</button>
          </>
        )}
        {selectedLedger && (
          <>
            <span>›</span>
            <span>{selectedLedger.ledger_name}</span>
          </>
        )}
      </nav>
      {loading && <p className="hint" role="status">Loading report…</p>}
      <ErpDataGrid
        storageKey={`contract-farming-report-${level}`}
        columns={reportColumns}
        rows={reportRows}
        rowKey={(row) => row.id}
        emptyMessage="No report entries found."
      />
    </div>
  )
}

export function LedgerReportPage() {
  const [ledgers, setLedgers] = useState<Ledger[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [ledgerId, setLedgerId] = useState('')
  const [projectId, setProjectId] = useState('')
  const [rows, setRows] = useState<
    {
      txn_date: string
      entry_type: string
      amount: number
      running_balance: number
      narration: string
    }[]
  >([])
  const [error, setError] = useState('')

  useEffect(() => {
    void (async () => {
      try {
        setLedgers(await api.get<Ledger[]>('/ledgers'))
        setProjects(await api.get<Project[]>('/projects'))
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed')
      }
    })()
  }, [])

  const load = async () => {
    setError('')
    try {
      setRows(
        await api.get('/reports/ledger', {
          ledger_id: ledgerId || undefined,
          project_id: projectId || undefined,
        }),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed')
    }
  }

  const gridRows = rows.map((row, index) => ({
    id: `${row.txn_date}-${index}`,
    txn_date: row.txn_date,
    entry_type: row.entry_type,
    amount: row.amount,
    running_balance: row.running_balance,
    narration: row.narration,
  }))
  const gridColumns: ErpGridColumn<(typeof gridRows)[number]>[] = [
    { key: 'txn_date', label: 'Date', value: (row) => row.txn_date },
    {
      key: 'entry_type',
      label: 'Type',
      value: (row) => <span className={`badge ${row.entry_type}`}>{row.entry_type}</span>,
    },
    {
      key: 'amount',
      label: 'Amount',
      align: 'right',
      value: (row) => `₹ ${money(row.amount)}`,
      sortValue: (row) => row.amount,
    },
    {
      key: 'running_balance',
      label: 'Running',
      align: 'right',
      value: (row) => `₹ ${money(row.running_balance)}`,
      sortValue: (row) => row.running_balance,
    },
    { key: 'narration', label: 'Narration', value: (row) => row.narration },
  ]

  return (
    <div>
      <h1>Ledger report</h1>
      <p className="hint">Running balance for a ledger (optionally filtered by project).</p>
      {error && <div className="error">{error}</div>}
      <div className="panel row">
        <label>
          Ledger
          <select className="input" value={ledgerId} onChange={(e) => setLedgerId(e.target.value)}>
            <option value="">All</option>
            {ledgers.map((l) => (
              <option key={l.id} value={l.id}>
                {l.code} — {l.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Project
          <select className="input" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
            <option value="">All</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <button className="btn primary" type="button" onClick={() => void load()}>
          Run
        </button>
      </div>
      <ErpDataGrid
        storageKey={`contract-farming-ledger-report-${ledgerId}-${projectId}`}
        columns={gridColumns}
        rows={gridRows}
        rowKey={(row) => row.id}
      />
    </div>
  )
}

export function ChartsPage() {
  const [charts, setCharts] = useState<Charts | null>(null)
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const load = async (pid?: string) => {
    setError('')
    setLoading(true)
    try {
      setCharts(await api.get<Charts>('/reports/charts', { project_id: pid || undefined }))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load charts')
      setCharts(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void (async () => {
      try {
        setProjects(await api.get<Project[]>('/projects'))
        await load()
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load projects')
      }
    })()
  }, [])

  const total = (label: string) =>
    Number(charts?.receipts_vs_payments.find((point) => point.label === label)?.value || 0)
  const income = total('Receipts')
  const expense = total('Payments')
  const net = income - expense

  return (
    <div>
      <h1>Financial insights</h1>
      <p className="hint">Understand project cash flow, phase performance, spending, and partner contributions.</p>
      {error && <div className="error">{error}</div>}
      <div className="panel row">
        <label>
          Show insights for
          <select
            className="input"
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value)
              void load(e.target.value)
            }}
          >
            <option value="">All projects</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {loading && <p className="hint" role="status">Updating financial insights…</p>}
      {charts && (
        <>
          <div className="cf-chart-summary">
            <div className="cf-chart-stat cf-chart-stat-income">
              <span>Total income</span>
              <strong>₹ {income.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</strong>
              <small>All recorded receipts</small>
            </div>
            <div className="cf-chart-stat cf-chart-stat-expense">
              <span>Total expense</span>
              <strong>₹ {expense.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</strong>
              <small>All recorded payments</small>
            </div>
            <div className={`cf-chart-stat ${net < 0 ? 'is-loss' : 'is-profit'}`}>
              <span>{net < 0 ? 'Net loss' : 'Net profit'}</span>
              <strong>₹ {Math.abs(net).toLocaleString('en-IN', { maximumFractionDigits: 0 })}</strong>
              <small>Income minus expense</small>
            </div>
          </div>
          <div className="cf-financial-chart-grid">
            <IncomeExpenseTrend points={charts.monthly_trend} />
            <PhaseComparison points={charts.by_phase} />
            <ExpenseBreakdown points={charts.by_work_type} />
            <PartnerContributions points={charts.by_partner} />
          </div>
        </>
      )}
    </div>
  )
}
