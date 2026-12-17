import { ActionSelectMaster, type MasterField } from '../masters/ActionSelectMaster'

type Props = { title: string; masterType: string }

export function PharmacyCodeMasterPage({ title, masterType }: Props) {
  const isCompany = masterType === 'MC'
  const companyFields: MasterField[] = [
    { key: 'code', label: 'Code', placeholder: 'Auto', readOnlyOnModify: true },
    { key: 'name', label: 'Name', required: true },
    { key: 'address', label: 'Address', type: 'textarea', rows: 3 },
    { key: 'sort_order', label: 'Sort Order', type: 'number' },
  ]
  const otherFields: MasterField[] = [
    { key: 'code', label: 'Code', placeholder: 'Auto', readOnlyOnModify: true },
    { key: 'name', label: 'Name', required: true },
    { key: 'sort_order', label: 'Sort Order', type: 'number' },
  ]
  return (
    <ActionSelectMaster
      title={title}
      listPath="/hospital/pharmacy/code-masters"
      listParams={{ master_type: masterType }}
      codeKey="code"
      labelKey="name"
      defaults={{ code: '', name: '', master_type: masterType, sort_order: 0, address: '' }}
      fields={isCompany ? companyFields : otherFields}
      columns={[
        { key: 'code', label: 'Code' },
        { key: 'name', label: 'Name' },
        ...(isCompany ? [{ key: 'address', label: 'Address' }] : []),
        { key: 'sort_order', label: 'Sort' },
      ]}
      mapCreate={(form) => ({
        code: String(form.code ?? '').trim() || null,
        name: form.name,
        master_type: masterType,
        sort_order: Number(form.sort_order) || 0,
        ...(isCompany && { address: form.address }),
      })}
      mapUpdate={(form) => ({
        name: form.name,
        sort_order: Number(form.sort_order) || 0,
        ...(isCompany && { address: form.address }),
      })}
    />
  )
}
