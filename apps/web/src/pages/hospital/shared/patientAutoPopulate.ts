import { useEffect, useState } from 'react'
import { api } from '../../../api/client'
import { readRememberedPatient, type RememberedPatient } from './rememberedPatient'

/** Hospital setting: copy the last created patient into billing forms. Default on. */
export async function fetchPatientIdAutoPopulate(): Promise<boolean> {
  try {
    const profile = await api.get<{ patient_id_auto_populate?: boolean }>('/hospital/hospital-profile')
    return profile.patient_id_auto_populate !== false
  } catch {
    return true
  }
}

export function usePatientIdAutoPopulate(): boolean {
  const [enabled, setEnabled] = useState(true)

  useEffect(() => {
    let cancelled = false
    void fetchPatientIdAutoPopulate().then((value) => {
      if (!cancelled) setEnabled(value)
    })
    return () => {
      cancelled = true
    }
  }, [])

  return enabled
}

/** Last created patient, only when Patient ID auto-populate is enabled. */
export async function readRememberedPatientIfAutoPopulate(): Promise<RememberedPatient | null> {
  if (!(await fetchPatientIdAutoPopulate())) return null
  return readRememberedPatient()
}
