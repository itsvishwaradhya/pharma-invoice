import { createSelector } from '@reduxjs/toolkit'
import {
  computeAggregatedItems,
  computeTaxSlabs,
  computeTotalClaimValue,
  validateClaimForm,
} from '../utils/calculations'
import { round2 } from '../utils/format'
import type { RootState } from './index'

export const selectInvoices = (state: RootState) => state.claimForm.invoices
export const selectItemPrices = (state: RootState) => state.claimForm.itemPrices
export const selectItemDiscounts = (state: RootState) =>
  state.claimForm.itemDiscounts

export const selectAggregatedItems = createSelector(
  [selectInvoices],
  (invoices) => computeAggregatedItems(invoices),
)

export const selectTaxSlabs = createSelector([selectInvoices], (invoices) =>
  computeTaxSlabs(invoices),
)

export const selectInvoicesWithRunningTotal = createSelector(
  [selectInvoices],
  (invoices) =>
    invoices.reduce<
      Array<{ inv: (typeof invoices)[number]; idx: number; running: number }>
    >((acc, inv, idx) => {
      const prev = idx > 0 ? acc[idx - 1].running : 0
      acc.push({ inv, idx, running: round2(prev + (inv.amount || 0)) })
      return acc
    }, []),
)

export const selectTotalInvoiceAmount = createSelector(
  [selectInvoices],
  (invoices) =>
    round2(invoices.reduce((sum, inv) => sum + (inv.amount || 0), 0)),
)

export const selectTotalItemCount = createSelector(
  [selectInvoices],
  (invoices) =>
    invoices.reduce(
      (sum, inv) => sum + (Array.isArray(inv.items) ? inv.items.length : 0),
      0,
    ),
)

export const selectTotalClaimValue = createSelector(
  [selectAggregatedItems, selectItemPrices, selectItemDiscounts],
  (aggItems, itemPrices, itemDiscounts) =>
    computeTotalClaimValue(aggItems, itemPrices, itemDiscounts),
)

export const selectFormValidation = createSelector(
  [
    (state: RootState) => state.claimForm.hospitalId,
    (state: RootState) => state.claimForm.periodFrom,
    (state: RootState) => state.claimForm.periodTo,
  ],
  (hospitalId, periodFrom, periodTo) =>
    validateClaimForm(hospitalId, periodFrom, periodTo),
)
