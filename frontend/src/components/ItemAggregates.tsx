import { ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import {
  selectAggregatedItems,
  selectTaxSlabs,
  selectTotalItemCount,
} from '../store/selectors'
import {
  loadMoreAggItems,
  setItemDiscount,
  setItemPrice,
} from '../store/slices/claimFormSlice'
import {
  computeClaimRow,
  resolveItemDiscount,
  resolveItemMrp,
} from '../utils/calculations'
import { fmt2, round2 } from '../utils/format'
import styles from './ItemAggregates.module.css'

export function ItemAggregates() {
  const aggItems = useAppSelector(selectAggregatedItems)
  const taxSlabs = useAppSelector(selectTaxSlabs)
  const totalItemCount = useAppSelector(selectTotalItemCount)
  const aggLimit = useAppSelector((s) => s.claimForm.aggLimit)
  const itemPrices = useAppSelector((s) => s.claimForm.itemPrices)
  const itemDiscounts = useAppSelector((s) => s.claimForm.itemDiscounts)
  const dispatch = useAppDispatch()

  const [slabOpen, setSlabOpen] = useState(false)

  const aggTotals = aggItems.reduce(
    (acc, item) => {
      const mrp = resolveItemMrp(item, itemPrices)
      const disc = resolveItemDiscount(item, itemDiscounts)
      const calc = computeClaimRow(mrp, disc, item.qty)
      acc.qty += item.qty
      acc.taxable += item.taxable
      acc.tax += item.tax
      acc.invoiceAmt += item.amount
      acc.claimVal += calc.claimValue
      return acc
    },
    { qty: 0, taxable: 0, tax: 0, invoiceAmt: 0, claimVal: 0 },
  )

  const visibleAggItems = aggItems.slice(0, aggLimit)
  const remaining = aggItems.length - visibleAggItems.length

  const slabTotals = taxSlabs.reduce(
    (acc, s) => ({
      count: acc.count + s.count,
      qty: acc.qty + s.qty,
      taxable: acc.taxable + s.taxable,
      tax: acc.tax + s.tax,
      amount: acc.amount + s.amount,
    }),
    { count: 0, qty: 0, taxable: 0, tax: 0, amount: 0 },
  )

  return (
    <div className={styles.container}>
      <div>
        <h3 className={styles.heading}>
          Item-wise Aggregates (across uploaded PDFs)
        </h3>
        <div className={styles.scrollBox}>
          <table className={styles.aggTable}>
            <thead className={styles.stickyHead}>
              <tr>
                <th className={`ui-th text-left ${styles.headCell}`}>
                  Item Description
                </th>
                <th className={`ui-th text-right ${styles.headCell}`}>Qty</th>
                <th className={`ui-th text-right ${styles.headCell}`}>
                  Taxable
                </th>
                <th className={`ui-th text-right ${styles.headCell}`}>Tax</th>
                <th className={`ui-th text-right ${styles.headCell}`}>
                  Invoice Amount
                </th>
                <th
                  className={`ui-th text-right ${styles.headCell} ${styles.minCol}`}
                  title="Discount percentage (e.g. 10 for 10%)"
                >
                  Discount %
                </th>
                <th
                  className={`ui-th text-right ${styles.headCell} ${styles.minCol}`}
                >
                  MRP
                </th>
                <th className={`ui-th text-right ${styles.headCell}`}>PTR</th>
                <th className={`ui-th text-right ${styles.headCell}`}>PTI</th>
                <th className={`ui-th text-right ${styles.headCell}`}>
                  Difference
                </th>
                <th className={`ui-th text-right ${styles.headCell}`}>
                  Claim Value
                </th>
              </tr>
            </thead>
            <tbody>
              {visibleAggItems.map((item) => {
                const mrpVal = resolveItemMrp(item, itemPrices)
                const discVal = resolveItemDiscount(item, itemDiscounts)
                const calc = computeClaimRow(mrpVal, discVal, item.qty)

                return (
                  <tr key={item.description} className={styles.row}>
                    <td className="ui-td">{item.description}</td>
                    <td className="ui-td text-right tabular-nums">
                      {round2(item.qty)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(item.taxable)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(item.tax)}
                    </td>
                    <td className="ui-td text-right tabular-nums font-medium">
                      {fmt2(item.amount)}
                    </td>
                    <td className={`ui-td text-right ${styles.minCol}`}>
                      <input
                        type="number"
                        min="0"
                        max="100"
                        step="0.01"
                        placeholder="0.00"
                        title="Discount percentage (e.g. 10 = 10%)"
                        className={`tabular-nums ${styles.priceInput}`}
                        value={discVal > 0 ? discVal : ''}
                        onChange={(e) => {
                          const raw = parseFloat(e.target.value)
                          const next =
                            Number.isFinite(raw) && raw >= 0 ? raw : 0
                          dispatch(
                            setItemDiscount({
                              description: item.description,
                              value: next,
                            }),
                          )
                        }}
                      />
                    </td>
                    <td className={`ui-td text-right ${styles.minCol}`}>
                      <input
                        type="number"
                        min="0"
                        step="0.01"
                        placeholder="0.00"
                        className={`tabular-nums ${styles.priceInput}`}
                        value={mrpVal > 0 ? mrpVal : ''}
                        onChange={(e) => {
                          const raw = parseFloat(e.target.value)
                          const next =
                            Number.isFinite(raw) && raw >= 0 ? raw : 0
                          dispatch(
                            setItemPrice({
                              description: item.description,
                              value: next,
                            }),
                          )
                        }}
                      />
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(calc.ptr)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(calc.pti)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(calc.diff)}
                    </td>
                    <td className="ui-td text-right tabular-nums font-bold text-primary">
                      {fmt2(calc.claimValue)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
            {aggItems.length > 0 && (
              <tfoot className={styles.tfoot}>
                <tr>
                  <td className="ui-td">Total ({aggItems.length} unique)</td>
                  <td className="ui-td text-right tabular-nums">
                    {round2(aggTotals.qty)}
                  </td>
                  <td className="ui-td text-right tabular-nums">
                    {fmt2(aggTotals.taxable)}
                  </td>
                  <td className="ui-td text-right tabular-nums">
                    {fmt2(aggTotals.tax)}
                  </td>
                  <td className="ui-td text-right tabular-nums">
                    {fmt2(aggTotals.invoiceAmt)}
                  </td>
                  <td className="ui-td text-right text-muted">—</td>
                  <td className="ui-td text-right text-muted">—</td>
                  <td className="ui-td text-right text-muted">—</td>
                  <td className="ui-td text-right text-muted">—</td>
                  <td className="ui-td text-right text-muted">—</td>
                  <td className="ui-td text-right tabular-nums text-primary">
                    {fmt2(aggTotals.claimVal)}
                  </td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
        {remaining > 0 && (
          <button
            type="button"
            className={`ui-btn ui-btn-outline ui-btn-sm ${styles.loadMoreBtn}`}
            onClick={() => dispatch(loadMoreAggItems())}
          >
            Load More ({remaining} remaining)
          </button>
        )}
      </div>

      <div>
        <button
          type="button"
          aria-expanded={slabOpen}
          className={styles.slabToggle}
          onClick={() => setSlabOpen((prev) => !prev)}
        >
          <span>By Tax % (across uploaded PDFs)</span>
          <ChevronDown
            size={16}
            className={`${styles.slabArrow} ${slabOpen ? 'rotate-180' : ''}`}
          />
        </button>

        {slabOpen && (
          <div className={styles.slabWrap}>
            <table className={styles.slabTable}>
              <thead className={styles.slabHead}>
                <tr>
                  <th className="ui-th text-right">Tax %</th>
                  <th className="ui-th text-right">Items</th>
                  <th className="ui-th text-right">Qty</th>
                  <th className="ui-th text-right">Taxable</th>
                  <th className="ui-th text-right">Tax</th>
                  <th className="ui-th text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                {taxSlabs.map((slab) => (
                  <tr key={slab.tax_pct} className={styles.slabRow}>
                    <td className="ui-td text-right tabular-nums">
                      {slab.tax_pct}%
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {slab.count}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {round2(slab.qty)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(slab.taxable)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(slab.tax)}
                    </td>
                    <td className="ui-td text-right tabular-nums font-medium">
                      {fmt2(slab.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
              {taxSlabs.length > 0 && (
                <tfoot className={styles.slabFoot}>
                  <tr>
                    <td className="ui-td text-right">Total</td>
                    <td className="ui-td text-right tabular-nums">
                      {slabTotals.count}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {round2(slabTotals.qty)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(slabTotals.taxable)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(slabTotals.tax)}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      {fmt2(slabTotals.amount)}
                    </td>
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        )}
      </div>

      {totalItemCount === 0 && (
        <p className={styles.emptyText}>
          No line items extracted yet — upload a text-based invoice PDF.
        </p>
      )}
    </div>
  )
}
