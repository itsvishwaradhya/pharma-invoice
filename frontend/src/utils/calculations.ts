import { MAX_AMOUNT, MAX_PERIOD_DAYS } from '../constants/claim'
import type {
  AggregatedItemData,
  InvoiceItem,
  TaxSlabData,
} from '../types/claim'
import { round2, todayStr } from './format'

export interface ClaimRowCalculation {
  ptr: number
  pti: number
  diff: number
  claimValue: number
  mrpAmount: number
}

export function computeClaimRow(
  mrp: number,
  discountPct: number,
  qty: number,
): ClaimRowCalculation {
  const m = Number.isFinite(mrp) && mrp >= 0 ? mrp : 0
  const dPct = Number.isFinite(discountPct) && discountPct >= 0 ? discountPct : 0
  const q = Number.isFinite(qty) && qty >= 0 ? qty : 0
  const ptr = m / 1.14 / 1.18
  const pti = ptr - ptr * (dPct / 100)
  const diff = ptr - pti
  const claimValue = q * diff
  const mrpAmount = q * m
  return { ptr, pti, diff, claimValue, mrpAmount }
}

export function computeAggregatedItems(
  invoices: InvoiceItem[],
): AggregatedItemData[] {
  const byItem = new Map<
    string,
    {
      files: Set<number>
      qty: number
      taxable: number
      tax: number
      amount: number
      defaultPrice: number
      defaultDiscountPct: number
    }
  >()

  invoices.forEach((inv) => {
    (inv.items || []).forEach((it) => {
      const existing = byItem.get(it.description) ?? {
        files: new Set<number>(),
        qty: 0,
        taxable: 0,
        tax: 0,
        amount: 0,
        defaultPrice: 0,
        defaultDiscountPct: 0,
      }
      existing.files.add(inv.id)
      existing.qty += it.qty ?? 0
      existing.taxable += it.taxable ?? 0
      existing.tax += it.tax ?? 0
      existing.amount += it.amount ?? 0
      if (
        !existing.defaultPrice &&
        typeof it.list_price === 'number' &&
        Number.isFinite(it.list_price) &&
        it.list_price > 0
      ) {
        existing.defaultPrice = it.list_price
      }
      if (
        !existing.defaultDiscountPct &&
        typeof it.disc_pct === 'number' &&
        Number.isFinite(it.disc_pct) &&
        it.disc_pct > 0
      ) {
        existing.defaultDiscountPct = round2(it.disc_pct)
      }
      byItem.set(it.description, existing)
    })
  })

  return [...byItem.entries()]
    .map(([description, data]) => ({
      description,
      fileCount: data.files.size,
      qty: data.qty,
      taxable: data.taxable,
      tax: data.tax,
      amount: data.amount,
      defaultPrice: data.defaultPrice,
      defaultDiscountPct: data.defaultDiscountPct,
    }))
    .sort((a, b) =>
      a.description.localeCompare(b.description, undefined, {
        sensitivity: 'base',
      }),
    )
}

export function computeTaxSlabs(invoices: InvoiceItem[]): TaxSlabData[] {
  const bySlab = new Map<number, Omit<TaxSlabData, 'tax_pct'>>()
  invoices.forEach((inv) => {
    (inv.items || []).forEach((it) => {
      const pct = it.tax_pct
      const slab = bySlab.get(pct) ?? {
        count: 0,
        qty: 0,
        taxable: 0,
        tax: 0,
        amount: 0,
      }
      slab.count += 1
      slab.qty += it.qty ?? 0
      slab.taxable += it.taxable ?? 0
      slab.tax += it.tax ?? 0
      slab.amount += it.amount ?? 0
      bySlab.set(pct, slab)
    })
  })

  return [...bySlab.entries()]
    .map(([tax_pct, s]) => ({ tax_pct, ...s }))
    .sort((a, b) => Number(a.tax_pct) - Number(b.tax_pct))
}

export function resolveItemMrp(
  item: AggregatedItemData,
  itemPrices: Record<string, number>,
): number {
  return Object.prototype.hasOwnProperty.call(itemPrices, item.description)
    ? itemPrices[item.description]
    : item.defaultPrice
}

export function resolveItemDiscount(
  item: AggregatedItemData,
  itemDiscounts: Record<string, number>,
): number {
  return Object.prototype.hasOwnProperty.call(itemDiscounts, item.description)
    ? itemDiscounts[item.description]
    : item.defaultDiscountPct
}

export function computeTotalClaimValue(
  aggregatedItems: AggregatedItemData[],
  itemPrices: Record<string, number>,
  itemDiscounts: Record<string, number>,
): number {
  const raw = aggregatedItems.reduce((sum, item) => {
    const mrp = resolveItemMrp(item, itemPrices)
    const disc = resolveItemDiscount(item, itemDiscounts)
    return sum + computeClaimRow(mrp, disc, item.qty).claimValue
  }, 0)
  return round2(raw)
}

export function validateRowAmount(amt: number): string {
  if (!Number.isFinite(amt) || amt <= 0) return 'Must be > 0'
  if (amt > MAX_AMOUNT) return `Max ${MAX_AMOUNT.toLocaleString()}`
  return ''
}

export interface FormValidationResult {
  valid: boolean
  hospitalError: string
  periodError: string
}

export function validateClaimForm(
  hospitalId: string,
  periodFrom: string,
  periodTo: string,
): FormValidationResult {
  const today = todayStr()
  const hospitalError = hospitalId ? '' : 'Please select a hospital.'

  let periodError = ''
  if (!periodFrom || !periodTo) {
    periodError = 'Please choose both start and end dates.'
  } else if (periodFrom > today || periodTo > today) {
    periodError = 'Claim period dates cannot be in the future.'
  } else if (periodFrom > periodTo) {
    periodError = 'End date cannot be earlier than start date.'
  } else {
    const days =
      (new Date(periodTo).getTime() - new Date(periodFrom).getTime()) /
      86_400_000
    if (days > MAX_PERIOD_DAYS) {
      periodError = `Claim period cannot exceed ${MAX_PERIOD_DAYS} days.`
    }
  }

  return {
    valid: !hospitalError && !periodError,
    hospitalError,
    periodError,
  }
}
