import { useCallback, useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../billing/hms-master.css'
import { errMsg, fmtMoney, unwrapList } from '../shared/hmsShared'
import { PatientRecordsViewer } from './PatientRecordsViewer'

type Opd = { id: string; bill_no: string; bill_date: string; doctor_name?: string | null; department_name?: string | null; net_amount: number | string }
type Ipd = { id: string; bill_no: string; admission_no?: string | null; discharge_date?: string; doctor_name?: string | null; ward_name?: string | null; net_amount: number | string }
export type RecordPatient = { id: string; patient_no: string; full_name: string }

/** OPD bills, IPD bills and scanned documents of one patient. */
export function PatientRecordPanel({ patient }: { patient: RecordPatient }) {
  const [opd, setOpd] = useState<Opd[]>([])
  const [ipd, setIpd] = useState<Ipd[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setError(null)
    const [o, i] = await Promise.allSettled([
      api.get<unknown>('/hospital/opd-bills/by-patient', { patient_id: patient.id }),
      api.get<unknown>('/hospital/ipd-discharge/by-patient', { patient_id: patient.id }),
    ])
    setOpd(o.status === 'fulfilled' ? unwrapList<Opd>(o.value) : [])
    setIpd(i.status === 'fulfilled' ? unwrapList<Ipd>(i.value) : [])
    const failed = [o, i].find((r) => r.status === 'rejected') as PromiseRejectedResult | undefined
    if (failed) setError(errMsg(failed.reason))
  }, [patient.id])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div>
      <div className="hms-box" style={{ marginTop: 8 }}>
        <div className="hms-box-title">Patient</div>
        <strong>
          {patient.patient_no} — {patient.full_name}
        </strong>
      </div>
      {error && <div className="hms-error">{error}</div>}

      <div className="hms-box">
        <div className="hms-box-title">OPD Bills ({opd.length})</div>
        <div className="hms-table-wrap" style={{ maxHeight: 200 }}>
          <table className="hms-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Bill No</th>
                <th>Doctor</th>
                <th>Department</th>
                <th>Net</th>
              </tr>
            </thead>
            <tbody>
              {opd.map((b) => (
                <tr key={b.id}>
                  <td>{b.bill_date}</td>
                  <td>{b.bill_no}</td>
                  <td>{b.doctor_name}</td>
                  <td>{b.department_name}</td>
                  <td>{fmtMoney(b.net_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="hms-box">
        <div className="hms-box-title">IPD / Discharge ({ipd.length})</div>
        <div className="hms-table-wrap" style={{ maxHeight: 200 }}>
          <table className="hms-table">
            <thead>
              <tr>
                <th>Admission</th>
                <th>Bill No</th>
                <th>Discharge</th>
                <th>Doctor</th>
                <th>Ward</th>
                <th>Net</th>
              </tr>
            </thead>
            <tbody>
              {ipd.map((b) => (
                <tr key={b.id}>
                  <td>{b.admission_no}</td>
                  <td>{b.bill_no}</td>
                  <td>{b.discharge_date}</td>
                  <td>{b.doctor_name}</td>
                  <td>{b.ward_name}</td>
                  <td>{fmtMoney(b.net_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="hms-box">
        <div className="hms-box-title">Patient Records</div>
        <PatientRecordsViewer patientId={patient.id} patientNo={patient.patient_no} patientName={patient.full_name} />
      </div>
    </div>
  )
}
