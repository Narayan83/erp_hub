const KEY = 'hms_last_created_patient'

/** Patient just saved on New Patient Creation, carried into billing screens. */
export type RememberedPatient = {
  id: string
  patient_no: string
  full_name: string
  mobile?: string | null
  first_name?: string
  middle_name?: string | null
  last_name?: string | null
}

export function rememberCreatedPatient(patient: RememberedPatient) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(patient))
  } catch {
    /* private mode / quota — billing screens stay manual */
  }
}

export function readRememberedPatient(): RememberedPatient | null {
  try {
    const raw = sessionStorage.getItem(KEY)
    if (!raw) return null
    const patient = JSON.parse(raw) as RememberedPatient
    if (!patient?.id || !patient.patient_no) return null
    return patient
  } catch {
    return null
  }
}
