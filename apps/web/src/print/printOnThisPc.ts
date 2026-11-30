/**
 * Send the preview HTML to the printer chosen in Print Master on this PC.
 * The browser print dialog is not used — the same HTML the preview shows is printed.
 */
import { api } from '../api/client'
import { loadSavedPrinter } from '../lib/printPreferences'

export async function printHtmlOnThisPc(html: string, reportCode?: string): Promise<string> {
  const markup = String(html || '')
  if (!markup.trim()) throw new Error('Nothing to print')
  const printer = await loadSavedPrinter(reportCode)
  const result = await api.post<{ message?: string; printer?: string }>('/print-configs/print', {
    html: markup,
    printer_name: printer || null,
    copies: 1,
  })
  return result.message || `Sent to ${result.printer || 'the printer'}`
}
