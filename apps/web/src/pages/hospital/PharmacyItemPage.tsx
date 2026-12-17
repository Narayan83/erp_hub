import { ActionSelectMaster, type MasterField } from './masters/ActionSelectMaster'

type Props = { itemType: string; title: string }

export function PharmacyItemPage({ itemType, title }: Props) {
  const fields: MasterField[] = [
    { key: 'code', label: 'Code', placeholder: 'Auto', readOnlyOnModify: true },
    { key: 'name', label: 'Name', required: true },
    { key: 'factor', label: 'Factor', type: 'number', step: 0.01 },
    { key: 'company_id', label: 'Company', type: 'select', optionsPath: '/hospital/pharmacy/code-masters', optionsParams: { master_type: 'MC' }, optionLabel: 'name', optionValue: 'id' },
    { key: 'hsn_code', label: 'HSN Code', placeholder: 'e.g., 30049099' },
    { key: 'tax_rate', label: 'Tax Rate (%)', type: 'number', step: 0.01 },
  ]
  return (
    <ActionSelectMaster
      title={title}
      listPath="/hospital/pharmacy/items"
      listParams={{ item_type: itemType }}
      codeKey="code"
      labelKey="name"
      defaults={{ code: '', name: '', factor: 1, item_type: itemType, hsn_code: '', tax_rate: 0 }}
      fields={fields}
      columns={[
        { key: 'code', label: 'Code' },
        { key: 'name', label: 'Name' },
        { key: 'factor', label: 'Factor' },
        { key: 'company_id', label: 'Company' },
        { key: 'hsn_code', label: 'HSN Code' },
        { key: 'tax_rate', label: 'Tax %' },
        { key: 'item_type', label: 'Type' },
      ]}
      mapCreate={(form) => ({
        code: String(form.code ?? '').trim() || null,
        name: form.name,
        item_type: itemType,
        factor: Number(form.factor) || 1,
        company_id: form.company_id || null,
        hsn_code: form.hsn_code || null,
        tax_rate: Number(form.tax_rate) || 0,
      })}
      mapUpdate={(form) => ({
        name: form.name,
        factor: Number(form.factor) || 1,
        company_id: form.company_id || null,
        hsn_code: form.hsn_code || null,
        tax_rate: Number(form.tax_rate) || 0,
      })}
    />
  )
}
