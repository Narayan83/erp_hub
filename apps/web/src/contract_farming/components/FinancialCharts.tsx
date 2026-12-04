import type { ReactNode } from 'react'
import type { ChartPoint } from '../types'

const colors = ['#2f6b3a', '#c4a35a', '#527b9a', '#9c6b8f', '#cb7a45', '#6f8f6a', '#7b78a8', '#b25d5d']

function valueOf(point: ChartPoint) {
  return Number(point.value || 0)
}

function money(value: number) {
  return `₹ ${Math.abs(value).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function compactMoney(value: number) {
  return `₹${value.toLocaleString('en-IN', { notation: 'compact', maximumFractionDigits: 1 })}`
}

function ChartPanel({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: ReactNode
}) {
  return (
    <section className="panel cf-financial-chart">
      <div className="cf-chart-title">
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      {children}
    </section>
  )
}

export function IncomeExpenseTrend({ points }: { points: ChartPoint[] }) {
  const labels = [...new Set(points.map((point) => point.label))]
  const series = ['Income', 'Expense']
  const values = points.map(valueOf)
  const max = Math.max(...values, 1)
  const width = 760
  const height = 280
  const left = 64
  const right = 18
  const top = 18
  const bottom = 42
  const plotWidth = width - left - right
  const plotHeight = height - top - bottom
  const x = (index: number) => left + (labels.length < 2 ? plotWidth / 2 : (index / (labels.length - 1)) * plotWidth)
  const y = (value: number) => top + plotHeight - (value / max) * plotHeight
  const pathFor = (name: string) => {
    const data = labels.map((label, index) => ({
      x: x(index),
      y: y(valueOf(points.find((point) => point.label === label && point.series === name) || { label, value: 0, series: name })),
    }))
    return data.map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`).join(' ')
  }

  return (
    <ChartPanel title="Income and expense over time" description="Monthly totals show how cash flow changes over the selected period.">
      {!labels.length ? <p className="cf-chart-empty">No transaction data for this selection yet.</p> : (
        <>
          <div className="cf-chart-legend">
            {series.map((name, index) => (
              <span key={name}><i style={{ backgroundColor: index === 0 ? '#2f6b3a' : '#c46b37' }} />{name}</span>
            ))}
          </div>
          <div className="cf-svg-chart">
            <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Monthly income and expense line chart">
              {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
                const amount = max * fraction
                const lineY = y(amount)
                return (
                  <g key={fraction}>
                    <line x1={left} x2={width - right} y1={lineY} y2={lineY} className="cf-chart-gridline" />
                    <text x={left - 10} y={lineY + 4} textAnchor="end" className="cf-chart-axis">{compactMoney(amount)}</text>
                  </g>
                )
              })}
              {series.map((name, index) => (
                <g key={name} className={index === 0 ? 'cf-line-income' : 'cf-line-expense'}>
                  <path d={pathFor(name)} className="cf-line-path" />
                  {labels.map((label, pointIndex) => {
                    const point = points.find((item) => item.label === label && item.series === name)
                    return (
                      <circle
                        key={`${name}-${label}`}
                        cx={x(pointIndex)}
                        cy={y(point ? valueOf(point) : 0)}
                        r="4"
                        className="cf-line-dot"
                      >
                        <title>{`${label} · ${name}: ${money(point ? valueOf(point) : 0)}`}</title>
                      </circle>
                    )
                  })}
                </g>
              ))}
              {labels.map((label, index) => {
                const step = Math.max(1, Math.ceil(labels.length / 8))
                if (index % step !== 0 && index !== labels.length - 1) return null
                return <text key={label} x={x(index)} y={height - 12} textAnchor="middle" className="cf-chart-axis">{label}</text>
              })}
            </svg>
          </div>
        </>
      )}
    </ChartPanel>
  )
}

export function PhaseComparison({ points }: { points: ChartPoint[] }) {
  const labels = [...new Set(points.map((point) => point.label))]
  const max = Math.max(...points.map(valueOf), 1)
  const series = [
    { name: 'Receipts', label: 'Income', color: '#2f6b3a' },
    { name: 'Payments', label: 'Expense', color: '#c46b37' },
  ]

  return (
    <ChartPanel title="Income and expense by phase" description="Compare money received and spent in each farming phase.">
      {!labels.length ? <p className="cf-chart-empty">No phase transactions for this selection yet.</p> : (
        <>
          <div className="cf-chart-legend">
            {series.map((item) => <span key={item.name}><i style={{ backgroundColor: item.color }} />{item.label}</span>)}
          </div>
          <div className="cf-phase-bars">
            {labels.map((label) => (
              <div className="cf-phase-bar-group" key={label}>
                <div className="cf-phase-name" title={label}>{label}</div>
                {series.map((item) => {
                  const amount = valueOf(points.find((point) => point.label === label && point.series === item.name) || { label, value: 0, series: item.name })
                  return (
                    <div className="cf-comparison-row" key={item.name}>
                      <span>{item.label}</span>
                      <div className="cf-comparison-track">
                        <div style={{ width: `${(amount / max) * 100}%`, backgroundColor: item.color }} />
                      </div>
                      <strong>{money(amount)}</strong>
                    </div>
                  )
                })}
              </div>
            ))}
          </div>
        </>
      )}
    </ChartPanel>
  )
}

export function ExpenseBreakdown({ points }: { points: ChartPoint[] }) {
  const data = points.filter((point) => valueOf(point) > 0).sort((a, b) => valueOf(b) - valueOf(a))
  const total = data.reduce((sum, point) => sum + valueOf(point), 0)
  const radius = 52
  const circumference = 2 * Math.PI * radius
  let offset = 0

  return (
    <ChartPanel title="Where expenses go" description="Share of total spending by work type.">
      {!total ? <p className="cf-chart-empty">No expense data for this selection yet.</p> : (
        <div className="cf-donut-layout">
          <div className="cf-donut">
            <svg viewBox="0 0 128 128" role="img" aria-label="Expense share by work type">
              <circle cx="64" cy="64" r={radius} className="cf-donut-track" />
              {data.map((point, index) => {
                const length = (valueOf(point) / total) * circumference
                const circle = (
                  <circle
                    key={point.label}
                    cx="64"
                    cy="64"
                    r={radius}
                    fill="none"
                    stroke={colors[index % colors.length]}
                    strokeWidth="18"
                    strokeDasharray={`${length} ${circumference - length}`}
                    strokeDashoffset={-offset}
                    transform="rotate(-90 64 64)"
                  >
                    <title>{`${point.label}: ${money(valueOf(point))}`}</title>
                  </circle>
                )
                offset += length
                return circle
              })}
              <text x="64" y="60" textAnchor="middle" className="cf-donut-total">{money(total)}</text>
              <text x="64" y="77" textAnchor="middle" className="cf-donut-caption">total expense</text>
            </svg>
          </div>
          <ul className="cf-donut-legend">
            {data.map((point, index) => (
              <li key={point.label}>
                <i style={{ backgroundColor: colors[index % colors.length] }} />
                <span title={point.label}>{point.label}</span>
                <strong>{((valueOf(point) / total) * 100).toFixed(1)}%</strong>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartPanel>
  )
}

export function PartnerContributions({ points }: { points: ChartPoint[] }) {
  const data = [...points].sort((a, b) => valueOf(b) - valueOf(a)).slice(0, 8)
  const max = Math.max(...data.map(valueOf), 1)

  return (
    <ChartPanel title="Partner contributions" description="Highest partner receipts for the selected project scope.">
      {!data.length ? <p className="cf-chart-empty">No partner contributions for this selection yet.</p> : (
        <div className="cf-partner-bars">
          {data.map((point, index) => (
            <div className="cf-partner-row" key={point.label}>
              <div className="cf-partner-rank">{index + 1}</div>
              <div className="cf-partner-detail">
                <div className="cf-partner-label">
                  <span title={point.label}>{point.label}</span>
                  <strong>{money(valueOf(point))}</strong>
                </div>
                <div className="cf-partner-track">
                  <div style={{ width: `${(valueOf(point) / max) * 100}%`, backgroundColor: colors[index % colors.length] }} />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </ChartPanel>
  )
}
