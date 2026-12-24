import type { ReactNode } from 'react'
import { DashboardPage } from './pages/DashboardPage'
import { CheckInPage } from './pages/CheckInPage'
import { RoomBookingPage } from './pages/RoomBookingPage'
import {
  AdditionalAdvancePage,
  GuestLookupPage,
  OpenStaysPage,
  RoomChangePage,
  RoomClosePage,
  RoomShiftPage,
} from './pages/RoomOpsPages'
import {
  DirectFinalBillPage,
  ExtraBedPage,
  FinalBillModifyPage,
  FinalBillPage,
  FoodBillPage,
  LodgeAnalyticsPage,
  PartyHallBillingPage,
} from './pages/BillingPages'
import {
  DailyCollectionReportPage,
  DaywiseCollectionReportPage,
  GstDetailsReportPage,
  RoomCollectionReportPage,
} from './pages/CollectionReportsPage'
import {
  GstSlabSettingsPage,
  LodgeSettingsPage,
  PartyHallMasterPage,
  ProductMasterPage,
  RoomMasterPage,
  RoomTypeMasterPage,
} from './pages/LodgeMastersPage'

/** Resolve Lodge sidebar / shortcut menu codes to their page components. */
export function renderLodgeMenuPage(raw: string): ReactNode | null {
  const code = raw.trim().toLowerCase().replace(/[\s-]+/g, '_')

  switch (code) {
    case 'dashboard':
      return <DashboardPage />
    case 'room_check_in':
      return <CheckInPage />
    case 'room_booking':
      return <RoomBookingPage />
    case 'additional_advance':
      return <AdditionalAdvancePage />
    case 'room_change':
      return <RoomChangePage />
    case 'room_shift':
      return <RoomShiftPage />
    case 'room_close':
      return <RoomClosePage />
    case 'extra_bed_entry':
      return <ExtraBedPage />
    case 'food_bill_entry':
      return <FoodBillPage />
    case 'party_hall_billing':
      return <PartyHallBillingPage />
    case 'final_bill':
      return <FinalBillPage />
    case 'direct_final_bill':
      return <DirectFinalBillPage />
    case 'final_bill_modify':
      return <FinalBillModifyPage />
    case 'open_stays':
      return <OpenStaysPage />
    case 'guest_lookup':
      return <GuestLookupPage />
    case 'room_type_master':
      return <RoomTypeMasterPage />
    case 'room_master':
      return <RoomMasterPage />
    case 'party_hall_master':
      return <PartyHallMasterPage />
    case 'product_master':
      return <ProductMasterPage />
    case 'gst_slab_settings':
      return <GstSlabSettingsPage />
    case 'lodge_settings':
      return <LodgeSettingsPage />
    case 'lodge_analytics':
      return <LodgeAnalyticsPage />
    case 'daily_collection_report':
      return <DailyCollectionReportPage />
    case 'gst_details_report':
      return <GstDetailsReportPage />
    case 'room_collection_report':
      return <RoomCollectionReportPage />
    case 'daywise_collection_report':
      return <DaywiseCollectionReportPage />
    default:
      return null
  }
}