import { HOSPITALS, SHORT_MONTHS } from '../constants/claim'
import type { Hospital, InvoiceItem } from '../types/claim'

export function todayStr(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function hospitalNameOf(
  id: string,
  hospitals: Hospital[] = HOSPITALS,
): string {
  return hospitals.find((h) => h.id === id)?.name ?? ''
}

export function fmtDisplayDate(iso: string): string {
  if (!iso) return ''
  const [y, m, d] = iso.split('-').map(Number)
  return `${SHORT_MONTHS[m - 1]} ${d}, ${y}`
}

export function fmt2(n: number | null | undefined): string {
  const val = typeof n === 'number' && Number.isFinite(n) ? n : 0
  return val.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

export function round2(n: number): number {
  return Math.round(n * 100) / 100
}

export function extOf(name: string): string {
  return name.includes('.') ? (name.split('.').pop() ?? 'inv').toLowerCase() : 'inv'
}

export function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(new Error('Read failed'))
    reader.readAsDataURL(file)
  })
}

export function exportInvoicesCsv(
  hospitalId: string,
  periodFrom: string,
  periodTo: string,
  invoices: InvoiceItem[],
  hospitals: Hospital[] = HOSPITALS,
): void {
  let run = 0
  const rows: (string | number)[][] = [
    ['Hospital', 'From', 'To', '#', 'Invoice', 'Amount', 'Running Total'],
  ]
  const hosp = hospitalNameOf(hospitalId, hospitals)
  invoices.forEach((inv, idx) => {
    run += inv.amount || 0
    rows.push([
      hosp,
      periodFrom,
      periodTo,
      idx + 1,
      inv.name,
      (inv.amount || 0).toFixed(2),
      run.toFixed(2),
    ])
  })
  const csv = rows
    .map((r) => r.map((x) => `"${String(x).replace(/"/g, '""')}"`).join(','))
    .join('\n')
  const blob = new Blob([csv], { type: 'text/csv' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'hospital-claim.csv'
  a.click()
  URL.revokeObjectURL(url)
}
