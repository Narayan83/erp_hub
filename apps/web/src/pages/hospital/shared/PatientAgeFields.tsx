import { AGE_UNITS, AgeUnit, showGuardianFields } from './patientAge'

type Guardian = {
  accompanied_by: string
  accompanied_aadhar: string
  accompanied_contact: string
  accompanied_relation: string
}

export function AgeValueField({
  value,
  unit,
  disabled,
  onChange,
}: {
  value: string
  unit: AgeUnit
  disabled?: boolean
  onChange: (value: string, unit: AgeUnit) => void
}) {
  return (
    <div className="hms-identity-name">
      <input
        className="hms-field"
        inputMode="numeric"
        disabled={disabled}
        value={value}
        aria-label="Age"
        onChange={(e) => onChange(e.target.value.replace(/[^\d]/g, ''), unit)}
      />
      <select
        className="hms-field hms-age-unit"
        disabled={disabled}
        aria-label="Age unit"
        value={unit}
        onChange={(e) => onChange(value, e.target.value as AgeUnit)}
      >
        {AGE_UNITS.map((item) => (
          <option key={item} value={item}>
            {item}
          </option>
        ))}
      </select>
    </div>
  )
}

export function GuardianFields({
  ageValue,
  ageUnit,
  form,
  disabled,
  onChange,
}: {
  ageValue: string
  ageUnit: AgeUnit
  form: Guardian
  disabled?: boolean
  onChange: (key: keyof Guardian, value: string) => void
}) {
  if (!showGuardianFields(ageValue, ageUnit)) return null
  const fields: Array<[keyof Guardian, string]> = [
    ['accompanied_by', 'Accompanied by'],
    ['accompanied_aadhar', 'Aadhar'],
    ['accompanied_contact', 'Contact number'],
    ['accompanied_relation', 'Relation'],
  ]
  return (
    <>
      {fields.map(([key, label]) => (
        <div className="hms-field-wrap" key={key}>
          <label>{label}</label>
          <input
            className="hms-field"
            disabled={disabled}
            value={form[key]}
            onChange={(e) => onChange(key, e.target.value)}
          />
        </div>
      ))}
    </>
  )
}
