import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, ApiError } from '../../api/client'
import { ExportFormatButtons } from '../../components/generp/ExportFormatButtons'
import { Typeahead } from '../../components/generp/Typeahead'
import { ErpDataGrid, type ErpGridColumn } from '../../components/ErpDataGrid'
import { downloadExcel } from '../../lib/generp/exportExcel'
import { fmt } from '../../lib/generp/saleBillMath'
import type { Party, PartyLedgerDetails, PartyScheduleRow } from '../../generpTypes'

function money(v: unknown) {
  return fmt(Number(v || 0))
}

type Kind = 'debtor' | 'creditor'

function groupName(kind: Kind) {
  return kind === 'creditor' ? 'Sundry Creditors' : 'Sundry Debtors'
}

export function PartySchedulePage({ kind }: { kind: Kind }) {
  const noun = kind === 'creditor' ? 'Supplier' : 'Customer'
  const [rows, setRows] = useState<PartyScheduleRow[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      const data = await api.get<PartyScheduleRow[]>('/reports/sundry-debtors', {
        group_name: groupName(kind),
      })
      setRows(data)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load schedule')
    } finally {
      setBusy(false)
    }
  }, [kind])

  useEffect(() => {
    void load()
  }, [load])

  const total = rows.reduce((s, r) => s + Number(r.balance || 0), 0)
  const balLabel = kind === 'creditor' ? 'Balance (Cr)' : 'Balance (Dr)'
  const columns = useMemo<ErpGridColumn<PartyScheduleRow>[]>(
    () => [
      { key: 'name', label: 'Name', value: (row) => row.name, sortValue: (row) => row.name },
      { key: 'debit', label: 'Debit', align: 'right', value: (row) => money(row.debit), sortValue: (row) => Number(row.debit || 0) },
      { key: 'credit', label: 'Credit', align: 'right', value: (row) => money(row.credit), sortValue: (row) => Number(row.credit || 0) },
      { key: 'balance', label: balLabel, align: 'right', value: (row) => money(row.balance), sortValue: (row) => Number(row.balance || 0) },
    ],
    [balLabel],
  )

  return (
    <div className="modify-page">
      <h2>{noun} Schedule</h2>
      <p className="modify-hint">
        Outstanding {noun.toLowerCase()} balances from posted bills and payments.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load()}>
          Refresh
        </button>
        <ExportFormatButtons
          disabled={!rows.length}
          onExport={(format) =>
            downloadExcel(
              `${noun.toLowerCase()}-schedule`,
              {
                name: `${noun} Schedule`,
                headers: ['Name', 'Debit', 'Credit', balLabel],
                rows: rows.map((r) => [r.name, Number(r.debit || 0), Number(r.credit || 0), Number(r.balance || 0)]),
              },
              format,
            )
          }
        />
        <span className="hint">
          Total outstanding: {money(total)} · {rows.length} {noun.toLowerCase()}(s)
        </span>
      </div>
      <ErpDataGrid
        storageKey={`generp-${kind}-schedule`}
        columns={columns}
        rows={rows}
        rowKey={(row) => row.ledger_id}
        emptyMessage={busy ? 'Loading…' : `No outstanding ${noun.toLowerCase()}s.`}
      />
    </div>
  )
}

export function PartyDetailsReportPage({ kind }: { kind: Kind }) {
  const noun = kind === 'creditor' ? 'Supplier' : 'Customer'
  const partyType = kind === 'creditor' ? 'vendor' : 'customer'
  const [parties, setParties] = useState<Party[]>([])
  const [party, setParty] = useState<Party | null>(null)
  const [partyText, setPartyText] = useState('')
  const [data, setData] = useState<PartyLedgerDetails | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void (async () => {
      try {
        const list = await api.get<Party[]>('/parties', { party_type: partyType })
        setParties(list)
      } catch (err) {
        setError(err instanceof ApiError ? err.message : `Failed to load ${noun.toLowerCase()}s`)
      }
    })()
  }, [partyType, noun])

  const load = async () => {
    if (!party?.id) {
      setError(`Select a ${noun.toLowerCase()}.`)
      return
    }
    setBusy(true)
    setError('')
    try {
      const details = await api.get<PartyLedgerDetails>('/reports/debtor-details', {
        party_id: party.id,
      })
      setData(details)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load details')
    } finally {
      setBusy(false)
    }
  }

  const closing = Number(data?.closing_balance || 0)
  const closingLabel =
    closing < -0.005 ? `${money(Math.abs(closing))} Cr` : closing > 0.005 ? `${money(closing)} Dr` : money(0)
  const columns = useMemo<ErpGridColumn<PartyLedgerDetails['rows'][number]>[]>(
    () => [
      { key: 'entry_date', label: 'Date', value: (row) => String(row.entry_date || '').slice(0, 10), sortValue: (row) => String(row.entry_date || '') },
      { key: 'voucher_type', label: 'Type', value: (row) => row.voucher_type, sortValue: (row) => row.voucher_type },
      { key: 'voucher_no', label: 'No', value: (row) => row.voucher_no, sortValue: (row) => row.voucher_no },
      { key: 'narration', label: 'Narration', value: (row) => row.narration || '', sortValue: (row) => row.narration || '' },
      { key: 'debit', label: 'Debit', align: 'right', value: (row) => money(row.debit), sortValue: (row) => Number(row.debit || 0) },
      { key: 'credit', label: 'Credit', align: 'right', value: (row) => money(row.credit), sortValue: (row) => Number(row.credit || 0) },
      { key: 'balance', label: 'Balance', align: 'right', value: (row) => money(row.balance), sortValue: (row) => Number(row.balance || 0) },
    ],
    [],
  )

  return (
    <div className="modify-page">
      <h2>{noun} Details</h2>
      <p className="modify-hint">
        Individual {noun.toLowerCase()} ledger — bills, payments, and running balance.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="sb-row">
        <span className="field-label">{noun}</span>
        <div style={{ minWidth: 260, flex: 1 }}>
          <Typeahead
            value={partyText}
            onChange={(v) => {
              setPartyText(v)
              setParty(null)
            }}
            items={parties}
            getLabel={(p) => `${p.code || ''} — ${p.name}`}
            getKey={(p) => p.id}
            placeholder={`Search ${noun.toLowerCase()}`}
            onSelect={(p) => {
              setParty(p)
              setPartyText(`${p.code || ''} — ${p.name}`)
            }}
          />
        </div>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void load()}>
          Show
        </button>
        {data && (
          <ExportFormatButtons
            onExport={(format) =>
              downloadExcel(
                `${noun.toLowerCase()}-details-${party?.code || 'party'}`,
                {
                  name: `${noun} Details`,
                  headers: ['Date', 'Type', 'No', 'Narration', 'Debit', 'Credit', 'Balance'],
                  rows: (data.rows || []).map((r) => [
                    String(r.entry_date || '').slice(0, 10),
                    r.voucher_type,
                    r.voucher_no,
                    r.narration || '',
                    Number(r.debit || 0),
                    Number(r.credit || 0),
                    Number(r.balance || 0),
                  ]),
                },
                format,
              )
            }
          />
        )}
      </div>
      {data && (
        <>
          <p className="hint">
            {data.ledger_name} · Opening {money(data.opening_balance)} · Closing {closingLabel}
          </p>
          <ErpDataGrid
            storageKey={`generp-${kind}-details-${data.ledger_id}`}
            columns={columns}
            rows={data.rows || []}
            rowKey={(row, index) => `${row.voucher_no}-${row.entry_date}-${index}`}
            emptyMessage="No entries"
          />
        </>
      )}
    </div>
  )
}

export function SupplierSchedulePage() {
  return <PartySchedulePage kind="creditor" />
}

export function SupplierDetailsPage() {
  return <PartyDetailsReportPage kind="creditor" />
}

export function CustomerSchedulePage() {
  return <PartySchedulePage kind="debtor" />
}

export function CustomerDetailsPage() {
  return <PartyDetailsReportPage kind="debtor" />
}
