import { useEffect, useState } from 'react'
import { api } from '../api/client'
import {
  ExpenseBreakdown,
  IncomeExpenseTrend,
  PartnerContributions,
  PhaseComparison,
} from '../components/FinancialCharts'
import type { Charts, Ledger, Project, ReportLedger, ReportSummary, Transaction } from '../types'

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
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{level === 'project' ? 'Project' : level === 'phase' ? 'Phase' : level === 'ledger' ? 'Ledger' : 'Date'}</th>
              {level === 'voucher' ? (
                <>
                  <th>Voucher</th>
                  <th>Entry type</th>
                  <th>Work type / Party</th>
                  <th>Income</th>
                  <th>Expense</th>
                  <th>Narration</th>
                </>
              ) : (
                <>
                  <th>Income</th>
                  <th>Expense</th>
                  <th>Profit / Loss</th>
                  <th>Vouchers</th>
                </>
              )}
            </tr>
          </thead>
          <tbody>
            {level === 'project' && rows.map((row) => (
              <tr key={row.project_id}>
                <td><button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openProject(row)}>{row.project_name}</button></td>
                <td className="money">₹ {money(row.receipts)}</td>
                <td className="money">₹ {money(row.payments)}</td>
                <td className="money">{profitOrLoss(row.balance)}</td>
                <td>{row.txn_count}</td>
              </tr>
            ))}
            {level === 'phase' && rows.map((row) => (
              <tr key={row.phase_id}>
                <td><button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openPhase(row)}>{row.phase_name}</button></td>
                <td className="money">₹ {money(row.receipts)}</td>
                <td className="money">₹ {money(row.payments)}</td>
                <td className="money">{profitOrLoss(row.balance)}</td>
                <td>{row.txn_count}</td>
              </tr>
            ))}
            {level === 'ledger' && ledgerRows.map((row) => (
              <tr key={row.ledger_id}>
                <td><button className="cf-report-drill" type="button" disabled={loading} onClick={() => void openLedger(row)}>{row.ledger_code} — {row.ledger_name}</button></td>
                <td className="money">₹ {money(row.receipts)}</td>
                <td className="money">₹ {money(row.payments)}</td>
                <td className="money">{profitOrLoss(row.balance)}</td>
                <td>{row.txn_count}</td>
              </tr>
            ))}
            {level === 'voucher' && transactions.map((transaction) => (
              <tr key={transaction.id}>
                <td>{transaction.txn_date}</td>
                <td>{transaction.reference || `Voucher ${transaction.id.slice(0, 8)}`}</td>
                <td><span className={`badge ${transaction.entry_type}`}>{transaction.entry_type}</span></td>
                <td>{[transaction.work_type_name, transaction.party_name].filter(Boolean).join(' / ') || '—'}</td>
                <td className="money">{transaction.entry_type === 'credit' ? `₹ ${money(transaction.amount)}` : '—'}</td>
                <td className="money">{transaction.entry_type === 'debit' ? `₹ ${money(transaction.amount)}` : '—'}</td>
                <td>{transaction.narration || '—'}</td>
              </tr>
            ))}
            {!loading && (
              (level === 'project' && rows.length === 0) ||
              (level === 'phase' && rows.length === 0) ||
              (level === 'ledger' && ledgerRows.length === 0) ||
              (level === 'voucher' && transactions.length === 0)
            ) && <tr><td colSpan={level === 'voucher' ? 7 : 5}>No report entries found.</td></tr>}
          </tbody>
        </table>
      </div>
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
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Type</th>
              <th>Amount</th>
              <th>Running</th>
              <th>Narration</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td>{r.txn_date}</td>
                <td>
                  <span className={`badge ${r.entry_type}`}>{r.entry_type}</span>
                </td>
                <td className="money">₹ {money(r.amount)}</td>
                <td className="money">₹ {money(r.running_balance)}</td>
                <td>{r.narration}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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
