import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../../../api/client'
import { Typeahead } from '../../../components/generp/Typeahead'
import { openHospitalReport } from '../billing/report'
import type { Doctor, Patient, PayMode } from '../billing/types'
import { errMsg, fmtMoney, PHARMACY_ITEM_TYPES, todayIso, unwrapList, useOptions } from '../shared/hmsShared'
import './medicine-bill.css'

export type PharmacyBillKind = 'sale' | 'sale-return' | 'purchase' | 'purchase-return' | 'indent'

type KindConfig = {
  title: string
  hint?: string
  postPath: string
  lastInfoPath?: string
  batchPath?: string
  party: 'patient' | 'supplier' | 'ward'
  saveLabel: string
}

const CONFIG: Record<PharmacyBillKind, KindConfig> = {
  sale: {
    title: 'Medicine Sale Bill',
    postPath: '/hospital/pharmacy/sale-bills',
    lastInfoPath: '/hospital/pharmacy/sale-bills/last-info',
    batchPath: '/hospital/pharmacy/stock-batches',
    party: 'patient',
    saveLabel: 'Save',
  },
  'sale-return': {
    title: 'Medicine Sales Return',
    hint: 'Batches shown are those returnable from earlier sales.',
    postPath: '/hospital/pharmacy/sale-returns',
    lastInfoPath: '/hospital/pharmacy/sale-returns/last-info',
    batchPath: '/hospital/pharmacy/returnable-sale-batches',
    party: 'patient',
    saveLabel: 'Save',
  },
  purchase: {
    title: 'Medicine Purchase Bill',
    postPath: '/hospital/pharmacy/purchase-bills',
    lastInfoPath: '/hospital/pharmacy/purchase-bills/last-info',
    party: 'supplier',
    saveLabel: 'Save',
  },
  'purchase-return': {
    title: 'Medicine Purchase Return',
    hint: 'Return quantity cannot exceed current stock.',
    postPath: '/hospital/pharmacy/purchase-returns',
    party: 'supplier',
    saveLabel: 'Save',
  },
  indent: {
    title: 'Medicine Indent',
    hint: 'Issue stock to a ward.',
    postPath: '/hospital/pharmacy/indents',
    batchPath: '/hospital/pharmacy/stock-batches',
    party: 'ward',
    saveLabel: 'Save',
  },
}

type SearchHit = {
  id: string
  code: string
  name: string
  generic_name?: string | null
  unit?: string | null
  sale_rate?: number | string | null
  factor?: number | string | null
  schedule?: string | null
  stock_qty: number
}

type Batch = {
  batch_no?: string | null
  expiry_date?: string | null
  stock_qty: number
  rate?: number | string | null
  mrp?: number | string | null
  factor?: number | string | null
}

type Line = {
  key: string
  item_id: string
  code: string
  name: string
  item_type: string
  stock_qty: number
  quantity: string
  nos: string
  factor: string
  mrp: string
  rate: string
  batch_no: string
  expiry_date: string
  tax_percent: string
  disc_percent: string
  special_percent: string
  cash_percent: string
  batches: Batch[]
  /** Line loaded from a saved bill when editing (stock is re-validated by the server). */
  existing?: boolean
}

type Num = number | string

type LoadedBillLine = {
  item_id: string
  item_code: string
  item_name: string
  batch_no?: string | null
  expiry_date?: string | null
  mrp: Num
  rate: Num
  quantity: number
  nos?: number
  factor?: Num
  tax_percent?: Num
  line_discount_percent?: Num
  special_discount_percent?: Num
  cash_discount_percent?: Num
}

type LoadedBill = {
  id: string
  bill_no: string
  bill_date: string
  patient_id?: string | null
  patient_name?: string | null
  doctor_id?: string | null
  scheme?: string | null
  payment_mode_id?: string | null
  supplier_id?: string | null
  invoice_no?: string | null
  net_amount: Num
  address1?: string | null
  address2?: string | null
  remarks?: string | null
  lines: LoadedBillLine[]
}

type PatientRow = Patient & {
  scheme?: string | null
  contact_address1?: string | null
  contact_address2?: string | null
}

type Saved = { id?: string; bill_no: string; net_amount: number | string }

const n = (v: string | number) => Number(v) || 0

function round2(v: number) {
  return Math.round((v + Number.EPSILON) * 100) / 100
}

function fmt(v: number, decimals = 2) {
  return (Number.isFinite(v) ? v : 0).toFixed(decimals)
}

function parseNum(v: string) {
  const x = Number(v)
  return Number.isFinite(x) ? x : 0
}

function itemFactor(v: number | string | null | undefined) {
  const factor = Number(v)
  return Number.isFinite(factor) && factor > 0 ? factor : 1
}

function tabletQty(number: number, factor: number) {
  return Math.max(1, Math.round(number * factor) || 1)
}

function packFromTablet(rate: number, factor: number) {
  return round2(rate * factor)
}

function loadedPurchasePack(line: LoadedBillLine) {
  const factor = itemFactor(line.factor)
  const nos = Math.max(1, Math.floor(Number(line.nos) || 1))
  const qty = Math.max(1, Math.floor(Number(line.quantity) || 1))
  const rate = Number(line.rate) || 0
  if (qty === tabletQty(nos, factor) && (factor !== 1 || nos !== 1 || nos === qty)) {
    return { factor, nos, quantity: qty, rate: packFromTablet(rate, factor) }
  }
  return { factor, nos: qty, quantity: qty, rate }
}

function isoDate(v: string | null | undefined) {
  if (!v) return ''
  return String(v).slice(0, 10)
}

function batchLabel(b: Batch) {
  const exp = isoDate(b.expiry_date)
  const expText = exp ? ` · Exp ${exp.slice(8, 10)}/${exp.slice(5, 7)}/${exp.slice(0, 4)}` : ''
  return `${b.batch_no || 'No batch'}${expText} (${b.stock_qty})`
}

function lineAmounts(l: Line, packPricing = false) {
  const billedQty = packPricing ? n(l.nos) : n(l.quantity)
  const unitPrice = packPricing ? n(l.rate) : n(l.mrp)
  const amount = round2(billedQty * unitPrice)
  const tax = round2((amount * n(l.tax_percent)) / 100)
  const disc = round2((amount * n(l.disc_percent)) / 100)
  const special = round2((amount * n(l.special_percent)) / 100)
  const cash = round2((amount * n(l.cash_percent)) / 100)
  return { amount, tax, disc, special, cash, net: round2(amount + tax - disc - special - cash) }
}

function pct(v: number) {
  return Math.min(100, Math.max(0, v || 0))
}

function takenQty(lines: Line[], itemId: string, batchNo: string | null, exceptKey?: string) {
  return lines.reduce((sum, line) => {
    if (line.key === exceptKey) return sum
    if (line.item_id !== itemId) return sum
    if (batchNo !== null && (line.batch_no || '') !== batchNo) return sum
    return sum + Math.max(0, Math.floor(n(line.quantity)))
  }, 0)
}

function focusAndSelect(el: HTMLElement | null | undefined) {
  if (!el) return false
  if ('disabled' in el && (el as HTMLInputElement).disabled) return false
  el.focus()
  if (el instanceof HTMLInputElement && el.type !== 'date' && !el.readOnly) el.select()
  return true
}

function afterPaint(fn: () => void) {
  requestAnimationFrame(() => requestAnimationFrame(fn))
}

function EditableNum({
  value,
  decimals = 2,
  onCommit,
}: {
  value: number
  decimals?: number
  onCommit: (n: number) => void
}) {
  const [text, setText] = useState(fmt(value, decimals))
  const [focused, setFocused] = useState(false)

  useEffect(() => {
    if (!focused) setText(fmt(value, decimals))
  }, [value, decimals, focused])

  return (
    <input
      className="num"
      value={text}
      onFocus={(e) => {
        setFocused(true)
        e.target.select()
      }}
      onChange={(e) => setText(e.target.value)}
      onBlur={() => {
        setFocused(false)
        onCommit(parseNum(text))
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
      }}
    />
  )
}

let keySeq = 0

/**
 * Keyboard bill entry for pharmacy sale, purchase, return, and indent.
 * Batch and expiry are picked from stock on sale / return / indent, and typed on purchase.
 * With `editId` the form opens the saved bill for editing (Update) and deletion.
 */
export function PharmacyBillForm({
  kind,
  editId,
  onClose,
  onSaved,
  onDeleted,
}: {
  kind: PharmacyBillKind
  editId?: string | null
  onClose?: () => void
  onSaved?: (bill: Saved) => void
  onDeleted?: (bill: Saved) => void
}) {
  const cfg = CONFIG[kind]
  const showMoney = cfg.party !== 'ward'
  const picksBatch = !!cfg.batchPath
  const purchaseDiscounts = kind === 'purchase'
  const packPricing = kind === 'purchase' || kind === 'purchase-return'
  const saleMrpPricing = !packPricing
  const isEdit = !!editId
  const detailBase =
    cfg.party === 'patient'
      ? '/hospital/pharmacy/sale-bills'
      : cfg.party === 'supplier'
        ? '/hospital/pharmacy/purchase-bills'
        : ''

  const [billDate, setBillDate] = useState(todayIso())
  const [lines, setLines] = useState<Line[]>([])
  const [billDisc, setBillDisc] = useState(0)
  const [remarks, setRemarks] = useState('')
  const [lastInfo, setLastInfo] = useState<{ last_bill_no: string | null; next_preview: string } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState<Saved | null>(null)
  const [busy, setBusy] = useState(false)
  const [editingBillNo, setEditingBillNo] = useState('')
  const [loadingBill, setLoadingBill] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deletedNo, setDeletedNo] = useState('')
  const [selectedRow, setSelectedRow] = useState(-1)

  const [patientNo, setPatientNo] = useState('')
  const [patientId, setPatientId] = useState('')
  const [patientName, setPatientName] = useState('')
  const [mobile, setMobile] = useState('')
  const [doctorId, setDoctorId] = useState('')
  const [scheme, setScheme] = useState('')
  const [address1, setAddress1] = useState('')
  const [address2, setAddress2] = useState('')
  const [supplierId, setSupplierId] = useState('')
  const [invoiceNo, setInvoiceNo] = useState('')
  const [wardName, setWardName] = useState('')

  const [itemType, setItemType] = useState('MD')
  const [entryText, setEntryText] = useState('')
  const [entryName, setEntryName] = useState('')
  const [current, setCurrent] = useState<SearchHit | null>(null)
  const [batches, setBatches] = useState<Batch[]>([])
  const [batchNo, setBatchNo] = useState('')
  const [expiry, setExpiry] = useState('')
  const [qtyIn, setQtyIn] = useState(1)
  const [factorIn, setFactorIn] = useState(1)
  const [mrpIn, setMrpIn] = useState(0)
  const [rateIn, setRateIn] = useState(0)
  const [discIn, setDiscIn] = useState(0)
  const [specialIn, setSpecialIn] = useState(0)
  const [cashIn, setCashIn] = useState(0)

  const [payAmounts, setPayAmounts] = useState<Record<string, number>>({})
  const [payDocs, setPayDocs] = useState<Record<string, string>>({})
  const [paymentsDirty, setPaymentsDirty] = useState(false)

  const entryRef = useRef<HTMLInputElement>(null)
  const nameRef = useRef<HTMLInputElement>(null)
  const batchInputRef = useRef<HTMLInputElement>(null)
  const batchSelectRef = useRef<HTMLSelectElement>(null)
  const expiryRef = useRef<HTMLInputElement>(null)
  const qtyRef = useRef<HTMLInputElement>(null)
  const mrpRef = useRef<HTMLInputElement>(null)
  const rateRef = useRef<HTMLInputElement>(null)
  const discRef = useRef<HTMLInputElement>(null)
  const specialRef = useRef<HTMLInputElement>(null)
  const cashRef = useRef<HTMLInputElement>(null)
  const saveRef = useRef<() => void>(() => {})
  const clearRef = useRef<() => void>(() => {})
  const busyRef = useRef(false)

  const doctors = useOptions<Doctor>(
    '/hospital/doctors',
    (d) => ({ value: d.id, label: d.full_name }),
    { page: 1, page_size: 100 },
  )
  const payModes = useOptions<PayMode>('/hospital/payment-modes', (p) => ({ value: p.id, label: p.name }))
  const suppliers = useOptions<{ id: string; code: string; name: string }>(
    '/hospital/pharmacy/suppliers',
    (s) => ({ value: s.id, label: `${s.code} — ${s.name}` }),
  )
  const wards = useOptions<{ id: string; name: string }>('/hospital/wards', (w) => ({ value: w.name, label: w.name }))

  const expiryLocked = picksBatch && batches.length > 0
  const ready = !!current

  const searchItems = useCallback(
    async (q: string) => {
      const rows = await api.get<SearchHit[]>('/hospital/pharmacy/items/search', {
        q,
        item_type: itemType,
        limit: 20,
      })
      return unwrapList<SearchHit>(rows)
    },
    [itemType],
  )

  const searchPatients = useCallback(async (q: string) => {
    const rows = await api.get<unknown>('/hospital/patients', { search: q, page: 1, page_size: 12 })
    return unwrapList<PatientRow>(rows)
  }, [])

  async function loadLastInfo() {
    if (!cfg.lastInfoPath) return
    try {
      setLastInfo(await api.get(cfg.lastInfoPath))
    } catch {
      setLastInfo(null)
    }
  }

  useEffect(() => {
    if (!isEdit) void loadLastInfo()
    afterPaint(() => entryRef.current?.focus())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind])

  useEffect(() => {
    if (!editId) return
    void loadEditingBill()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editId])

  async function loadEditingBill() {
    if (!editId || !detailBase) return
    setLoadingBill(true)
    setError(null)
    setSaved(null)
    setDeletedNo('')
    try {
      const bill = await api.get<LoadedBill>(`${detailBase}/${editId}`)
      applyLoadedBill(bill)
      if (bill.patient_id) {
        try {
          const patient = await api.get<PatientRow>(`/hospital/patients/${bill.patient_id}`)
          setPatientNo(patient.patient_no || '')
          setMobile(patient.mobile || patient.phone || '')
        } catch {
          /* patient number / mobile are not stored on the bill */
        }
      }
    } catch (e) {
      setError(errMsg(e))
    } finally {
      setLoadingBill(false)
      afterPaint(() => entryRef.current?.focus())
    }
  }

  function applyLoadedBill(bill: LoadedBill) {
    setEditingBillNo(bill.bill_no)
    setBillDate(isoDate(bill.bill_date) || todayIso())
    setLines(
      bill.lines.map((l) => {
        const packed = packPricing ? loadedPurchasePack(l) : null
        return {
          key: `l${++keySeq}`,
          item_id: l.item_id,
          code: l.item_code,
          name: l.item_name,
          item_type: 'MD',
          stock_qty: 0,
          quantity: String(packed ? packed.quantity : Math.max(1, Math.floor(Number(l.quantity) || 1))),
          nos: String(packed ? packed.nos : 1),
          factor: String(packed ? packed.factor : itemFactor(l.factor)),
          mrp: String(packed ? Number(l.mrp) || 0 : Number(l.mrp) || Number(l.rate) || 0),
          rate: String(packed ? packed.rate : Number(l.mrp) || Number(l.rate) || 0),
          batch_no: l.batch_no || '',
          expiry_date: isoDate(l.expiry_date),
          tax_percent: String(Number(l.tax_percent ?? 0) || 0),
          disc_percent: String(Number(l.line_discount_percent ?? 0) || 0),
          special_percent: String(Number(l.special_discount_percent ?? 0) || 0),
          cash_percent: String(Number(l.cash_discount_percent ?? 0) || 0),
          batches: [],
          existing: true,
        }
      }),
    )
    const firstDisc = Number(bill.lines[0]?.line_discount_percent ?? 0) || 0
    setBillDisc(firstDisc)
    setDiscIn(firstDisc)
    setRemarks(stripReturnPrefix(bill.remarks))
    setPatientId(bill.patient_id || '')
    setPatientNo('')
    setPatientName(bill.patient_name || '')
    setMobile('')
    setDoctorId(bill.doctor_id || '')
    setScheme(bill.scheme || '')
    setAddress1(bill.address1 || '')
    setAddress2(bill.address2 || '')
    setSupplierId(bill.supplier_id || '')
    setInvoiceNo(bill.invoice_no || '')
    setSelectedRow(-1)
    clearEntry(firstDisc)
    if (cfg.party === 'patient') {
      setPaymentsDirty(true)
      setPayAmounts(bill.payment_mode_id ? { [bill.payment_mode_id]: Number(bill.net_amount) || 0 } : {})
      setPayDocs({})
    }
  }

  function stripReturnPrefix(remarks?: string | null) {
    if (!remarks) return ''
    if (kind === 'sale-return') return remarks.replace(/^SALES RETURN\.?\s*/, '')
    if (kind === 'purchase-return') return remarks.replace(/^PURCHASE RETURN\.?\s*/, '')
    return remarks
  }

  function focusBatch() {
    const select = batchSelectRef.current
    if (!focusAndSelect(select || batchInputRef.current)) return false
    if (select && select.options.length > 1) {
      try {
        select.showPicker()
      } catch {
        /* the browser blocks the picker without a recent key press; focus is enough */
      }
    }
    return true
  }

  function clearEntry(nextDisc = billDisc) {
    setEntryText('')
    setEntryName('')
    setCurrent(null)
    setBatches([])
    setBatchNo('')
    setExpiry('')
    setQtyIn(1)
    setFactorIn(1)
    setMrpIn(0)
    setRateIn(0)
    setDiscIn(nextDisc)
    setSpecialIn(0)
    setCashIn(0)
  }

  function resetBill() {
    setLines([])
    setBillDisc(0)
    setRemarks('')
    setPatientNo('')
    setPatientId('')
    setPatientName('')
    setMobile('')
    setDoctorId('')
    setScheme('')
    setAddress1('')
    setAddress2('')
    setSupplierId('')
    setInvoiceNo('')
    setWardName('')
    setSelectedRow(-1)
    setPaymentsDirty(false)
    setPayAmounts({})
    setPayDocs({})
    clearEntry(0)
    afterPaint(() => entryRef.current?.focus())
  }

  function applyPatient(hit: PatientRow) {
    setPatientId(hit.id)
    setPatientNo(hit.patient_no)
    setPatientName(hit.full_name)
    setMobile(hit.mobile || hit.phone || '')
    setScheme(hit.scheme || '')
    setAddress1(hit.contact_address1 || '')
    setAddress2(hit.contact_address2 || '')
    setError(null)
  }

  async function findPatient() {
    const q = patientNo.trim()
    if (!q) return
    try {
      const res = await api.get<{ items: PatientRow[] }>('/hospital/patients/search', {
        patient_no: q,
        page: 1,
        page_size: 5,
        active_only: true,
      })
      const hit = res.items?.find((p) => p.patient_no.toLowerCase() === q.toLowerCase()) || res.items?.[0]
      if (!hit) {
        setError('Patient not found')
        return
      }
      applyPatient(hit)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  async function findMobile() {
    const digits = mobile.replace(/\D/g, '')
    if (digits.length < 6) return
    try {
      const res = await api.get<{ items: PatientRow[] }>('/hospital/patients/search', {
        mobile: digits,
        page: 1,
        page_size: 5,
        active_only: true,
      })
      if (res.items?.[0]) applyPatient(res.items[0])
    } catch {
      /* a walk-in mobile does not have to match a patient */
    }
  }

  function applyBatch(batch: Batch | undefined, factor = factorIn) {
    if (!batch) {
      setBatchNo('')
      setExpiry('')
      return
    }
    setBatchNo(batch.batch_no || '')
    setExpiry(isoDate(batch.expiry_date))
    if (saleMrpPricing && batch.mrp != null) {
      setMrpIn(Number(batch.mrp) || 0)
    } else if (batch.rate != null && !packPricing) {
      setRateIn(Number(batch.rate) || 0)
    }
    if (batch.factor != null) setFactorIn(itemFactor(batch.factor || factor))
  }

  async function takeItem(hit: SearchHit) {
    setError(null)
    setCurrent(hit)
    setEntryText(hit.code)
    setEntryName(hit.name)
    setQtyIn(1)
    setFactorIn(itemFactor(hit.factor))
    setDiscIn(billDisc)
    const typedRate = packPricing ? 0 : Number(hit.sale_rate ?? 0)
    setRateIn(typedRate)
    setMrpIn(0)
    setBatches([])
    setBatchNo('')
    setExpiry('')
    let loaded: Batch[] = []
    if (cfg.batchPath) {
      try {
        loaded = (await api.get<Batch[]>(cfg.batchPath, { code: hit.code, item_type: itemType })) || []
        setBatches(loaded)
        applyBatch(loaded.find((b) => b.stock_qty > 0) || loaded[0], itemFactor(hit.factor))
      } catch (e) {
        setError(errMsg(e))
      }
    }
    afterPaint(() => {
      if (!focusBatch()) focusAndSelect(qtyRef.current)
    })
  }

  async function resolveQuery(text: string) {
    const q = text.trim()
    if (!q) {
      entryRef.current?.focus()
      return
    }
    if (current && (q.toLowerCase() === current.code.toLowerCase() || q.toLowerCase() === current.name.toLowerCase())) {
      focusAndSelect(nameRef.current)
      return
    }
    try {
      const hits = await searchItems(q)
      const exact = hits.find((h) => h.code.toLowerCase() === q.toLowerCase()) || (hits.length === 1 ? hits[0] : null)
      if (!exact) {
        setError(hits.length ? 'Select an item from the list' : 'Item not found')
        return
      }
      await takeItem(exact)
    } catch (e) {
      setError(errMsg(e))
    }
  }

  function onEntryBatch(next: string) {
    setBatchNo(next)
    const batch = batches.find((b) => (b.batch_no || '') === next)
    if (!batch) return
    setExpiry(isoDate(batch.expiry_date))
    if (saleMrpPricing && batch.mrp != null) setMrpIn(Number(batch.mrp) || 0)
    else if (batch.rate != null && !packPricing) setRateIn(Number(batch.rate) || 0)
  }

  function focusAfterBatch() {
    if (!expiryLocked && focusAndSelect(expiryRef.current)) return
    focusAndSelect(qtyRef.current)
  }

  function focusAfterMrp() {
    if (packPricing && focusAndSelect(rateRef.current)) return
    focusAfterRate()
  }

  function focusAfterRate() {
    if (showMoney && focusAndSelect(discRef.current)) return
    addCurrent()
  }

  function stockError(item: { id: string; name: string; stock_qty: number }, list: Batch[], chosen: string, qty: number, exceptKey?: string) {
    if (kind === 'purchase') return null
    if ((kind === 'sale' || kind === 'sale-return') && list.length) {
      const batch = list.find((b) => (b.batch_no || '') === chosen)
      const available = batch ? Number(batch.stock_qty) || 0 : 0
      const needed = takenQty(lines, item.id, chosen, exceptKey) + qty
      if (needed > available) {
        return `Insufficient stock for ${item.name}. Available ${available}, required ${needed}.`
      }
      return null
    }
    if (kind === 'purchase-return' || kind === 'indent') {
      const needed = takenQty(lines, item.id, null, exceptKey) + qty
      if (needed > item.stock_qty) {
        return `Insufficient stock for ${item.name}. Available ${item.stock_qty}, required ${needed}.`
      }
    }
    return null
  }

  function addCurrent() {
    if (!current) {
      setError('Choose an item')
      entryRef.current?.focus()
      return
    }
    const number = Math.max(1, Math.round(qtyIn) || 1)
    const factor = packPricing ? itemFactor(factorIn) : itemFactor(current.factor)
    const qty = packPricing ? tabletQty(number, factor) : number
    const problem = isEdit ? null : stockError(current, batches, batchNo, qty)
    if (problem) {
      setError(problem)
      qtyRef.current?.focus()
      return
    }
    const line: Line = {
      key: `l${++keySeq}`,
      item_id: current.id,
      code: current.code,
      name: current.name,
      item_type: itemType,
      stock_qty: current.stock_qty,
      quantity: String(qty),
      nos: String(packPricing ? number : 1),
      factor: String(factor),
      mrp: String(mrpIn || 0),
      rate: String(saleMrpPricing ? mrpIn || 0 : rateIn || 0),
      batch_no: batchNo,
      expiry_date: expiry,
      tax_percent: '0',
      disc_percent: showMoney ? String(discIn || 0) : '0',
      special_percent: purchaseDiscounts ? String(specialIn || 0) : '0',
      cash_percent: purchaseDiscounts ? String(cashIn || 0) : '0',
      batches: batches.map((b) => ({ ...b })),
    }
    setLines((prev) => [...prev, line])
    setSelectedRow(-1)
    setError(null)
    clearEntry()
    afterPaint(() => entryRef.current?.focus())
  }

  function patchLine(key: string, patch: Partial<Line>) {
    setLines((prev) => prev.map((l) => (l.key === key ? { ...l, ...patch } : l)))
  }

  function commitQty(l: Line, raw: number) {
    const entered = Math.max(1, Math.round(raw) || 1)
    const factor = itemFactor(l.factor)
    const qty = packPricing ? tabletQty(entered, factor) : entered
    const problem = isEdit || l.existing ? null : stockError({ id: l.item_id, name: l.name, stock_qty: l.stock_qty }, l.batches, l.batch_no, qty, l.key)
    if (problem) {
      setError(problem)
      return
    }
    setError(null)
    patchLine(l.key, packPricing ? { nos: String(entered), quantity: String(qty) } : { quantity: String(qty) })
  }

  function pickLineBatch(l: Line, next: string) {
    const batch = l.batches.find((b) => (b.batch_no || '') === next)
    patchLine(l.key, {
      batch_no: next,
      expiry_date: batch ? isoDate(batch.expiry_date) : l.expiry_date,
      ...(saleMrpPricing && batch?.mrp != null
        ? { mrp: String(batch.mrp), rate: String(batch.mrp) }
        : batch?.rate != null && !packPricing
          ? { rate: String(batch.rate) }
          : {}),
    })
  }

  function applyBillDisc(pct: number) {
    const value = Math.min(100, Math.max(0, pct || 0))
    setBillDisc(value)
    setDiscIn(value)
    setLines((prev) => prev.map((l) => ({ ...l, disc_percent: String(value) })))
  }

  function removeSelected() {
    if (selectedRow < 0 || selectedRow >= lines.length) return
    setLines((prev) => prev.filter((_, i) => i !== selectedRow))
    setSelectedRow(-1)
  }

  const totals = useMemo(() => {
    const exact = lines.reduce((sum, line) => sum + lineAmounts(line, packPricing).net, 0)
    const tax = lines.reduce((sum, line) => sum + lineAmounts(line, packPricing).tax, 0)
    const special = lines.reduce((sum, line) => sum + lineAmounts(line, packPricing).special, 0)
    const cash = lines.reduce((sum, line) => sum + lineAmounts(line, packPricing).cash, 0)
    const gross = lines.reduce((sum, line) => sum + lineAmounts(line, packPricing).amount - lineAmounts(line, packPricing).disc, 0) - special - cash
    const net = showMoney ? Math.round(exact) : exact
    return { gross, tax, special, cash, roundOff: net - exact, net }
  }, [lines, showMoney, packPricing])

  useEffect(() => {
    if (cfg.party !== 'patient' || paymentsDirty) return
    const modes = payModes.rows
    if (!modes.length) return
    const cash = modes.find((m) => m.is_cash) || modes.find((m) => /cash/i.test(m.name)) || modes[0]
    const next: Record<string, number> = {}
    for (const mode of modes) next[mode.id] = mode.id === cash.id ? totals.net : 0
    setPayAmounts(next)
  }, [cfg.party, paymentsDirty, payModes.rows, totals.net])

  function linePayload(l: Line) {
    return {
      item_id: l.item_id,
      quantity: Math.max(1, Math.floor(n(l.quantity))),
      nos: packPricing ? Math.max(1, Math.floor(n(l.nos))) : 1,
      factor: itemFactor(l.factor),
      mrp: n(l.mrp),
      rate: saleMrpPricing ? n(l.mrp) : n(l.rate),
      batch_no: l.batch_no.trim() || null,
      expiry_date: l.expiry_date || null,
      tax_percent: showMoney ? n(l.tax_percent) : 0,
      line_discount_percent: showMoney ? n(l.disc_percent) : 0,
      ...(purchaseDiscounts || kind === 'purchase-return'
        ? { special_discount_percent: n(l.special_percent), cash_discount_percent: n(l.cash_percent) }
        : {}),
    }
  }

  async function save() {
    if (busyRef.current || loadingBill) return
    setError(null)
    if (!lines.length) {
      setError('Add at least one item')
      entryRef.current?.focus()
      return
    }
    if (kind === 'indent' && !wardName.trim()) {
      setError('Ward is required')
      return
    }
    const paid = payModes.rows.reduce((sum, mode) => sum + (payAmounts[mode.id] || 0), 0)
    if (cfg.party === 'patient') {
      const balance = round2(totals.net - paid)
      if (balance < -0.009) {
        setError('Paid amount is more than the bill total.')
        return
      }
      if (balance > 0.009 && !patientName.trim()) {
        setError('Enter a patient name for the unpaid balance.')
        return
      }
    }

    let paymentModeId: string | null = null
    let isCash = true
    let docNote = ''
    if (cfg.party === 'patient' && payModes.rows.length) {
      const top = [...payModes.rows].sort((a, b) => (payAmounts[b.id] || 0) - (payAmounts[a.id] || 0))[0]
      if (top && (payAmounts[top.id] || 0) > 0) {
        paymentModeId = top.id
        isCash = Boolean(top.is_cash) && paid + 0.009 >= totals.net
        const doc = (payDocs[top.id] || '').trim()
        if (doc) docNote = `${top.name} ${doc}`
      } else if (totals.net > 0) {
        isCash = false
      }
    }
    const note = [remarks.trim(), docNote].filter(Boolean).join(' · ') || null
    const common = { bill_date: billDate, remarks: note }
    const pricing = { discount_amount: 0, round_off: Number(totals.roundOff.toFixed(2)) }
    let body: unknown
    if (cfg.party === 'patient') {
      const doc = doctors.rows.find((d) => d.id === doctorId)
      body = {
        ...common,
        ...pricing,
        patient_id: patientId || null,
        patient_name: patientName.trim() || null,
        doctor_id: doctorId || null,
        doctor_name: doc?.full_name || null,
        scheme: scheme.trim() || null,
        payment_mode_id: paymentModeId,
        is_cash: isCash,
        address1: address1.trim() || null,
        address2: address2.trim() || null,
        bill_kind: kind === 'sale-return' ? 'return' : 'sale',
        lines: lines.map(linePayload),
      }
    } else if (cfg.party === 'supplier') {
      body = {
        ...common,
        ...pricing,
        supplier_id: supplierId || null,
        invoice_no: invoiceNo.trim() || null,
        bill_kind: kind === 'purchase-return' ? 'return' : 'purchase',
        lines: lines.map(linePayload),
      }
    } else {
      body = { ...common, ward_name: wardName.trim(), lines: lines.map(linePayload) }
    }

    busyRef.current = true
    setBusy(true)
    try {
      if (isEdit) {
        const res = await api.put<Saved>(`${detailBase}/${editId}`, body)
        if (onSaved) {
          onSaved(res)
        } else {
          setSaved(res)
          setEditingBillNo(res.bill_no || editingBillNo)
          setLines((prev) => prev.map((l) => ({ ...l, existing: true })))
        }
        return
      }
      const res = await api.post<Saved>(cfg.postPath, body)
      resetBill()
      setSaved(res)
      await loadLastInfo()
      const printPath =
        kind === 'sale' || kind === 'sale-return'
          ? `/hospital/reports/pharmacy-sale-bill/${res.id}/html`
          : kind === 'purchase' || kind === 'purchase-return'
            ? `/hospital/reports/pharmacy-purchase-bill/${res.id}/html`
            : ''
      if (res.id && printPath) {
        try {
          await openHospitalReport(printPath)
        } catch (e) {
          setError(`Saved ${res.bill_no}, but print failed. ${errMsg(e)}`)
        }
      }
    } catch (e) {
      setError(errMsg(e))
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  async function deleteBill() {
    if (!isEdit || !editId || busyRef.current) return
    const label = editingBillNo || editId
    if (
      !window.confirm(
        `Delete bill ${label}? It will be removed from the register and stock, and the deletion will be recorded in the audit log.`,
      )
    ) {
      return
    }
    busyRef.current = true
    setBusy(true)
    setDeleting(true)
    setError(null)
    try {
      const res = await api.delete<Saved>(`${detailBase}/${editId}`)
      if (onDeleted) {
        onDeleted(res)
      } else {
        resetBill()
        setEditingBillNo('')
        setSaved(null)
        setDeletedNo(res.bill_no || label)
      }
    } catch (e) {
      setError(errMsg(e))
    } finally {
      busyRef.current = false
      setBusy(false)
      setDeleting(false)
    }
  }

  function clearAll() {
    resetBill()
    setSaved(null)
    setError(null)
  }

  saveRef.current = () => {
    void save()
  }
  clearRef.current = clearAll

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'F9') {
        e.preventDefault()
        saveRef.current()
      } else if (e.key === 'F5') {
        e.preventDefault()
        clearRef.current()
      } else if (
        e.key === 'Delete' &&
        selectedRow >= 0 &&
        !(e.target instanceof HTMLInputElement) &&
        !(e.target instanceof HTMLSelectElement) &&
        !(e.target instanceof HTMLTextAreaElement)
      ) {
        e.preventDefault()
        removeSelected()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedRow, lines.length])

  const entryStock = !current
    ? null
    : batches.length
      ? (batches.find((b) => (b.batch_no || '') === batchNo)?.stock_qty ?? 0)
      : current.stock_qty

  const columns = !showMoney
    ? ['#', 'Code', 'Item', 'Batch', 'Expiry', 'Qty', 'MRP', 'Amount']
    : purchaseDiscounts
      ? ['#', 'Code', 'Item', 'Batch', 'Expiry', 'Factor', 'Number', 'Qty', 'MRP', 'Rate', 'Disc%', 'Spl Disc%', 'Cash Disc%', 'Tax%', 'Amount']
      : packPricing
        ? ['#', 'Code', 'Item', 'Batch', 'Expiry', 'Factor', 'Number', 'Qty', 'MRP', 'Rate', 'Disc%', 'Tax%', 'Amount']
        : ['#', 'Code', 'Item', 'Batch', 'Expiry', 'Qty', 'MRP', 'Disc%', 'Tax%', 'Amount']

  return (
    <div className={cfg.party === 'patient' ? 'med-bill' : 'med-bill no-pay'}>
      {error && <div className="mb-banner error">{error}</div>}
      {loadingBill && <div className="mb-banner">Loading bill…</div>}
      {saved && (
        <div className="mb-banner ok">
          {isEdit ? 'Updated' : 'Saved'} <strong>{saved.bill_no}</strong> — net {fmtMoney(saved.net_amount)}
        </div>
      )}
      {deletedNo && (
        <div className="mb-banner ok">
          Deleted <strong>{deletedNo}</strong> — recorded in the audit log
        </div>
      )}

      <div className="mb-row">
        <span className="mb-label">Bill No</span>
        <span className="mb-bill-no" title={isEdit ? 'Saved bill number' : 'The bill number is created when you save.'}>
          {isEdit ? editingBillNo || '…' : lastInfo?.next_preview || '—'}
        </span>
        <span className="mb-label">Date</span>
        <input className="mb-input mb-date" type="date" value={billDate} onChange={(e) => setBillDate(e.target.value)} />
        <div className="mb-title">{cfg.title}</div>
        {showMoney && (
          <>
            <span className="mb-label">Disc %</span>
            <input
              className="mb-input mb-narrow"
              type="number"
              min={0}
              max={100}
              step={0.01}
              value={billDisc}
              onFocus={(e) => e.target.select()}
              onChange={(e) => applyBillDisc(Number(e.target.value) || 0)}
            />
          </>
        )}
        <span className="mb-hint">
          {isEdit ? 'Editing saved bill' : lastInfo?.last_bill_no ? `Last ${lastInfo.last_bill_no}` : cfg.hint || 'Number assigned on save'}
        </span>
        {onClose && (
          <button type="button" className="mb-btn" disabled={busy} onClick={onClose}>
            Close
          </button>
        )}
        {isEdit && (
          <button type="button" className="mb-btn mb-btn-danger" disabled={busy || loadingBill} onClick={() => void deleteBill()}>
            {deleting ? 'Deleting…' : 'Delete Bill'}
          </button>
        )}
        <button type="button" className="mb-btn mb-btn-primary" data-save-shortcut disabled={busy || loadingBill} onClick={() => void save()}>
          {busy ? '…' : isEdit ? 'F9 — Update' : `F9 — ${cfg.saveLabel}`}
        </button>
      </div>

      <div className="mb-row">
        {cfg.party === 'patient' && (
          <>
            <span className="mb-label">Patient No</span>
            <input
              className="mb-input"
              style={{ width: 110 }}
              value={patientNo}
              placeholder="Optional"
              onFocus={(e) => e.target.select()}
              onChange={(e) => {
                setPatientNo(e.target.value)
                setPatientId('')
              }}
              onBlur={() => void findPatient()}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void findPatient()
              }}
            />
            <span className="mb-label">Mobile</span>
            <input
              className="mb-input"
              style={{ width: 130 }}
              value={mobile}
              placeholder="Mobile"
              onFocus={(e) => e.target.select()}
              onChange={(e) => setMobile(e.target.value)}
              onBlur={() => void findMobile()}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void findMobile()
              }}
            />
            <span className="mb-label">Patient</span>
            <Typeahead
              className="mb-grow"
              value={patientName}
              onChange={(value) => {
                setPatientName(value)
                setPatientId('')
              }}
              searchItems={searchPatients}
              getLabel={(p) => `${p.patient_no} — ${p.full_name}`}
              getKey={(p) => p.id}
              placeholder="Walk-in / search name"
              onSelect={(hit) => applyPatient(hit)}
            />
            <span className="mb-label">Doctor</span>
            <select className="mb-input" style={{ width: 160 }} value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
              <option value="">—</option>
              {doctors.options.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
            <span className="mb-label">Scheme</span>
            <input className="mb-input" style={{ width: 120 }} value={scheme} onChange={(e) => setScheme(e.target.value)} />
          </>
        )}

        {cfg.party === 'supplier' && (
          <>
            <span className="mb-label">Supplier</span>
            <select className="mb-input mb-grow" value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
              <option value="">—</option>
              {suppliers.options.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
            <span className="mb-label">Invoice</span>
            <input className="mb-input" style={{ width: 140 }} value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} />
          </>
        )}

        {cfg.party === 'ward' && (
          <>
            <span className="mb-label">Ward</span>
            <input
              className="mb-input"
              style={{ width: 220 }}
              list="med-bill-wards"
              value={wardName}
              onChange={(e) => setWardName(e.target.value)}
            />
            <datalist id="med-bill-wards">
              {wards.options.map((o) => (
                <option key={o.value} value={o.value} />
              ))}
            </datalist>
          </>
        )}

        <span className="mb-label">Narration</span>
        <input
          className="mb-input mb-grow"
          value={remarks}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setRemarks(e.target.value)}
        />
      </div>

      <div className="mb-entry" data-enter="native">
        <span className="mb-label">Type</span>
        <select
          className="mb-input"
          style={{ width: 130 }}
          value={itemType}
          onChange={(e) => {
            setItemType(e.target.value)
            clearEntry()
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              entryRef.current?.focus()
            }
          }}
        >
          {PHARMACY_ITEM_TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
        <span className="mb-label">Item</span>
        <Typeahead
          inputRef={entryRef}
          className="mb-grow"
          value={entryText}
          onChange={(value) => {
            setEntryText(value)
            if (current && value.trim().toLowerCase() !== current.code.toLowerCase()) {
              setCurrent(null)
              setEntryName('')
              setBatches([])
              setBatchNo('')
              setExpiry('')
            }
          }}
          searchItems={searchItems}
          getLabel={(hit) => `${hit.code} — ${hit.name} (${hit.stock_qty})`}
          getKey={(hit) => hit.id}
          pickExact={(q, hits) => hits.find((hit) => hit.code.toLowerCase() === q.trim().toLowerCase())}
          placeholder="Code or name → Enter"
          onSelect={(hit) => void takeItem(hit)}
          onEnter={() => {
            if (current) {
              if (!(picksBatch && focusBatch())) focusAndSelect(nameRef.current)
            } else void resolveQuery(entryText)
          }}
        />
        <span className="mb-label">Product</span>
        <input
          ref={nameRef}
          className="mb-input mb-grow"
          value={entryName}
          placeholder="Product name"
          disabled={!ready}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setEntryName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== 'Enter') return
            e.preventDefault()
            const typed = entryName.trim()
            if (current && typed.toLowerCase() === current.name.toLowerCase()) {
              focusBatch()
              return
            }
            if (typed) void resolveQuery(typed)
          }}
        />
        <span className="mb-label">Batch</span>
        {expiryLocked ? (
          <select
            ref={batchSelectRef}
            className="mb-input mb-batch"
            value={batchNo}
            disabled={!ready}
            onChange={(e) => onEntryBatch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                focusAfterBatch()
              }
            }}
          >
            {batches.map((b, i) => (
              <option key={`${b.batch_no || ''}-${i}`} value={b.batch_no || ''}>
                {batchLabel(b)}
              </option>
            ))}
          </select>
        ) : (
          <input
            ref={batchInputRef}
            className="mb-input mb-batch"
            value={batchNo}
            placeholder="Batch"
            disabled={!ready}
            onFocus={(e) => e.target.select()}
            onChange={(e) => setBatchNo(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                focusAfterBatch()
              }
            }}
          />
        )}
        <span className="mb-label">Expiry</span>
        <input
          ref={expiryRef}
          className="mb-input mb-date"
          type="date"
          value={expiry}
          readOnly={expiryLocked}
          disabled={!ready}
          onChange={(e) => setExpiry(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              focusAndSelect(qtyRef.current)
            }
          }}
        />
        {packPricing && (
          <>
            <span className="mb-label">Factor</span>
            <input
              className="mb-input mb-narrow"
              type="number"
              value={factorIn}
              readOnly
              disabled={!ready}
              title="Factor comes from the item master"
            />
          </>
        )}
        <span className="mb-label">{packPricing ? 'Number' : 'Qty'}</span>
        <input
          ref={qtyRef}
          className="mb-input mb-narrow"
          type="number"
          min={1}
          step={1}
          value={qtyIn}
          disabled={!ready}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setQtyIn(Math.max(1, Math.round(Number(e.target.value) || 1)))}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              focusAndSelect(mrpRef.current)
            }
          }}
        />
        {packPricing && ready && (
          <span className="mb-hint">Qty {tabletQty(qtyIn, factorIn)}</span>
        )}
        <span className="mb-label">MRP</span>
        <input
          ref={mrpRef}
          className="mb-input mb-narrow"
          type="number"
          min={0}
          step={0.01}
          value={mrpIn}
          disabled={!ready}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setMrpIn(Number(e.target.value) || 0)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              focusAfterMrp()
            }
          }}
        />
        {packPricing && ready && (
          <span className="mb-hint">Tablet MRP {round2((mrpIn || 0) / itemFactor(factorIn)).toFixed(2)}</span>
        )}
        {packPricing && (
          <>
            <span className="mb-label">Rate</span>
            <input
              ref={rateRef}
              className="mb-input mb-narrow"
              type="number"
              min={0}
              step={0.01}
              value={rateIn}
              disabled={!ready}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setRateIn(Number(e.target.value) || 0)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  focusAfterRate()
                }
              }}
            />
          </>
        )}
        {showMoney && (
          <>
            <span className="mb-label">Disc%</span>
            <input
              ref={discRef}
              className="mb-input mb-narrow"
              type="number"
              min={0}
              max={100}
              step={0.01}
              value={discIn}
              disabled={!ready}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setDiscIn(Math.min(100, Math.max(0, Number(e.target.value) || 0)))}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  if (!(purchaseDiscounts && focusAndSelect(specialRef.current))) addCurrent()
                }
              }}
            />
          </>
        )}
        {purchaseDiscounts && (
          <>
            <span className="mb-label">Spl Disc%</span>
            <input
              ref={specialRef}
              className="mb-input mb-narrow"
              type="number"
              min={0}
              max={100}
              step={0.01}
              value={specialIn}
              disabled={!ready}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setSpecialIn(pct(Number(e.target.value)))}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  if (!focusAndSelect(cashRef.current)) addCurrent()
                }
              }}
            />
            <span className="mb-label">Cash Disc%</span>
            <input
              ref={cashRef}
              className="mb-input mb-narrow"
              type="number"
              min={0}
              max={100}
              step={0.01}
              value={cashIn}
              disabled={!ready}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setCashIn(pct(Number(e.target.value)))}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  addCurrent()
                }
              }}
            />
          </>
        )}
        {entryStock !== null && <span className="mb-hint">Stock {entryStock}</span>}
        {kind === 'sale' && current && !batches.length && (
          <span className="mb-hint">No batch in stock from purchase bills</span>
        )}
        <button type="button" className="mb-btn mb-btn-primary" disabled={!ready} onClick={addCurrent}>
          Add
        </button>
      </div>

      <div className="mb-body">
        <div className="mb-items">
          <div className="mb-table-wrap">
            <table className="mb-table">
              <thead>
                <tr>
                  {columns.map((col) => (
                    <th key={col}>{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {lines.map((l, i) => {
                  const amounts = lineAmounts(l, packPricing)
                  return (
                    <tr key={l.key} className={selectedRow === i ? 'selected' : ''} onClick={() => setSelectedRow(i)}>
                      <td>{i + 1}</td>
                      <td>{l.code}</td>
                      <td>{l.name}</td>
                      <td>
                        {l.batches.length > 0 ? (
                          <select value={l.batch_no} onChange={(e) => pickLineBatch(l, e.target.value)}>
                            {l.batches.map((b, bi) => (
                              <option key={`${b.batch_no || ''}-${bi}`} value={b.batch_no || ''}>
                                {batchLabel(b)}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input value={l.batch_no} onChange={(e) => patchLine(l.key, { batch_no: e.target.value })} />
                        )}
                      </td>
                      <td>
                        <input
                          type="date"
                          value={l.expiry_date}
                          readOnly={l.batches.length > 0}
                          onChange={(e) => patchLine(l.key, { expiry_date: e.target.value })}
                        />
                      </td>
                      {packPricing && <td className="num">{itemFactor(l.factor)}</td>}
                      {packPricing && (
                        <td>
                          <EditableNum value={n(l.nos)} decimals={0} onCommit={(value) => commitQty(l, value)} />
                        </td>
                      )}
                      <td>
                        {packPricing ? (
                          <span className="num">{n(l.quantity)}</span>
                        ) : (
                          <EditableNum value={n(l.quantity)} decimals={0} onCommit={(value) => commitQty(l, value)} />
                        )}
                      </td>
                      <td>
                        <EditableNum
                          value={n(l.mrp)}
                          onCommit={(value) =>
                            patchLine(l.key, saleMrpPricing ? { mrp: String(value), rate: String(value) } : { mrp: String(value) })
                          }
                        />
                      </td>
                      {packPricing && (
                        <td>
                          <EditableNum value={n(l.rate)} onCommit={(value) => patchLine(l.key, { rate: String(value) })} />
                        </td>
                      )}
                      {showMoney && (
                        <td>
                          <EditableNum
                            value={n(l.disc_percent)}
                            onCommit={(value) => patchLine(l.key, { disc_percent: String(Math.min(100, Math.max(0, value))) })}
                          />
                        </td>
                      )}
                      {purchaseDiscounts && (
                        <td>
                          <EditableNum
                            value={n(l.special_percent)}
                            onCommit={(value) => patchLine(l.key, { special_percent: String(pct(value)) })}
                          />
                        </td>
                      )}
                      {purchaseDiscounts && (
                        <td>
                          <EditableNum
                            value={n(l.cash_percent)}
                            onCommit={(value) => patchLine(l.key, { cash_percent: String(pct(value)) })}
                          />
                        </td>
                      )}
                      {showMoney && (
                        <td>
                          <EditableNum
                            value={n(l.tax_percent)}
                            onCommit={(value) => patchLine(l.key, { tax_percent: String(Math.max(0, value)) })}
                          />
                        </td>
                      )}
                      <td className="num">{fmtMoney(amounts.net)}</td>
                    </tr>
                  )
                })}
                {!lines.length && (
                  <tr>
                    <td className="mb-empty" colSpan={columns.length}>
                      {packPricing
                        ? 'Type an item, then Enter through batch, expiry, number, MRP and rate'
                        : 'Type an item, then Enter through batch, expiry, qty and MRP'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="mb-item-totals">
            <button type="button" className="mb-btn" disabled={selectedRow < 0} onClick={removeSelected}>
              Remove
            </button>
            <div className="mb-chips">
              <span className="mb-chip">Gross: {fmtMoney(totals.gross)}</span>
              {purchaseDiscounts && <span className="mb-chip">Spl Disc: {fmtMoney(totals.special)}</span>}
              {purchaseDiscounts && <span className="mb-chip">Cash Disc: {fmtMoney(totals.cash)}</span>}
              {showMoney && <span className="mb-chip">Tax: {fmtMoney(totals.tax)}</span>}
              {showMoney && <span className="mb-chip">Round: {fmtMoney(totals.roundOff)}</span>}
              <span className="mb-chip net">Net: {fmtMoney(totals.net)}</span>
            </div>
          </div>
        </div>

        {cfg.party === 'patient' && (
          <div className="mb-pay">
            <h3>PAYMENT MODE</h3>
            <div className="mb-table-wrap">
              <table className="mb-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Amount</th>
                    <th>Document</th>
                  </tr>
                </thead>
                <tbody>
                  {payModes.rows.map((mode) => (
                    <tr key={mode.id}>
                      <td>{mode.name}</td>
                      <td>
                        <EditableNum
                          value={payAmounts[mode.id] || 0}
                          onCommit={(value) => {
                            setPaymentsDirty(true)
                            setPayAmounts((prev) => ({ ...prev, [mode.id]: value }))
                          }}
                        />
                      </td>
                      <td>
                        <input
                          value={payDocs[mode.id] || ''}
                          placeholder="Cheque / UPI"
                          onChange={(e) => {
                            setPaymentsDirty(true)
                            setPayDocs((prev) => ({ ...prev, [mode.id]: e.target.value }))
                          }}
                        />
                      </td>
                    </tr>
                  ))}
                  {!payModes.rows.length && (
                    <tr>
                      <td className="mb-empty" colSpan={3}>No payment modes</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="mb-summary">
              <div className="mb-summary-cap">Net sales amount</div>
              <div className="mb-summary-val">{fmtMoney(totals.net)}</div>
            </div>
            <div className="mb-summary brand">
              <div className="mb-summary-cap">Paid</div>
              <div className="mb-summary-val">
                {fmtMoney(payModes.rows.reduce((sum, mode) => sum + (payAmounts[mode.id] || 0), 0))}
              </div>
            </div>
            <div className="mb-balance">
              Balance: {fmtMoney(totals.net - payModes.rows.reduce((sum, mode) => sum + (payAmounts[mode.id] || 0), 0))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
