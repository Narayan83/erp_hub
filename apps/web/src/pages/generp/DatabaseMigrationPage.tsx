import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { isSuperAdmin } from '../../auth/roles'

type MdbTable = {
  key: string
  label: string
  mdb_table: string
  group: string
  default_selected: boolean
  notes?: string
  exists?: boolean
  source_rows?: number
  count_label?: string
  migratable?: boolean
}

const TOKEN_KEY = 'erp_token'
const DEFAULT_MDB_PASSWORD = 'nabkrk@123'

export function DatabaseMigrationPage() {
  const { user } = useAuth()
  const isAdmin = isSuperAdmin(user)
  const [password, setPassword] = useState('')
  const [replaceExisting, setReplaceExisting] = useState(false)
  const [dryRun, setDryRun] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [log, setLog] = useState('')
  const [progress, setProgress] = useState<{ percent: number; message: string } | null>(null)

  const [mdbFile, setMdbFile] = useState<File | null>(null)
  const [mdbPath, setMdbPath] = useState('')
  const [mdbPassword, setMdbPassword] = useState(DEFAULT_MDB_PASSWORD)
  const [mdbFileToken, setMdbFileToken] = useState<string | null>(null)
  const [mdbLoadedName, setMdbLoadedName] = useState<string | null>(null)
  const [mdbTables, setMdbTables] = useState<MdbTable[]>([])
  const [mdbSelected, setMdbSelected] = useState<Record<string, boolean>>({})

  const append = useCallback((line: string) => {
    setLog((prev) => (prev ? `${prev}\n${line}` : line))
  }, [])

  const loadMdbDefaults = useCallback(async () => {
    const data = await api.get<{ tables: MdbTable[] }>('/admin/mdb-migrate/defaults')
    setMdbTables(data.tables)
    setMdbSelected((current) => {
      const next: Record<string, boolean> = {}
      for (const row of data.tables) {
        next[row.key] = current[row.key] ?? Boolean(row.default_selected)
      }
      return next
    })
  }, [])

  useEffect(() => {
    if (!isAdmin) return
    setError(null)
    void (async () => {
      try {
        await loadMdbDefaults()
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      }
    })()
  }, [isAdmin, loadMdbDefaults])

  const checkAll = useCallback(() => {
    setMdbSelected((current) => {
      const next: Record<string, boolean> = {}
      for (const row of mdbTables) next[row.key] = true
      return next
    })
  }, [mdbTables])

  const uncheckAll = useCallback(() => {
    setMdbSelected((current) => {
      const next: Record<string, boolean> = {}
      for (const row of mdbTables) next[row.key] = false
      return next
    })
  }, [mdbTables])

  async function inspectMdb(): Promise<string | null> {
    if (!mdbFile && !mdbFileToken && !mdbPath.trim()) {
      fail('Select an .mdb file (or enter the local MDB file path).')
      return null
    }
    const formData = new FormData()
    if (mdbFile) {
      formData.append('file', mdbFile)
    } else if (mdbFileToken) {
      formData.append('file_token', mdbFileToken)
    }
    if (mdbPath.trim() && !mdbFile) {
      formData.append('mdb_path', mdbPath.trim())
    }
    formData.append('mdb_password', mdbPassword)

    const data = await api.upload<{
      ok: boolean
      message: string
      file_token: string | null
      file_name: string | null
      tables: MdbTable[]
      mdb_tables: string[]
    }>('/admin/mdb-migrate/inspect', formData)

    setMdbFileToken(data.file_token || null)
    setMdbLoadedName(data.file_name || null)
    setMdbTables(data.tables || [])
    setMdbSelected((current) => {
      const next: Record<string, boolean> = {}
      for (const row of (data.tables || [])) {
        next[row.key] = current[row.key] ?? Boolean(row.default_selected)
      }
      return next
    })
    append(`${data.message}.`)
    return data.file_token || null
  }

  async function testMdb() {
    setBusy(true)
    setError(null)
    try {
      await inspectMdb()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  async function runMdb() {
    const selected = Object.entries(mdbSelected)
      .filter(([, on]) => on)
      .map(([key]) => key)
    if (!password.trim()) {
      fail('Enter the maintenance password (2015 — same password as Reset Database).')
      return
    }
    if (!selected.length) {
      fail('Select at least one table to migrate.')
      return
    }
    if (!mdbFile && !mdbFileToken && !mdbPath.trim()) {
      fail('Select an .mdb file (or enter the local MDB file path).')
      return
    }
    setBusy(true)
    setError(null)
    setLog('')
    setProgress({ percent: 0, message: 'Preparing MDB file…' })
    let seenLogs = 0
    try {
      let tokenToUse = mdbFileToken
      if (mdbFile && !tokenToUse) {
        tokenToUse = await inspectMdb()
      }
      await api.post('/admin/mdb-migrate/start', {
        password,
        mdb_password: mdbPassword,
        file_token: tokenToUse,
        mdb_path: tokenToUse ? null : mdbPath.trim() || null,
        selected_keys: selected,
        replace_existing: replaceExisting,
        dry_run: dryRun,
      })
      while (true) {
        const job = await api.get<{
          running: boolean
          done: boolean
          percent: number
          message: string
          error: string | null
          log_lines?: string[]
        }>('/admin/mdb-migrate/progress')
        const message = job.message || 'Working…'
        setProgress({ percent: Number(job.percent) || 0, message })
        if (Array.isArray(job.log_lines) && job.log_lines.length > seenLogs) {
          for (const line of job.log_lines.slice(seenLogs)) {
            append(line)
          }
          seenLogs = job.log_lines.length
        }
        if (job.error) {
          setError(job.error)
          break
        }
        if (job.done) break
        if (!job.running) {
          fail('MDB migration stopped before it finished. Click Run Migration again.')
          break
        }
        await new Promise((resolve) => window.setTimeout(resolve, 400))
      }
    } catch (e) {
      fail(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  function fail(message: string) {
    setError(message)
    append(message)
  }

  if (!isAdmin) {
    return (
      <div className="settings-page">
        <h2>Database Migration</h2>
        <div className="error-banner">Only a Super Admin can run database migration.</div>
      </div>
    )
  }

  const migratableCount = mdbTables.filter((r) => r.migratable).length
  const selectedCount = Object.values(mdbSelected).filter(Boolean).length

  return (
    <div className="settings-page">
      <h2>Database Migration</h2>
      <p className="hint">
        Migrate Product Master from a legacy MS Access (.mdb) file. Reads CMASTER rows where
        mrk = 0 and sw = 'IT' and writes them into Product Master. Maintenance password is the
        same as Reset Database (default 2015).
      </p>
      {error ? <div className="error-banner">{error}</div> : null}

      <div className="settings-box">
        <div className="settings-box-title">MDB Source File</div>
        <label className="settings-field">
          <span>Select MDB file</span>
          <input
            className="input"
            type="file"
            accept=".mdb,.accdb"
            disabled={busy}
            onChange={(e) => {
              const picked = e.target.files?.[0] || null
              setMdbFile(picked)
              setMdbFileToken(null)
              setMdbLoadedName(null)
              setError(null)
            }}
          />
        </label>
        <label className="settings-field">
          <span>Or local file path (optional)</span>
          <input
            className="input"
            value={mdbPath}
            disabled={busy}
            onChange={(e) => {
              setMdbPath(e.target.value)
              if (e.target.value.trim()) {
                setMdbFile(null)
                setMdbFileToken(null)
              }
            }}
            placeholder="e.g. C:\Users\Administrator\Desktop\data.mdb"
          />
        </label>
        <label className="settings-field">
          <span>MDB file password</span>
          <input
            className="input"
            type="password"
            value={mdbPassword}
            disabled={busy}
            onChange={(e) => setMdbPassword(e.target.value)}
            placeholder="Password for the .mdb file (default nabkrk@123)"
          />
        </label>
        <div className="settings-field-row">
          <button className="btn" type="button" disabled={busy} onClick={() => void testMdb()}>
            Test &amp; Load MDB
          </button>
          {mdbLoadedName ? (
            <span className="hint" style={{ marginLeft: 8 }}>
              Loaded: <strong>{mdbLoadedName}</strong>
            </span>
          ) : null}
        </div>
      </div>

      <div className="settings-box">
        <div className="settings-box-title">Tables to migrate</div>
        <div className="settings-field-row">
          <button className="btn" type="button" disabled={busy} onClick={() => void checkAll()}>
            Check All
          </button>
          <button className="btn" type="button" disabled={busy} onClick={() => void uncheckAll()}>
            Uncheck All
          </button>
          <span className="hint" style={{ marginLeft: 12 }}>
            {migratableCount} migratable table(s) · {selectedCount} selected
          </span>
        </div>
        {mdbTables.length === 0 ? (
          <div className="hint">No tables found. Click "Test &amp; Load MDB" to inspect the file.</div>
        ) : (
          mdbTables.map((row) => (
            <label key={row.key} style={{ display: 'block', marginBottom: 6 }}>
              <input
                type="checkbox"
                checked={Boolean(mdbSelected[row.key])}
                disabled={busy || !row.migratable}
                onChange={(e) =>
                  setMdbSelected((s) => ({ ...s, [row.key]: e.target.checked }))
                }
              />{' '}
              {row.label}
              {row.count_label ? ` (${row.count_label})` : ''}
              {row.notes ? <span className="hint"> — {row.notes}</span> : null}
              {!row.migratable && <span className="hint" style={{ marginLeft: 8 }}> (not migratable)</span>}
            </label>
          ))
        )}
      </div>

      <div className="settings-box">
        <div className="settings-box-title">Run</div>
        <label className="settings-field">
          <span>Maintenance password</span>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Same password as Reset Database"
          />
        </label>
        <label style={{ display: 'block', marginBottom: 4 }}>
          <input
            type="checkbox"
            checked={replaceExisting}
            onChange={(e) => setReplaceExisting(e.target.checked)}
          />{' '}
          Replace existing rows in the selected tables
        </label>
        <label style={{ display: 'block', marginBottom: 8 }}>
          <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} /> Dry
          run (read only — nothing is saved)
        </label>
        {error ? <div className="error-banner">{error}</div> : null}
        {progress ? (
          <div>
            <div className="hint">{progress.message}</div>
            <div
              style={{
                width: '100%',
                height: 8,
                background: '#e2e8f0',
                borderRadius: 4,
                overflow: 'hidden',
                marginTop: 4,
              }}
              role="progressbar"
              aria-valuenow={progress.percent}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <span
                style={{
                  display: 'block',
                  width: `${Math.max(0, Math.min(progress.percent, 100))}%`,
                  height: '100%',
                  background: '#2563eb',
                }}
              />
            </div>
          </div>
        ) : null}
        <div className="settings-field-row">
          <button
            className="btn btn-primary"
            type="button"
            disabled={busy}
            onClick={() => void runMdb()}
          >
            {busy
              ? `Migrating ${progress?.percent ?? 0}%`
              : dryRun
                ? 'Dry run'
                : 'Run Migration'}
          </button>
        </div>
        <div style={{ marginTop: 8, fontFamily: 'monospace', fontSize: 12, color: '#475569' }}>
          {log || 'Log'}
        </div>
      </div>
    </div>
  )
}
