/** Keep in step with modules/hospital/hms/services/patient_age.py */

export const AGE_UNITS = ['Years', 'Months', 'Days'] as const
export type AgeUnit = (typeof AGE_UNITS)[number]

export function splitAge(age: string | null | undefined): { value: string; unit: AgeUnit } {
  const match = (age || '').trim().match(/^(\d+)\s*(years?|months?|days?)$/i)
  if (!match) return { value: '', unit: 'Years' }
  const raw = match[2].toLowerCase()
  const unit: AgeUnit = raw.startsWith('mo') ? 'Months' : raw.startsWith('d') ? 'Days' : 'Years'
  return { value: match[1], unit }
}

export function joinAge(value: string, unit: AgeUnit): string {
  const number = value.trim()
  if (!number) return ''
  return `${number} ${unit}`
}

/** Any days or months, or years below 18. */
export function showGuardianFields(value: string, unit: string): boolean {
  if (unit === 'Days' || unit === 'Months') return true
  const number = Number(value)
  return value.trim() !== '' && Number.isFinite(number) && number < 18
}
