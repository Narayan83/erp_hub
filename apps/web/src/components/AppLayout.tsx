import { useEffect, useState } from 'react'
import { Outlet, useParams } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { PROFILE_NAME_EVENT } from '../lib/profileName'
import { MenuOverlayProvider } from './generp/MenuOverlay'
import Sidebar from './Sidebar'
import { HospitalShortcutBar } from '../pages/hospital/HospitalShortcutBar'
import { CorePrintPreviewHost } from '../print/CorePrintPreview'

export function AppLayout() {
  const { code } = useParams()
  const { user, menus, product, displayName, logout } = useAuth()
  const isHospital = (product || '').toLowerCase() === 'hospital'
  const [profileName, setProfileName] = useState('')

  useEffect(() => {
    if (product === 'generp') void import('../generp.css')
    if (product === 'kramcop') void import('../kramcop/kramcop.css')
    if (product === 'contract_farming') void import('../contract_farming/contract_farming.css')
  }, [product])

  useEffect(() => {
    if (!product) return
    let cancelled = false
    setProfileName('')
    const load = async () => {
      // Each product keeps its name in its own settings table.
      if (product === 'hospital') {
        const row = await api.get<{ name?: string | null }>('/hospital/hospital-profile')
        return row?.name
      }
      if (product === 'kramcop') {
        const row = await api.get<{ name_en?: string | null }>('/kramcop/company')
        return row?.name_en
      }
      const row = await api.get<{ name?: string | null }>('/company-profile')
      return row?.name
    }
    void load()
      .then((name) => {
        if (!cancelled && name) setProfileName(String(name).trim())
      })
      .catch(() => {
        /* settings may not exist yet — the product title stays as the fallback */
      })
    const onName = (event: Event) => {
      const name = String((event as CustomEvent<string>).detail || '').trim()
      if (name) setProfileName(name)
    }
    window.addEventListener(PROFILE_NAME_EVENT, onName)
    return () => {
      cancelled = true
      window.removeEventListener(PROFILE_NAME_EVENT, onName)
    }
  }, [product, isHospital])

  return (
    <MenuOverlayProvider currentCode={code || 'dashboard'}>
      <div className={`erp-shell product-${product || 'erp'}`}>
        <Sidebar
          theme="slate"
          user={user?.full_name || 'Admin'}
          product={product}
          displayName={profileName || displayName}
          menus={menus}
          onLogout={logout}
        />
        <main className="erp-main">
          {/* Popup shortcuts are hospital UI; print preview host is shared for any product. */}
          {isHospital ? <HospitalShortcutBar /> : null}
          <Outlet />
          <CorePrintPreviewHost />
        </main>
      </div>
    </MenuOverlayProvider>
  )
}
