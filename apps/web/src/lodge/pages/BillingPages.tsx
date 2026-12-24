import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../../api/client'

type Stay = {
  id: string
  stay_number: string
  guest?: { name: string | null; mobile: string } | null
  rooms: { id: string; room_id: string; room_number: string | null; is_active: boolean }[]
}

type ExtraBed = {
  id: string
  stay_id: string
  entry_date: string
  quantity: number
  rate: number
  amount: number
  remarks: string | null
}

type FoodBill = {
  id: string
  stay_id: string
  bill_date: string
  description: string | null
  amount: number
  gst_included: boolean
  gst_amount: number
  total_amount: number
}

type PartyHall = { id: string; code: string; name: string; base_tariff: number; capacity: number }
type PartyBooking = {
  id: string
  booking_number: string
  party_hall_name: string | null
  guest_name: string
  mobile: string | null
  event_date: string
  tariff: number
  gst_amount: number
  total_amount: number
  advance_amount: number
  balance_amount: number
  status: string
}

type RoomLine = {
  id?: string
  stay_room_id?: string
  room_id?: string
  room_number: string
  room_type?: string
  nights: number
  tariff: number
  amount: number
  gst_percent: number
  gst_amount: number
  from_date: string
  to_date: string
  is_ac?: boolean
  is_active?: boolean
}

type FinalPreview = {
  stay_id: string
  stay_number: string
  guest_name: string | null
  guest_mobile: string | null
  guest_address: string | null
  guest_id: string | null
  room_lines: RoomLine[]
  extra_bed_lines?: {
    id: string
    entry_date: string
    quantity: number
    rate: number
    amount: number
    gst_percent: number
    gst_amount: number
    remarks: string | null
  }[]
  food_lines?: {
    id: string
    bill_date: string
    description: string | null
    amount: number
    gst_amount: number
    apply_gst: boolean
    total_amount: number
  }[]
  room_charges: number
  extra_bed_charges: number
  extra_bed_gst?: number
  food_charges: number
  food_gst?: number
  party_hall_charges: number
  gst_amount: number
  subtotal: number
  total_amount: number
  advance_total: number
  balance_amount: number
  checkout_time?: string | null
  bill_number?: string | null
  final_bill_done?: boolean
  is_direct?: boolean
  gst_mode?: string
  cgst_amount?: number
  sgst_amount?: number
  igst_amount?: number
  billing_cycle?: string
  gst_inclusive?: boolean
  company?: {
    name?: string
    address_lines?: string[]
    phone?: string | null
    mobile?: string | null
    email?: string | null
    website?: string | null
    gstin?: string | null
    state?: string | null
  } | null
}

type RoomOpt = { id: string; room_number: string; status: string; room_type_name?: string | null; base_tariff?: number }

function escHtml(s: string | null | undefined) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function fmtAmt(n: number) {
  return n.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function fmtDateTally(iso: string) {
  if (!iso) return ''
  const d = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso)
  if (Number.isNaN(d.getTime())) return iso
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${String(d.getDate()).padStart(2, '0')}-${months[d.getMonth()]}-${d.getFullYear()}`
}

function amountInWords(amount: number): string {
  const ones = [
    '', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten',
    'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen',
  ]
  const tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
  const two = (n: number) => {
    if (n < 20) return ones[n]
    return `${tens[Math.floor(n / 10)]}${n % 10 ? ` ${ones[n % 10]}` : ''}`
  }
  const three = (n: number) => {
    if (n > 99) return `${ones[Math.floor(n / 100)]} Hundred${n % 100 ? ` ${two(n % 100)}` : ''}`
    return two(n)
  }
  const rupees = Math.floor(Math.abs(amount) + 1e-9)
  const paise = Math.round((Math.abs(amount) - rupees) * 100)
  if (rupees === 0 && paise === 0) return 'INR Zero Only'
  let n = rupees
  const crore = Math.floor(n / 10000000)
  n %= 10000000
  const lakh = Math.floor(n / 100000)
  n %= 100000
  const thousand = Math.floor(n / 1000)
  n %= 1000
  const parts: string[] = []
  if (crore) parts.push(`${three(crore)} Crore`)
  if (lakh) parts.push(`${three(lakh)} Lakh`)
  if (thousand) parts.push(`${three(thousand)} Thousand`)
  if (n) parts.push(three(n))
  let words = `INR ${parts.join(' ')}`
  if (paise) words += ` and ${two(paise)} Paise`
  return `${words} Only`
}

function tallyPrintHtml(preview: FinalPreview, guestName: string, guestAddress: string, checkout: string, checkoutTime: string) {
  const c = preview.company
  const companyName = escHtml(c?.name || 'Lodge Soft')
  const companyAddr = (c?.address_lines || []).map((l) => `<div>${escHtml(l)}</div>`).join('')
  const companyState = escHtml(c?.state || '')
  const companyEmail = escHtml(c?.email || '')
  const companyPhone = escHtml(c?.phone || '')
  const companyMobile = escHtml(c?.mobile || '')
  const companyWebsite = escHtml(c?.website || '')
  const companyGstin = escHtml(c?.gstin || '')
  const billNo = escHtml(preview.bill_number || preview.stay_number || '(draft)')
  const dated = fmtDateTally(checkout)
  const guestAddrHtml = escHtml(guestAddress || '-').replace(/\n/g, '<br/>')
  const contactBits = [
    companyPhone ? `Tel: ${companyPhone}` : '',
    companyMobile ? `Mobile: ${companyMobile}` : '',
  ].filter(Boolean)

  type Line = {
    desc: string
    detail?: string
    hsn: string
    qty: string
    rate: number
    per: string
    amount: number
    gstPct: number
    gstAmt: number
    taxable: boolean
  }
  const lines: Line[] = []
  for (const l of preview.room_lines) {
    const taxableRate = l.nights > 0 ? Math.round((l.amount / l.nights) * 100) / 100 : l.tariff
    lines.push({
      desc: `Room ${l.room_number}${l.room_type ? ` (${l.room_type})` : ''}`,
      detail: `${l.from_date} to ${l.to_date}${preview.gst_inclusive !== false ? ` · tariff ₹${l.tariff} incl.` : ''}`,
      hsn: '9963',
      qty: String(l.nights),
      rate: taxableRate,
      per: 'Night',
      amount: l.amount,
      gstPct: l.gst_percent,
      gstAmt: l.gst_amount,
      taxable: true,
    })
  }
  for (const e of preview.extra_bed_lines || []) {
    lines.push({
      desc: 'Extra Bed',
      detail: e.remarks || e.entry_date,
      hsn: '9963',
      qty: String(e.quantity),
      rate: e.rate,
      per: 'Nos',
      amount: e.amount,
      gstPct: e.gst_percent,
      gstAmt: e.gst_amount,
      taxable: true,
    })
  }
  for (const f of preview.food_lines || []) {
    lines.push({
      desc: f.description || 'Food',
      detail: f.apply_gst ? undefined : 'Non-GST / Direct',
      hsn: f.apply_gst ? '9963' : '',
      qty: '1',
      rate: f.amount,
      per: 'Nos',
      amount: f.amount,
      gstPct: 0,
      gstAmt: f.gst_amount || 0,
      taxable: !!f.apply_gst,
    })
  }
  if (preview.party_hall_charges > 0) {
    lines.push({
      desc: 'Party Hall',
      hsn: '9963',
      qty: '1',
      rate: preview.party_hall_charges,
      per: 'Nos',
      amount: preview.party_hall_charges,
      gstPct: 0,
      gstAmt: 0,
      taxable: true,
    })
  }

  const itemRows = lines
    .map(
      (l, i) => `<tr>
      <td class="c">${i + 1}</td>
      <td><b>${escHtml(l.desc)}</b>${l.detail ? `<div class="sub">${escHtml(l.detail)}</div>` : ''}</td>
      <td class="c">${escHtml(l.hsn)}</td>
      <td class="r">${escHtml(l.qty)}</td>
      <td class="r">${fmtAmt(l.rate)}</td>
      <td class="c">${escHtml(l.per)}</td>
      <td class="r">${fmtAmt(l.amount)}</td>
    </tr>`,
    )
    .join('')

  // Pad empty rows like Tally (visual height)
  const padCount = Math.max(0, 6 - lines.length)
  const padRows = Array.from({ length: padCount }, () =>
    `<tr class="pad"><td>&nbsp;</td><td></td><td></td><td></td><td></td><td></td><td></td></tr>`,
  ).join('')

  const taxable = preview.subtotal
  const gstTotal = preview.gst_amount || 0
  const mode = (preview.gst_mode || 'cgst_sgst').toLowerCase()
  const cgst = mode === 'igst' ? 0 : Number(preview.cgst_amount ?? Math.round((gstTotal / 2) * 100) / 100)
  const sgst = mode === 'igst' ? 0 : Number(preview.sgst_amount ?? Math.round((gstTotal - cgst) * 100) / 100)
  const igst = mode === 'igst' ? Number(preview.igst_amount ?? gstTotal) : 0
  // Weighted average rate for display (approx)
  const taxableWithGst = lines.filter((l) => l.gstAmt > 0).reduce((s, l) => s + l.amount, 0) || taxable
  const avgRate = taxableWithGst > 0 ? Math.round((gstTotal / taxableWithGst) * 10000) / 100 : 0
  const halfRate = Math.round((avgRate / 2) * 100) / 100
  const fullRate = avgRate

  const qtyTotal = lines.reduce((s, l) => s + (Number(l.qty) || 0), 0)

  return `<!DOCTYPE html><html><head><meta charset="utf-8"/><title>Tax Invoice ${billNo}</title>
<style>
*{box-sizing:border-box}
body{margin:0;padding:12px;background:#fff;color:#000;
  font-family:Arial,Helvetica,sans-serif;font-size:11px}
.inv{width:210mm;max-width:100%;margin:0 auto;border:0.5pt solid #888}
.ttl{text-align:center;font-size:14px;font-weight:700;padding:6px 8px;border-bottom:0.5pt solid #888}
.top{display:grid;grid-template-columns:1.15fr 0.85fr;border-bottom:0.5pt solid #888}
.party{padding:6px 8px;border-right:0.5pt solid #888}
.party .nm{font-size:13px;font-weight:700}
.party .lbl{font-weight:700;margin-top:8px;margin-bottom:2px}
.meta td{border:0.5pt solid #888;padding:3px 5px;vertical-align:top;width:50%}
.meta{width:100%;border-collapse:collapse}
.meta .k{font-size:10px;color:#333}
.meta .v{font-weight:700}
table.items{width:100%;border-collapse:collapse}
table.items th,table.items td{border:0.5pt solid #888;padding:3px 4px;vertical-align:top}
table.items th{font-weight:700;background:#fff;text-align:center}
.c{text-align:center}.r{text-align:right}.l{text-align:left}
.sub{font-style:italic;font-size:10px;margin-top:1px}
.pad td{height:16px;border-left:0.5pt solid #888;border-right:0.5pt solid #888;border-top:none;border-bottom:none}
.pad td:first-child{border-left:0.5pt solid #888}
.words{padding:6px 8px;border-top:0.5pt solid #888;border-bottom:0.5pt solid #888}
.words .eoe{float:right;font-style:italic}
.tax{width:100%;border-collapse:collapse}
.tax th,.tax td{border:0.5pt solid #888;padding:3px 4px}
.foot{display:grid;grid-template-columns:1.2fr 0.8fr;border-top:0.5pt solid #888}
.decl{padding:6px 8px;border-right:0.5pt solid #888;font-size:10px}
.sign{padding:6px 8px;text-align:right;min-height:90px}
.sign .for{font-weight:700}
.sign .auth{margin-top:48px;font-weight:700}
.cg{text-align:center;padding:4px;font-size:10px;border-top:0.5pt solid #888}
@media print{body{padding:0}.inv{border:0.5pt solid #888;width:100%}}
</style></head><body>
<div class="inv">
  <div class="ttl">Tax Invoice</div>
  <div class="top">
    <div class="party">
      <div class="nm">${companyName}</div>
      ${companyAddr}
      ${companyGstin ? `<div>GSTIN/UIN: <b>${companyGstin}</b></div>` : ''}
      ${companyState ? `<div>State Name: ${companyState}</div>` : ''}
      ${contactBits.length ? `<div>${contactBits.join(' | ')}</div>` : ''}
      ${companyEmail ? `<div>E-Mail: ${companyEmail}</div>` : ''}
      ${companyWebsite ? `<div>${companyWebsite}</div>` : ''}
      <div class="lbl">Buyer (Bill to)</div>
      <div class="nm">${escHtml(guestName || '-')}</div>
      <div>${guestAddrHtml}</div>
      ${preview.guest_mobile ? `<div>Mobile: ${escHtml(preview.guest_mobile)}</div>` : ''}
      <div>Stay No.: ${escHtml(preview.stay_number)}</div>
    </div>
    <div>
      <table class="meta">
        <tr><td><div class="k">Invoice No.</div><div class="v">${billNo}</div></td>
            <td><div class="k">Dated</div><div class="v">${dated}</div></td></tr>
        <tr><td><div class="k">Checkout Time</div><div class="v">${escHtml(checkoutTime || '-')}</div></td>
            <td><div class="k">Mode/Terms of Payment</div><div class="v">Cash / As agreed</div></td></tr>
        <tr><td><div class="k">Stay / Reference</div><div class="v">${escHtml(preview.stay_number)}</div></td>
            <td><div class="k">Other Reference(s)</div><div class="v">${preview.is_direct ? 'Direct Bill' : 'Check-In'}</div></td></tr>
        <tr><td colspan="2"><div class="k">Terms of Delivery</div><div class="v">Lodge stay / guest services</div></td></tr>
      </table>
    </div>
  </div>

  <table class="items">
    <thead>
      <tr>
        <th style="width:36px">Sl<br/>No.</th>
        <th>Description of Goods</th>
        <th style="width:70px">HSN/SAC</th>
        <th style="width:70px">Quantity</th>
        <th style="width:80px">Rate</th>
        <th style="width:48px">per</th>
        <th style="width:100px">Amount</th>
      </tr>
    </thead>
    <tbody>
      ${itemRows}
      ${padRows}
      <tr>
        <td></td><td class="r"><b></b></td><td></td><td></td><td></td><td></td>
        <td class="r">${fmtAmt(taxable)}</td>
      </tr>
      ${
        igst > 0
          ? `<tr><td></td><td>Output IGST</td><td></td><td></td><td class="r">${fullRate ? fmtAmt(fullRate) : ''}</td><td class="c">%</td><td class="r">${fmtAmt(igst)}</td></tr>`
          : cgst > 0 || sgst > 0
            ? `<tr><td></td><td>Output CGST</td><td></td><td></td><td class="r">${halfRate ? fmtAmt(halfRate) : ''}</td><td class="c">%</td><td class="r">${fmtAmt(cgst)}</td></tr>
             <tr><td></td><td>Output SGST</td><td></td><td></td><td class="r">${halfRate ? fmtAmt(halfRate) : ''}</td><td class="c">%</td><td class="r">${fmtAmt(sgst)}</td></tr>`
            : ''
      }
      ${
        preview.advance_total > 0
          ? `<tr><td></td><td>Less: Advance Received</td><td></td><td></td><td></td><td></td><td class="r">(-) ${fmtAmt(preview.advance_total)}</td></tr>`
          : ''
      }
      <tr>
        <td></td>
        <td class="r"><b>Total</b></td>
        <td></td>
        <td class="r"><b>${qtyTotal || ''}</b></td>
        <td></td><td></td>
        <td class="r"><b>₹ ${fmtAmt(preview.balance_amount > 0 && preview.advance_total > 0 ? preview.balance_amount : preview.total_amount)}</b></td>
      </tr>
    </tbody>
  </table>

  <div class="words">
    <span class="eoe">E. &amp; O.E</span>
    <div>Amount Chargeable (in words)</div>
    <div><b>${amountInWords(preview.advance_total > 0 ? preview.balance_amount : preview.total_amount)}</b></div>
  </div>

  <table class="tax">
    <thead>
      <tr>
        <th rowspan="2">HSN/SAC</th>
        <th rowspan="2">Taxable Value</th>
        ${
          mode === 'igst'
            ? `<th colspan="2">Integrated Tax</th>`
            : `<th colspan="2">Central Tax</th><th colspan="2">State Tax</th>`
        }
        <th rowspan="2">Total Tax Amount</th>
      </tr>
      <tr>
        ${
          mode === 'igst'
            ? `<th>Rate</th><th>Amount</th>`
            : `<th>Rate</th><th>Amount</th><th>Rate</th><th>Amount</th>`
        }
      </tr>
    </thead>
    <tbody>
      ${
        mode === 'igst'
          ? `<tr>
        <td class="c">9963</td>
        <td class="r">${fmtAmt(taxable)}</td>
        <td class="r">${fullRate ? `${fullRate} %` : '0 %'}</td>
        <td class="r">${fmtAmt(igst)}</td>
        <td class="r">${fmtAmt(gstTotal)}</td>
      </tr>
      <tr>
        <td class="r"><b>Total</b></td>
        <td class="r"><b>${fmtAmt(taxable)}</b></td>
        <td></td>
        <td class="r"><b>${fmtAmt(igst)}</b></td>
        <td class="r"><b>${fmtAmt(gstTotal)}</b></td>
      </tr>`
          : `<tr>
        <td class="c">9963</td>
        <td class="r">${fmtAmt(taxable)}</td>
        <td class="r">${halfRate ? `${halfRate} %` : '0 %'}</td>
        <td class="r">${fmtAmt(cgst)}</td>
        <td class="r">${halfRate ? `${halfRate} %` : '0 %'}</td>
        <td class="r">${fmtAmt(sgst)}</td>
        <td class="r">${fmtAmt(gstTotal)}</td>
      </tr>
      <tr>
        <td class="r"><b>Total</b></td>
        <td class="r"><b>${fmtAmt(taxable)}</b></td>
        <td></td>
        <td class="r"><b>${fmtAmt(cgst)}</b></td>
        <td></td>
        <td class="r"><b>${fmtAmt(sgst)}</b></td>
        <td class="r"><b>${fmtAmt(gstTotal)}</b></td>
      </tr>`
      }
    </tbody>
  </table>

  <div class="words" style="border-top:none">
    <div>Tax Amount (in words): <b>${amountInWords(gstTotal)}</b></div>
  </div>

  <div class="foot">
    <div class="decl">
      <b>Declaration</b><br/>
      We declare that this invoice shows the actual price of the goods / services described and that all particulars are true and correct.
    </div>
    <div class="sign">
      <div class="for">for ${companyName}</div>
      <div class="auth">Authorised Signatory</div>
    </div>
  </div>
  <div class="cg">This is a Computer Generated Invoice</div>
</div>
</body></html>`
}

export function ExtraBedPage() {
  const [stays, setStays] = useState<Stay[]>([])
  const [stayId, setStayId] = useState('')
  const [roomId, setRoomId] = useState('')
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10))
  const [qty, setQty] = useState(1)
  const [rate, setRate] = useState(300)
  const [remarks, setRemarks] = useState('')
  const [rows, setRows] = useState<ExtraBed[]>([])
  const [error, setError] = useState('')

  const load = async () => {
    setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
    const settings = await api.get<{ extra_bed_default_rate: number }>('/lodge/settings')
    setRate(settings.extra_bed_default_rate)
    setRows(await api.get<ExtraBed[]>('/lodge/extra-beds'))
  }

  useEffect(() => {
    void load()
  }, [])

  const stay = stays.find((s) => s.id === stayId)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/lodge/extra-beds', {
        stay_id: stayId,
        room_id: roomId || null,
        stay_room_id: stay?.rooms.find((r) => r.room_id === roomId)?.id || null,
        entry_date: date,
        quantity: qty,
        rate,
        remarks: remarks || null,
      })
      await load()
      setQty(1)
      setRemarks('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Extra Bed Entry</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Stay
          <select className="input" value={stayId} onChange={(e) => setStayId(e.target.value)} required>
            <option value="">Select…</option>
            {stays.map((s) => (
              <option key={s.id} value={s.id}>
                {s.stay_number} — {s.guest?.name || s.guest?.mobile}
              </option>
            ))}
          </select>
        </label>
        <label>
          Room
          <select className="input" value={roomId} onChange={(e) => setRoomId(e.target.value)}>
            <option value="">Optional</option>
            {(stay?.rooms.filter((r) => r.is_active) ?? []).map((r) => (
              <option key={r.id} value={r.room_id}>
                #{r.room_number}
              </option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input className="input" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label>
          Qty
          <input className="input" type="number" min={1} value={qty} onChange={(e) => setQty(Number(e.target.value))} />
        </label>
        <label>
          Rate
          <input className="input" type="number" value={rate} onChange={(e) => setRate(Number(e.target.value))} />
        </label>
        <label>
          Remarks
          <input className="input" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
        </label>
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            Save (₹ {qty * rate})
          </button>
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Qty</th>
              <th>Rate</th>
              <th>Amount</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.entry_date}</td>
                <td>{r.quantity}</td>
                <td>{r.rate}</td>
                <td>{r.amount}</td>
                <td>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => void api.delete(`/lodge/extra-beds/${r.id}`).then(load)}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function FoodBillPage() {
  const [stays, setStays] = useState<Stay[]>([])
  const [stayId, setStayId] = useState('')
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10))
  const [desc, setDesc] = useState('')
  const [amount, setAmount] = useState(0)
  const [gstIncluded, setGstIncluded] = useState(true)
  const [gstAmount, setGstAmount] = useState(0)
  const [rows, setRows] = useState<FoodBill[]>([])
  const [error, setError] = useState('')

  const load = async () => {
    setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
    setRows(await api.get<FoodBill[]>('/lodge/food-bills'))
  }

  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/lodge/food-bills', {
        stay_id: stayId,
        bill_date: date,
        description: desc || null,
        amount,
        gst_included: gstIncluded,
        gst_amount: gstIncluded ? 0 : gstAmount,
      })
      await load()
      setAmount(0)
      setDesc('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Food Bill Entry</h1>
      <p className="text-muted">
        GST recalculation on final bill is controlled in Lodge Settings.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Stay
          <select className="input" value={stayId} onChange={(e) => setStayId(e.target.value)} required>
            <option value="">Select…</option>
            {stays.map((s) => (
              <option key={s.id} value={s.id}>
                {s.stay_number}
              </option>
            ))}
          </select>
        </label>
        <label>
          Date
          <input className="input" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="span-2">
          Description
          <input className="input" value={desc} onChange={(e) => setDesc(e.target.value)} />
        </label>
        <label>
          Amount
          <input className="input" type="number" value={amount} onChange={(e) => setAmount(Number(e.target.value))} />
        </label>
        <label className="d-flex align-items-center gap-2 mt-4">
          <input type="checkbox" checked={gstIncluded} onChange={(e) => setGstIncluded(e.target.checked)} />
          Amount inclusive of GST (default)
        </label>
        {!gstIncluded && (
          <label>
            GST amount
            <input
              className="input"
              type="number"
              value={gstAmount}
              onChange={(e) => setGstAmount(Number(e.target.value))}
            />
          </label>
        )}
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            Save
          </button>
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Desc</th>
              <th>Amount</th>
              <th>GST</th>
              <th>Total</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.bill_date}</td>
                <td>{r.description}</td>
                <td>{r.amount}</td>
                <td>{r.gst_included ? 'incl.' : r.gst_amount}</td>
                <td>{r.total_amount}</td>
                <td>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => void api.delete(`/lodge/food-bills/${r.id}`).then(load)}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function PartyHallBillingPage() {
  const [halls, setHalls] = useState<PartyHall[]>([])
  const [stays, setStays] = useState<Stay[]>([])
  const [bookings, setBookings] = useState<PartyBooking[]>([])
  const [hallId, setHallId] = useState('')
  const [stayId, setStayId] = useState('')
  const [guestName, setGuestName] = useState('')
  const [mobile, setMobile] = useState('')
  const [eventDate, setEventDate] = useState(new Date().toISOString().slice(0, 10))
  const [tariff, setTariff] = useState(0)
  const [advance, setAdvance] = useState(0)
  const [remarks, setRemarks] = useState('')
  const [error, setError] = useState('')

  const load = async () => {
    const [h, s, b] = await Promise.all([
      api.get<PartyHall[]>('/lodge/party-halls'),
      api.get<Stay[]>('/lodge/stays', { status: 'open' }),
      api.get<PartyBooking[]>('/lodge/party-hall-bookings'),
    ])
    setHalls(h)
    setStays(s)
    setBookings(b)
    if (h[0] && !hallId) {
      setHallId(h[0].id)
      setTariff(h[0].base_tariff)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/lodge/party-hall-bookings', {
        party_hall_id: hallId,
        stay_id: stayId || null,
        guest_name: guestName,
        mobile: mobile || null,
        event_date: eventDate,
        tariff,
        advance_amount: advance,
        remarks: remarks || null,
      })
      await load()
      setGuestName('')
      setAdvance(0)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  return (
    <div className="page">
      <h1>Party Hall Billing</h1>
      {error && <div className="error-banner">{error}</div>}
      <form className="panel form-grid-2" onSubmit={(e) => void submit(e)}>
        <label>
          Hall
          <select
            className="input"
            value={hallId}
            onChange={(e) => {
              setHallId(e.target.value)
              const h = halls.find((x) => x.id === e.target.value)
              if (h) setTariff(h.base_tariff)
            }}
            required
          >
            {halls.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Link stay (optional)
          <select className="input" value={stayId} onChange={(e) => setStayId(e.target.value)}>
            <option value="">—</option>
            {stays.map((s) => (
              <option key={s.id} value={s.id}>
                {s.stay_number}
              </option>
            ))}
          </select>
        </label>
        <label>
          Guest name
          <input className="input" value={guestName} onChange={(e) => setGuestName(e.target.value)} required />
        </label>
        <label>
          Mobile
          <input className="input" value={mobile} onChange={(e) => setMobile(e.target.value)} />
        </label>
        <label>
          Event date
          <input className="input" type="date" value={eventDate} onChange={(e) => setEventDate(e.target.value)} />
        </label>
        <label>
          Tariff
          <input className="input" type="number" value={tariff} onChange={(e) => setTariff(Number(e.target.value))} />
        </label>
        <label>
          Advance
          <input className="input" type="number" value={advance} onChange={(e) => setAdvance(Number(e.target.value))} />
        </label>
        <label>
          Remarks
          <input className="input" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
        </label>
        <div className="span-2">
          <button className="btn btn-primary" type="submit">
            Book / Bill
          </button>
        </div>
      </form>
      <div className="table-wrap mt-3">
        <table className="table">
          <thead>
            <tr>
              <th>No</th>
              <th>Hall</th>
              <th>Guest</th>
              <th>Date</th>
              <th>Total</th>
              <th>Balance</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {bookings.map((b) => (
              <tr key={b.id}>
                <td>{b.booking_number}</td>
                <td>{b.party_hall_name}</td>
                <td>{b.guest_name}</td>
                <td>{b.event_date}</td>
                <td>{b.total_amount}</td>
                <td>{b.balance_amount}</td>
                <td>{b.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function FinalBillPage({ mode = 'checkout' }: { mode?: 'checkout' | 'direct' | 'modify' }) {
  const [searchParams] = useSearchParams()
  const preselectedStayId = searchParams.get('stay') || ''
  const preselectedStayLoaded = useRef(false)
  const [stays, setStays] = useState<Stay[]>([])
  const [rooms, setRooms] = useState<RoomOpt[]>([])
  const [stayId, setStayId] = useState('')
  const [checkout, setCheckout] = useState(new Date().toISOString().slice(0, 10))
  const [checkoutTime, setCheckoutTime] = useState(() => {
    const d = new Date()
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  })
  const [preview, setPreview] = useState<FinalPreview | null>(null)
  const [guestName, setGuestName] = useState('')
  const [guestAddress, setGuestAddress] = useState('')
  const [guestMobile, setGuestMobile] = useState('')
  const [error, setError] = useState('')
  const [msg, setMsg] = useState('')
  const [searchQ, setSearchQ] = useState('')
  const [billHits, setBillHits] = useState<
    { id: string; stay_number: string; bill_number: string | null; guest_name: string | null; guest_mobile: string | null; total_amount: number }[]
  >([])

  // Inline add forms
  const [addRoomId, setAddRoomId] = useState('')
  const [addTariff, setAddTariff] = useState('')
  const [foodDesc, setFoodDesc] = useState('')
  const [foodAmt, setFoodAmt] = useState('')
  const [bedQty, setBedQty] = useState(1)
  const [bedRate, setBedRate] = useState(300)
  const [bedRoomId, setBedRoomId] = useState('')
  const [gstMode, setGstMode] = useState<'cgst_sgst' | 'igst'>('cgst_sgst')
  const [checkoutRoomIds, setCheckoutRoomIds] = useState<Record<string, boolean>>({})
  const [showDetails, setShowDetails] = useState(false)
  const [roomDetailsCollapsed, setRoomDetailsCollapsed] = useState(true)

  const isDirect = mode === 'direct'
  const isModify = mode === 'modify'

  useEffect(() => {
    if (!isModify && !isDirect) {
      void api.get<Stay[]>('/lodge/stays', { status: 'open' }).then(setStays)
    }
    void api.get<RoomOpt[]>('/lodge/rooms').then(setRooms)
    void api.get<{ extra_bed_default_rate: number }>('/lodge/settings').then((s) => setBedRate(s.extra_bed_default_rate))
  }, [isModify, isDirect])

  const loadPreview = async (id = stayId, modeOverride?: 'cgst_sgst' | 'igst') => {
    if (!id) return
    setError('')
    try {
      const modeVal = modeOverride || gstMode
      const p = await api.get<FinalPreview>(`/lodge/final-bill/${id}`, {
        checkout_date: checkout,
        checkout_time: checkoutTime ? `${checkoutTime}:00` : undefined,
        gst_mode: modeVal,
      })
      setPreview(p)
      setStayId(id)
      setGuestName(p.guest_name || '')
      setGuestAddress(p.guest_address || '')
      setGuestMobile(p.guest_mobile || '')
      setCheckoutRoomIds({})
      if (p.checkout_time) setCheckoutTime(p.checkout_time.slice(0, 5))
      if (p.gst_mode === 'igst' || p.gst_mode === 'cgst_sgst') setGstMode(p.gst_mode)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  useEffect(() => {
    if (
      preselectedStayLoaded.current ||
      isDirect ||
      isModify ||
      !preselectedStayId ||
      !stays.some((stay) => stay.id === preselectedStayId)
    ) {
      return
    }
    preselectedStayLoaded.current = true
    void loadPreview(preselectedStayId)
  }, [isDirect, isModify, preselectedStayId, stays])

  const searchBills = async () => {
    setError('')
    try {
      const rows = await api.get<typeof billHits>('/lodge/bills/search', { q: searchQ })
      setBillHits(rows)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Search failed')
    }
  }

  const roomLinePayload = () =>
    (preview?.room_lines || [])
      .map((l) => {
        const sid = l.stay_room_id || l.id
        if (!sid) return null
        return {
          stay_room_id: sid,
          tariff: l.tariff,
          from_date: l.from_date,
          to_date: l.to_date || null,
        }
      })
      .filter(Boolean)

  const checkoutSelectedRooms = async () => {
    const ids = Object.keys(checkoutRoomIds).filter((k) => checkoutRoomIds[k])
    if (!ids.length) {
      setError('Select one or more occupied rooms to check out')
      return
    }
    setError('')
    setMsg('')
    try {
      await api.post('/lodge/room-close', {
        stay_room_ids: ids,
        close_date: checkout,
        notes: 'Partial check-out (no final bill)',
      })
      setMsg('Selected rooms checked out. Stay is still open — finalize the bill later.')
      setCheckoutRoomIds({})
      if (!isDirect && !isModify) setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
      await loadPreview()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Partial check-out failed')
    }
  }

  const addRoom = async () => {
    if (!stayId || !addRoomId) return
    setError('')
    try {
      await api.post(`/lodge/stays/${stayId}/rooms`, {
        room_id: addRoomId,
        tariff: addTariff ? Number(addTariff) : null,
        from_date: checkout,
        to_date: checkout,
      })
      setAddRoomId('')
      setAddTariff('')
      await loadPreview()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Add room failed')
    }
  }

  const addFood = async () => {
    if (!stayId || !foodAmt) return
    setError('')
    try {
      await api.post('/lodge/food-bills', {
        stay_id: stayId,
        bill_date: checkout,
        description: foodDesc || 'Food',
        amount: Number(foodAmt),
        gst_included: false,
        gst_amount: 0,
        apply_gst: !(isDirect || preview?.is_direct),
      })
      setFoodDesc('')
      setFoodAmt('')
      await loadPreview()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Food add failed')
    }
  }

  const addExtraBed = async () => {
    if (!stayId) return
    setError('')
    try {
      await api.post('/lodge/extra-beds', {
        stay_id: stayId,
        room_id: bedRoomId || null,
        entry_date: checkout,
        quantity: bedQty,
        rate: bedRate,
        remarks: null,
      })
      await loadPreview()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Extra bed failed')
    }
  }

  const createDirect = async () => {
    setError('')
    setMsg('')
    if (!guestMobile.trim()) {
      setError('Mobile is required for direct bill')
      return
    }
    try {
      const res = await api.post<{ stay_id: string }>('/lodge/direct-final-bill', {
        mobile: guestMobile.trim(),
        name: guestName || null,
        address: guestAddress || null,
        arrival_date: checkout,
        checkout_date: checkout,
        checkout_time: checkoutTime,
        rooms: [],
        food_items: [],
        extra_beds: [],
        finalize: false,
      })
      setStayId(res.stay_id)
      await loadPreview(res.stay_id)
      setMsg('Direct stay created — add rooms / food / extra bed, then finalize')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  const finalize = async () => {
    setError('')
    setMsg('')
    if (!checkoutTime) {
      setError('Checkout time is required')
      return
    }
    try {
      if (isModify || preview?.final_bill_done) {
        await api.post('/lodge/final-bill/recompute', {
          stay_id: stayId,
          checkout_date: checkout,
          checkout_time: checkoutTime,
          guest_name: guestName,
          guest_address: guestAddress,
          gst_mode: gstMode,
          room_lines: roomLinePayload(),
        })
        setMsg('Bill updated')
      } else {
        await api.post('/lodge/final-bill', {
          stay_id: stayId,
          checkout_date: checkout,
          checkout_time: checkoutTime,
          guest_name: guestName,
          guest_address: guestAddress,
          gst_mode: gstMode,
          room_lines: roomLinePayload(),
        })
        setMsg('Final bill done. Rooms moved to cleaning.')
        if (!isDirect) setStays(await api.get<Stay[]>('/lodge/stays', { status: 'open' }))
      }
      await loadPreview()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed')
    }
  }

  const printBill = () => {
    if (!preview) return
    const html = tallyPrintHtml(preview, guestName, guestAddress, checkout, checkoutTime)
    const w = window.open('', '_blank')
    if (!w) return
    w.document.write(html)
    w.document.close()
    w.print()
  }

  return (
    <div className="page final-bill-page">
      {error && <div className="error-banner">{error}</div>}
      {msg && <div className="success-banner">{msg}</div>}

      {isModify && (
        <div className="panel fb-panel fb-search">
          <label className="fb-field fb-grow">
            <span>Search by bill no / mobile / name</span>
            <div className="d-flex gap-2">
              <input className="input input-sm" value={searchQ} onChange={(e) => setSearchQ(e.target.value)} placeholder="BILL-… or mobile or name" />
              <button type="button" className="btn btn-sm" onClick={() => void searchBills()}>
                Search
              </button>
            </div>
          </label>
          {billHits.length > 0 && (
            <div className="table-wrap fb-search-hits">
              <table className="table table-sm">
                <thead>
                  <tr>
                    <th>Bill</th>
                    <th>Stay</th>
                    <th>Guest</th>
                    <th>Mobile</th>
                    <th>Total</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {billHits.map((b) => (
                    <tr key={b.id}>
                      <td>{b.bill_number}</td>
                      <td>{b.stay_number}</td>
                      <td>{b.guest_name}</td>
                      <td>{b.guest_mobile}</td>
                      <td>₹ {b.total_amount}</td>
                      <td>
                        <button type="button" className="btn btn-sm" onClick={() => void loadPreview(b.id)}>
                          Open
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {isDirect && !stayId && (
        <div className="panel fb-panel">
          <div className="fb-controls">
            <label className="fb-field">
              <span>Mobile *</span>
              <input className="input input-sm" value={guestMobile} onChange={(e) => setGuestMobile(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Guest name</span>
              <input className="input input-sm" value={guestName} onChange={(e) => setGuestName(e.target.value)} />
            </label>
            <label className="fb-field fb-grow">
              <span>Address</span>
              <textarea className="input input-sm fb-address" rows={2} value={guestAddress} onChange={(e) => setGuestAddress(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Bill date</span>
              <input className="input input-sm" type="date" value={checkout} onChange={(e) => setCheckout(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Checkout time *</span>
              <input className="input input-sm" type="time" value={checkoutTime} onChange={(e) => setCheckoutTime(e.target.value)} required />
            </label>
            <div className="fb-actions">
              <button type="button" className="btn btn-sm btn-primary" onClick={() => void createDirect()}>
                Start direct bill
              </button>
            </div>
          </div>
        </div>
      )}

      {!isDirect && !isModify && (
        <div className="panel fb-panel">
          <div className="fb-controls">
            <label className="fb-field fb-stay">
              <span>Stay</span>
              <select
                className="input input-sm"
                value={stayId}
                onChange={(e) => {
                  setStayId(e.target.value)
                  setPreview(null)
                }}
              >
                <option value="">Select…</option>
                {stays.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.stay_number} — {s.guest?.name || s.guest?.mobile}
                  </option>
                ))}
              </select>
            </label>
            <label className="fb-field">
              <span>Checkout date</span>
              <input className="input input-sm" type="date" value={checkout} onChange={(e) => setCheckout(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Checkout time *</span>
              <input className="input input-sm" type="time" value={checkoutTime} onChange={(e) => setCheckoutTime(e.target.value)} required />
            </label>
            <label className="fb-field">
              <span>GST type</span>
              <select
                className="input input-sm"
                value={gstMode}
                onChange={(e) => {
                  const v = e.target.value as 'cgst_sgst' | 'igst'
                  setGstMode(v)
                  if (stayId) void loadPreview(stayId, v)
                }}
              >
                <option value="cgst_sgst">CGST + SGST (default)</option>
                <option value="igst">IGST</option>
              </select>
            </label>
            <div className="fb-actions">
              <button type="button" className="btn btn-sm" disabled={!stayId} onClick={() => void loadPreview()}>
                Get details
              </button>
              <button type="button" className="btn btn-sm btn-primary" disabled={!preview || !checkoutTime} onClick={() => void finalize()}>
                Finalize bill
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!preview || Object.values(checkoutRoomIds).every((v) => !v)}
                onClick={() => void checkoutSelectedRooms()}
              >
                Check out selected rooms
              </button>
              <button type="button" className="btn btn-sm" disabled={!preview} onClick={printBill}>
                Print (Tally)
              </button>
            </div>
          </div>
        </div>
      )}

      {(isDirect || isModify) && stayId && (
        <div className="panel fb-panel">
          <div className="fb-controls">
            <label className="fb-field">
              <span>Checkout date</span>
              <input className="input input-sm" type="date" value={checkout} onChange={(e) => setCheckout(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Checkout time *</span>
              <input className="input input-sm" type="time" value={checkoutTime} onChange={(e) => setCheckoutTime(e.target.value)} required />
            </label>
            <label className="fb-field">
              <span>GST type</span>
              <select
                className="input input-sm"
                value={gstMode}
                onChange={(e) => {
                  const v = e.target.value as 'cgst_sgst' | 'igst'
                  setGstMode(v)
                  if (stayId) void loadPreview(stayId, v)
                }}
              >
                <option value="cgst_sgst">CGST + SGST (default)</option>
                <option value="igst">IGST</option>
              </select>
            </label>
            <div className="fb-actions">
              <button type="button" className="btn btn-sm" onClick={() => void loadPreview()}>
                Get details
              </button>
              <button type="button" className="btn btn-sm btn-primary" disabled={!preview || !checkoutTime} onClick={() => void finalize()}>
                {isModify || preview?.final_bill_done ? 'Save modifications' : 'Finalize bill'}
              </button>
              <button type="button" className="btn btn-sm" disabled={!preview} onClick={printBill}>
                Print (Tally)
              </button>
            </div>
          </div>
        </div>
      )}

      {preview && (
        <div className="panel fb-panel tally-bill-panel fb-body">
          <div className="fb-guest-row">
            <div className="fb-stay-id">
              {preview.stay_number}
              {preview.bill_number ? ` · ${preview.bill_number}` : ''}
              {preview.is_direct ? ' · Direct' : ''}
            </div>
            <label className="fb-field">
              <span>Guest name</span>
              <input className="input input-sm" value={guestName} onChange={(e) => setGuestName(e.target.value)} />
            </label>
            <label className="fb-field">
              <span>Mobile</span>
              <input
                className="input input-sm"
                value={guestMobile || preview.guest_mobile || ''}
                disabled={!isDirect}
                onChange={(e) => setGuestMobile(e.target.value)}
              />
            </label>
            <label className="fb-field fb-address-field">
              <span>Address</span>
              <textarea
                className="input input-sm fb-address"
                rows={1}
                value={guestAddress}
                onChange={(e) => setGuestAddress(e.target.value)}
              />
            </label>
          </div>

          <div className="ci-hint mb-2 d-flex align-items-start gap-2">
            <span
              onClick={() => setShowDetails((p) => !p)}
              className="cursor-pointer text-muted"
              title={showDetails ? 'Hide details' : 'Show details'}
              style={{ fontSize: '12px', lineHeight: 1, userSelect: 'none' }}
            >
              {showDetails ? '▾' : '▸'}
            </span>
            {showDetails && (
              <span>
                Tariff and dates are saved when you Finalize bill (or Save modifications). Tick rooms and use{" "}
                "Check out selected rooms" to vacate some rooms now without billing — remaining rooms stay occupied.
              </span>
            )}
          </div>
          <div className="rd-section">
            <div
              className="rd-header"
              onClick={() => setRoomDetailsCollapsed((c) => !c)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => (e.key === 'Enter' ? setRoomDetailsCollapsed((c) => !c) : null)}
            >
              <span className="rd-title">Room Details</span>
              <span className="rd-toggle">{roomDetailsCollapsed ? '▸' : '▾'}</span>
            </div>
            <div className={`rd-body ${roomDetailsCollapsed ? 'rd-collapsed' : ''}`}>
              {!roomDetailsCollapsed && (
                <div className="table-wrap fb-grid-wrap">
                  <table className="table tally-grid">
                    <thead>
                      <tr>
                        <th>Out</th>
                        <th>Room</th>
                        {showDetails && <th>From</th>}
                        {showDetails && <th>To</th>}
                        <th>Nights</th>
                        <th>Tariff{preview.gst_inclusive !== false ? ' (incl.)' : ''}</th>
                        <th>Taxable</th>
                        <th>GST%</th>
                        <th>GST</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.room_lines.map((l, i) => {
                        const sid = l.stay_room_id || l.id
                        const active = l.is_active !== false
                        return (
                          <tr key={sid || i}>
                            <td>
                              {sid && active && !preview.final_bill_done ? (
                                <input
                                  type="checkbox"
                                  checked={!!checkoutRoomIds[sid]}
                                  onChange={(e) =>
                                    setCheckoutRoomIds((prev) => ({ ...prev, [sid]: e.target.checked }))
                                  }
                                  title="Check out this room without final bill"
                                />
                              ) : null}
                            </td>
                            <td>
                              {l.room_number}
                              {l.is_ac ? ' (AC)' : ''}
                            </td>
                            {showDetails && (
                              <td>
                                <input
                                  className="input input-sm"
                                  type="date"
                                  value={l.from_date}
                                  onChange={(e) => {
                                    const next = [...preview.room_lines]
                                    next[i] = { ...l, from_date: e.target.value }
                                    setPreview({ ...preview, room_lines: next })
                                  }}
                                />
                              </td>
                            )}
                            {showDetails && (
                              <td>
                                <input
                                  className="input input-sm"
                                  type="date"
                                  value={l.to_date}
                                  onChange={(e) => {
                                    const next = [...preview.room_lines]
                                    next[i] = { ...l, to_date: e.target.value }
                                    setPreview({ ...preview, room_lines: next })
                                  }}
                                />
                              </td>
                            )}
                            <td>{l.nights}</td>
                            <td>
                              <input
                                className="input input-sm"
                                type="number"
                                value={l.tariff}
                                onChange={(e) => {
                                  const next = [...preview.room_lines]
                                  next[i] = { ...l, tariff: Number(e.target.value) }
                                  setPreview({ ...preview, room_lines: next })
                                }}
                              />
                            </td>
                            <td>{l.amount}</td>
                            <td>{l.gst_percent}</td>
                            <td>{l.gst_amount}</td>
                            <td>{active ? 'Occupied' : 'Checked out'}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              {roomDetailsCollapsed && (
                <div className="rd-compact">
                  {preview.room_lines.map((l) => {
                    const sid = l.stay_room_id || l.id
                    const active = l.is_active !== false
                    return (
                      <div key={sid || l.id} className="rd-row">
                        <span className="rd-cell">
                          {l.room_number}{l.is_ac ? ' (AC)' : ''}
                        </span>
                        <span className="rd-cell">{l.nights} night{l.nights === 1 ? '' : 's'}</span>
                        <span className="rd-cell rd-tariff">
                          <label className="rd-label">Rate</label>
                          <input
                            className="input input-sm"
                            type="number"
                            value={l.tariff}
                            onChange={(e) => {
                              const next = [...preview.room_lines]
                              const idx = preview.room_lines.findIndex((x) => (x.stay_room_id || x.id) === sid)
                              if (idx >= 0) {
                                next[idx] = { ...next[idx], tariff: Number(e.target.value) }
                                setPreview({ ...preview, room_lines: next })
                              }
                            }}
                          />
                        </span>
                        <span className="rd-cell rd-amt">
                          <label className="rd-label">Amount</label>
                          <input
                            className="input input-sm"
                            type="number"
                            value={l.amount}
                            onChange={(e) => {
                              const next = [...preview.room_lines]
                              const idx = preview.room_lines.findIndex((x) => (x.stay_room_id || x.id) === sid)
                              if (idx >= 0) {
                                next[idx] = { ...next[idx], amount: Number(e.target.value) }
                                setPreview({ ...preview, room_lines: next })
                              }
                            }}
                          />
                        </span>
                        <span className="rd-cell rd-status">{active ? 'Occupied' : 'Checked out'}</span>
                      </div>
                    )
                  })}
                  <div className="rd-room-total">
                    <strong>Room total:</strong> ₹{' '}
                    {preview.room_lines.reduce((s, l) => s + l.amount, 0).toFixed(2)}
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="fb-bottom">
            <div className="fb-addons">
              <div className="fb-addon">
                <h4>Extra Bed</h4>
                <div className="form-grid-2">
                  <label>
                    Room
                    <select
                      className="input input-sm"
                      value={bedRoomId}
                      onChange={(e) => setBedRoomId(e.target.value)}
                    >
                      <option value="">—</option>
                      {preview.room_lines
                        .filter((r) => r.is_active !== false)
                        .map((r) => (
<option key={r.room_id || r.id} value={r.room_id || r.id}>
                            #{r.room_number}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Qty
                    <input
                      className="input input-sm"
                      type="number"
                      min={1}
                      value={bedQty}
                      onChange={(e) => setBedQty(Number(e.target.value))}
                    />
                  </label>
                  <label>
                    Rate
                    <input
                      className="input input-sm"
                      type="number"
                      value={bedRate}
                      onChange={(e) => setBedRate(Number(e.target.value))}
                    />
                  </label>
                  <div className="span-2">
                    <button type="button" className="btn btn-sm" onClick={() => void addExtraBed()}>
                      Add
                    </button>
                  </div>
                </div>
                {preview.extra_bed_lines && preview.extra_bed_lines.length > 0 && (
                  <div className="table-wrap mt-2">
                    <table className="table table-sm">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Qty</th>
                          <th>Rate</th>
                          <th>Amount</th>
                          <th>GST%</th>
                          <th>GST</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {preview.extra_bed_lines.map((e) => (
                          <tr key={e.id}>
                            <td>{e.entry_date}</td>
                            <td>{e.quantity}</td>
                            <td>{e.rate}</td>
                            <td>{e.amount}</td>
                            <td>{e.gst_percent}</td>
                            <td>{e.gst_amount}</td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => void api.delete(`/lodge/extra-beds/${e.id}`).then(() => loadPreview())}
                              >
                                Delete
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="fb-addon">
                <h4>Food Bill</h4>
                <div className="form-grid-2">
                  <label className="span-2">
                    Description
                    <input
                      className="input input-sm"
                      value={foodDesc}
                      onChange={(e) => setFoodDesc(e.target.value)}
                    />
                  </label>
                  <label>
                    Amount
                    <input
                      className="input input-sm"
                      type="number"
                      value={foodAmt}
                      onChange={(e) => setFoodAmt(e.target.value)}
                    />
                  </label>
                  <div className="span-2">
                    <button type="button" className="btn btn-sm" onClick={() => void addFood()}>
                      Add
                    </button>
                  </div>
                </div>
                {preview.food_lines && preview.food_lines.length > 0 && (
                  <div className="table-wrap mt-2">
                    <table className="table table-sm">
                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Description</th>
                          <th>Amount</th>
                          <th>GST</th>
                          <th>Total</th>
                          <th />
                        </tr>
                      </thead>
                      <tbody>
                        {preview.food_lines.map((f) => (
                          <tr key={f.id}>
                            <td>{f.bill_date}</td>
                            <td>{f.description}</td>
                            <td>{f.amount}</td>
                            <td>{f.gst_amount}</td>
                            <td>{f.total_amount}</td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => void api.delete(`/lodge/food-bills/${f.id}`).then(() => loadPreview())}
                              >
                                Delete
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
</div>

              <div className="fb-addon">
                <span className="fb-addon-label">Add room</span>
                <select className="input input-sm" value={addRoomId} onChange={(e) => setAddRoomId(e.target.value)}>
                  <option value="">Room…</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.room_number} ({r.status})
                    </option>
                  ))}
                </select>
                <input className="input input-sm" placeholder="Tariff" value={addTariff} onChange={(e) => setAddTariff(e.target.value)} />
                <button type="button" className="btn btn-sm" onClick={() => void addRoom()}>
                  Add
                </button>
              </div>
            </div>

            <div className="fb-totals">
              <div className="fb-total-row">
                <span>Room charges</span>
                <strong>₹ {fmtAmt(preview.room_charges)}</strong>
              </div>
              <div className="fb-total-row">
                <span>Extra bed</span>
                <strong>₹ {fmtAmt(preview.extra_bed_charges)}</strong>
              </div>
              {preview.extra_bed_gst && preview.extra_bed_gst > 0 && (
                <div className="fb-total-row gst-row">
                  <span>Extra bed GST</span>
                  <strong>₹ {fmtAmt(preview.extra_bed_gst)}</strong>
                </div>
              )}
              <div className="fb-total-row">
                <span>Food</span>
                <strong>₹ {fmtAmt(preview.food_charges)}</strong>
              </div>
              {preview.food_gst && preview.food_gst > 0 && (
                <div className="fb-total-row gst-row">
                  <span>Food GST</span>
                  <strong>₹ {fmtAmt(preview.food_gst)}</strong>
                </div>
              )}
              <div className="fb-total-row">
                <span>Party Hall</span>
                <strong>₹ {fmtAmt(preview.party_hall_charges)}</strong>
              </div>
              <div className="fb-total-row total-gst">
                <span>GST</span>
                <strong>₹ {fmtAmt(preview.gst_amount)}</strong>
              </div>
              <div className="fb-total-row subtotal">
                <span>Subtotal</span>
                <strong>₹ {fmtAmt(preview.subtotal)}</strong>
              </div>
              {preview.advance_total > 0 && (
                <div className="fb-total-row advance">
                  <span>Less: Advance</span>
                  <strong>₹ {fmtAmt(preview.advance_total)}</strong>
                </div>
              )}
              <div className="fb-total-row balance">
                <span>Balance</span>
                <strong>₹ {fmtAmt(preview.balance_amount)}</strong>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export function DirectFinalBillPage() {
  return <FinalBillPage mode="direct" />
}

export function FinalBillModifyPage() {
  return <FinalBillPage mode="modify" />
}

export function LodgeAnalyticsPage() {
  const [stats, setStats] = useState<Record<string, number> | null>(null)
  useEffect(() => {
    void api.get<Record<string, number>>('/lodge/analytics').then(setStats)
  }, [])
  if (!stats) return <div className="page">Loading…</div>
  return (
    <div className="page">
      <h1>Lodge Analytics</h1>
      <div className="kpi-grid">
        {Object.entries(stats).map(([k, v]) => (
          <div key={k} className="kpi-card">
            <div className="kpi-label">{k.replace(/_/g, ' ')}</div>
            <div className="kpi-value">{typeof v === 'number' && k.includes('collection') ? `₹ ${v}` : v}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
