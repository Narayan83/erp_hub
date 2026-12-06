import { FormEvent, useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { apiDelete, errMsg } from '../shared/hmsShared'

type Named = { id: string; code?: string | null; name: string }
type Template = {
  id: string
  code: string
  name: string
  body: string
  parameter_id?: string | null
  parameter_code?: string | null
  parameter_name?: string | null
  service_id?: string | null
  service_code?: string | null
  service_name?: string | null
  sort_order: number
}
type Mapping = { parameter_id: string; parameter_code?: string | null; parameter_name?: string | null }
type Mode = 'Create' | 'Modify' | 'Delete'
type Form = { code: string; name: string; service_id: string; parameter_id: string; body: string; sort_order: string }

const emptyForm = (): Form => ({
  code: '',
  name: '',
  service_id: '',
  parameter_id: '',
  body: '',
  sort_order: '0',
})

export function ResultTemplatePage() {
  const [mode, setMode] = useState<Mode>('Create')
  const [rows, setRows] = useState<Template[]>([])
  const [services, setServices] = useState<Named[]>([])
  const [parameters, setParameters] = useState<Named[]>([])
  const [availableParameters, setAvailableParameters] = useState<Named[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [form, setForm] = useState<Form>(emptyForm())
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    const [templates, labServices, params] = await Promise.all([
      api.get<Template[]>('/hospital/pathology/result-templates'),
      api.get<Named[]>('/hospital/pathology/lab-services'),
      api.get<Named[]>('/hospital/pathology/parameters'),
    ])
    setRows(templates || [])
    setServices(labServices || [])
    setParameters(params || [])
  }

  useEffect(() => {
    void load().catch((e) => setError(errMsg(e)))
  }, [])

  useEffect(() => {
    let active = true
    async function loadServiceParameters() {
      if (!form.service_id) {
        setAvailableParameters(parameters)
        return
      }
      try {
        const mappings = await api.get<Mapping[]>('/hospital/pathology/service-parameters', {
          service_id: form.service_id,
        })
        if (!active) return
        const mappedIds = new Set((mappings || []).map((mapping) => mapping.parameter_id))
        setAvailableParameters(parameters.filter((parameter) => mappedIds.has(parameter.id)))
        setError(null)
      } catch (e) {
        if (active) setError(errMsg(e))
      }
    }
    void loadServiceParameters()
    return () => { active = false }
  }, [form.service_id, parameters])

  useEffect(() => {
    if (mode === 'Create') {
      setSelectedId('')
      setForm(emptyForm())
    }
  }, [mode])

  function selectTemplate(id: string) {
    setSelectedId(id)
    const row = rows.find((item) => item.id === id)
    if (!row) {
      setForm(emptyForm())
      return
    }
    setForm({
      code: row.code || '',
      name: row.name || '',
      service_id: row.service_id || '',
      parameter_id: row.parameter_id || '',
      body: row.body || '',
      sort_order: String(row.sort_order ?? 0),
    })
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      if (mode === 'Delete') {
        if (!selectedId) throw new Error('Select a result template to delete')
        if (!window.confirm(`Delete template "${form.name}"?`)) return
        await apiDelete(`/hospital/pathology/result-templates/${selectedId}`)
        setOk('Result template deleted')
        setMode('Create')
      } else {
        if (!form.name.trim()) throw new Error('Template name is required')
        if (!form.body.trim()) throw new Error('Result text is required')
        const shared = {
          name: form.name.trim(),
          body: form.body.trim(),
          parameter_id: form.parameter_id || null,
          service_id: form.service_id || null,
          sort_order: Number(form.sort_order) || 0,
        }
        if (mode === 'Create') {
          await api.post('/hospital/pathology/result-templates', {
            ...shared,
            code: form.code.trim() || null,
          })
          setOk('Result template saved')
          setForm(emptyForm())
        } else {
          if (!selectedId) throw new Error('Select a result template to modify')
          await api.patch(`/hospital/pathology/result-templates/${selectedId}`, shared)
          setOk('Result template updated')
        }
      }
      await load()
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setBusy(false)
    }
  }

  const readOnly = mode === 'Delete'
  const parameterChoices = form.service_id ? availableParameters : parameters

  return (
    <div className="hms-page hms-pathology-page">
      <h1>Result Templates</h1>
      <div className="hint">
        Save ready-made result text to reuse from the Pathology Work List. A template can apply to a whole test or one parameter.
      </div>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}

      <div className="hms-toolbar">
        <label>Action</label>
        <select className="hms-field" style={{ width: 160 }} value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
          <option>Create</option><option>Modify</option><option>Delete</option>
        </select>
        <label>Select Template</label>
        <select className="hms-field" style={{ minWidth: 320 }} disabled={mode === 'Create'} value={selectedId} onChange={(e) => selectTemplate(e.target.value)}>
          <option value="">— Select —</option>
          {rows.map((row) => <option key={row.id} value={row.id}>{row.code} — {row.name}</option>)}
        </select>
      </div>

      <form className="hms-box" onSubmit={onSubmit}>
        <div className="hms-box-title">Result Template</div>
        <div className="hms-grid hms-grid-3" style={{ marginTop: 4 }}>
          <div className="hms-field-wrap">
            <label>Code</label>
            <input className="hms-field" placeholder="Auto" value={form.code} readOnly={mode !== 'Create'} onChange={(e) => setForm((p) => ({ ...p, code: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Name *</label>
            <input className="hms-field" required={!readOnly} readOnly={readOnly} value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>Sort Order</label>
            <input className="hms-field" type="number" min={0} readOnly={readOnly} value={form.sort_order} onChange={(e) => setForm((p) => ({ ...p, sort_order: e.target.value }))} />
          </div>
          <div className="hms-field-wrap">
            <label>For Test</label>
            <select className="hms-field" disabled={readOnly} value={form.service_id} onChange={(e) => setForm((p) => ({ ...p, service_id: e.target.value, parameter_id: '' }))}>
              <option value="">— Any Test —</option>
              {services.map((service) => <option key={service.id} value={service.id}>{service.code} — {service.name}</option>)}
            </select>
          </div>
          <div className="hms-field-wrap">
            <label>For Parameter</label>
            <select className="hms-field" disabled={readOnly} value={form.parameter_id} onChange={(e) => setForm((p) => ({ ...p, parameter_id: e.target.value }))}>
              <option value="">{form.service_id ? '— Whole Test —' : '— Any —'}</option>
              {parameterChoices.map((parameter) => <option key={parameter.id} value={parameter.id}>{parameter.code} — {parameter.name}</option>)}
            </select>
          </div>
          <div className="hms-field-wrap">
            <label>Result Text *</label>
            <textarea className="hms-field" required={!readOnly} readOnly={readOnly} rows={4} value={form.body} onChange={(e) => setForm((p) => ({ ...p, body: e.target.value }))} />
          </div>
        </div>
        <div className="hms-actions">
          <button className={`hms-btn ${mode === 'Delete' ? 'hms-btn-danger' : 'hms-btn-primary'}`} type="submit" disabled={busy}>
            {busy ? '…' : mode === 'Delete' ? 'Delete' : mode === 'Modify' ? 'Update' : 'Save'}
          </button>
          <button className="hms-btn" type="button" onClick={() => { setMode('Create'); setForm(emptyForm()); setSelectedId('') }}>Clear</button>
        </div>
      </form>

      <div className="hms-table-wrap">
        <table className="hms-table">
          <thead>
            <tr><th>Code</th><th>Name</th><th>Parameter</th><th>Lab Test</th><th>Sort</th></tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id}
                className={row.id === selectedId ? 'active' : ''}
                onClick={() => {
                  selectTemplate(row.id)
                  if (mode === 'Create') setMode('Modify')
                }}
              >
                <td>{row.code}</td><td>{row.name}</td><td>{row.parameter_name || 'Any'}</td><td>{row.service_name || 'Any'}</td><td>{row.sort_order}</td>
              </tr>
            ))}
            {!rows.length && <tr style={{ cursor: 'default' }}><td colSpan={5}>No result templates</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
