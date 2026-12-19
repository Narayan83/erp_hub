import { ActionSelectMaster } from './ActionSelectMaster'

export function PatientServiceSubMasterPage() {
  return (
    <ActionSelectMaster
      title="Patient Service Sub Masters"
      hint="Sub services belong to a patient service (for example, Consultation → General / Specialist). Pick the parent service, then add its sub services."
      listPath="/hospital/patient-services/sub-services"
      listParams={{ service_id: '' }}
      defaults={{ service_id: '', code: '', name: '', rate: 0 }}
      fields={[
        {
          key: 'service_id',
          label: 'Service',
          type: 'select',
          optionsPath: '/hospital/patient-services',
          required: true,
        },
        { key: 'code', label: 'Code', required: false },
        { key: 'name', label: 'Sub Service Name', required: true },
        { key: 'rate', label: 'Rate', type: 'number', required: false },
      ]}
      columns={[
        { key: 'service_name', label: 'Service' },
        { key: 'code', label: 'Code' },
        { key: 'name', label: 'Sub Service' },
        { key: 'rate', label: 'Rate' },
      ]}
      mapCreate={(form) => ({
        service_id: String(form.service_id || '').trim(),
        code: String(form.code || '').trim(),
        name: form.name,
        rate: Number(form.rate) || 0,
      })}
      mapUpdate={(form) => ({
        code: String(form.code || '').trim(),
        name: form.name,
        rate: Number(form.rate) || 0,
      })}
    />
  )
}
