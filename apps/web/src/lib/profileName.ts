/** Sidebar title follows the name saved in this product's settings. */
export const PROFILE_NAME_EVENT = 'erp-profile-name'

export function publishProfileName(name: string | null | undefined) {
  const next = String(name || '').trim()
  if (!next) return
  window.dispatchEvent(new CustomEvent(PROFILE_NAME_EVENT, { detail: next }))
}
