import { ChevronDown, FileText, Trash2 } from 'lucide-react'
import { Fragment } from 'react'
import { ITEM_PAGE_SIZE } from '../constants/claim'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { selectInvoicesWithRunningTotal } from '../store/selectors'
import {
  loadMoreInvoiceItems,
  removeInvoice,
  retryInvoiceExtraction,
  toggleExpandedInvoice,
} from '../store/slices/claimFormSlice'
import { openModal } from '../store/slices/uiSlice'
import { fmt2 } from '../utils/format'
import styles from './InvoicesTable.module.css'

export function InvoicesTable() {
  const rows = useAppSelector(selectInvoicesWithRunningTotal)
  const expandedIds = useAppSelector((s) => s.claimForm.expandedIds)
  const itemLimits = useAppSelector((s) => s.claimForm.itemLimits)
  const dispatch = useAppDispatch()

  return (
    <div className={styles.panel}>
      {rows.length === 0 ? (
        <div className={styles.emptyState}>
          <FileText size={32} className={styles.emptyIcon} />
          <p className={styles.emptyText}>No invoices uploaded</p>
        </div>
      ) : (
        <table className={styles.table}>
          <thead className={styles.thead}>
            <tr>
              <th className={`ui-th ${styles.colIndex}`}>#</th>
              <th className="ui-th">Invoice File</th>
              <th className={`ui-th text-right ${styles.colAmount}`}>Amount</th>
              <th className={`ui-th text-right ${styles.colRunning}`}>
                Running Total
              </th>
              <th className={`ui-th text-right ${styles.colActions}`}>
                Actions
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ inv, idx, running: run }) => {
              const isExpanded = expandedIds.includes(inv.id)
              const itemCount = Array.isArray(inv.items) ? inv.items.length : 0
              const incompleteCount = inv.incompleteItemCount || 0
              const showRetry =
                (inv.status === 'error' || incompleteCount > 0) && inv.hasFile
              const items = Array.isArray(inv.items) ? inv.items : []
              const limit = itemLimits[inv.id] ?? ITEM_PAGE_SIZE
              const visibleItems = items.slice(0, limit)
              const totals = items.reduce(
                (acc, it) => ({
                  qty: acc.qty + (it.qty ?? 0),
                  taxable: acc.taxable + (it.taxable ?? 0),
                  tax: acc.tax + (it.tax ?? 0),
                  amount: acc.amount + (it.amount ?? 0),
                }),
                { qty: 0, taxable: 0, tax: 0, amount: 0 },
              )

              return (
                <Fragment key={inv.id}>
                  <tr className={styles.row}>
                    <td className="ui-td tabular-nums text-muted">
                      {idx + 1}
                    </td>
                    <td className="ui-td">
                      <div className={styles.fileCell}>
                        <span
                          className={`ui-badge ui-badge-secondary ${styles.extBadge}`}
                        >
                          {inv.ext.slice(0, 4)}
                        </span>
                        <div className={styles.fileInfo}>
                          <span className={styles.fileTitle}>{inv.name}</span>
                          {inv.status === 'extracting' ? (
                            <span className={styles.fileSub}>
                              Extracting items…
                            </span>
                          ) : inv.status === 'error' ? (
                            <span className={styles.fileSubError}>
                              {inv.errorMsg || 'Extraction failed'}
                            </span>
                          ) : incompleteCount > 0 ? (
                            <span className={styles.fileSubWarn}>
                              {itemCount} items · {incompleteCount} missing
                              qty/price
                            </span>
                          ) : itemCount > 0 ? (
                            <span className={styles.fileSub}>
                              {itemCount} {itemCount === 1 ? 'item' : 'items'}
                            </span>
                          ) : null}
                        </div>
                      </div>
                    </td>
                    <td className="ui-td text-right tabular-nums font-medium">
                      {inv.status === 'extracting' ? (
                        <span className={styles.extractingText}>
                          Extracting…
                        </span>
                      ) : inv.status === 'error' ? (
                        <span
                          className={styles.failedText}
                          title={inv.errorMsg || 'Extraction failed'}
                        >
                          Failed
                        </span>
                      ) : (
                        fmt2(inv.amount)
                      )}
                    </td>
                    <td className="ui-td text-right tabular-nums">
                      <span className="font-semibold">{fmt2(run)}</span>
                    </td>
                    <td className="ui-td text-right whitespace-nowrap">
                      {showRetry && (
                        <button
                          type="button"
                          className={`ui-btn ui-btn-outline ui-btn-sm ${
                            inv.status === 'error'
                              ? styles.retryErrorBtn
                              : styles.retryWarnBtn
                          }`}
                          onClick={() =>
                            dispatch(retryInvoiceExtraction(inv.id))
                          }
                        >
                          Retry
                        </button>
                      )}
                      <button
                        type="button"
                        className={`ui-btn ui-btn-outline ui-btn-sm ${styles.actionBtn}`}
                        title={isExpanded ? 'Hide items' : 'Show items'}
                        onClick={() => dispatch(toggleExpandedInvoice(inv.id))}
                      >
                        <ChevronDown
                          size={14}
                          className={`${styles.chevron} ${isExpanded ? 'rotate-180' : ''}`}
                        />
                      </button>
                      {inv.hasFile && (
                        <button
                          type="button"
                          className={`ui-btn ui-btn-outline ui-btn-sm ${styles.actionBtn}`}
                          onClick={() =>
                            dispatch(
                              openModal({
                                kind: 'filePreview',
                                title: inv.name,
                                fileId: inv.id,
                                ext: inv.ext,
                              }),
                            )
                          }
                        >
                          View
                        </button>
                      )}
                      <button
                        type="button"
                        className={`ui-btn ui-btn-destructive-ghost ui-btn-sm ${styles.delBtn}`}
                        title="Remove"
                        onClick={() => dispatch(removeInvoice(inv.id))}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>

                  {isExpanded && (
                    <tr className={styles.detailRow}>
                      <td colSpan={5} className={`ui-td ${styles.detailCell}`}>
                        {items.length === 0 ? (
                          <span className="text-muted">
                            No line items could be extracted from this PDF.
                          </span>
                        ) : (
                          <>
                            <div className={styles.innerWrap}>
                              <table className={styles.innerTable}>
                                <thead className={styles.innerHead}>
                                  <tr>
                                    <th className="ui-th">#</th>
                                    <th className="ui-th">Item Description</th>
                                    <th className="ui-th">HSN</th>
                                    <th className="ui-th text-right">Qty</th>
                                    <th className="ui-th text-right">Tax %</th>
                                    <th className="ui-th text-right">Taxable</th>
                                    <th className="ui-th text-right">Tax</th>
                                    <th className="ui-th text-right">Amount</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {visibleItems.map((it, i) => (
                                    <tr key={`${inv.id}-item-${i}`}>
                                      <td className="ui-td">{i + 1}</td>
                                      <td className="ui-td">{it.description}</td>
                                      <td className="ui-td">{it.hsn}</td>
                                      <td className="ui-td text-right tabular-nums">
                                        {it.qty ?? ''}
                                      </td>
                                      <td className="ui-td text-right tabular-nums">
                                        {it.tax_pct}
                                      </td>
                                      <td className="ui-td text-right tabular-nums">
                                        {fmt2(it.taxable)}
                                      </td>
                                      <td className="ui-td text-right tabular-nums">
                                        {fmt2(it.tax)}
                                      </td>
                                      <td className="ui-td text-right tabular-nums font-medium">
                                        {fmt2(it.amount)}
                                      </td>
                                    </tr>
                                  ))}
                                  <tr className={styles.innerTotalRow}>
                                    <td className="ui-td" colSpan={3}>
                                      Total ({items.length} items)
                                    </td>
                                    <td className="ui-td text-right tabular-nums">
                                      {totals.qty}
                                    </td>
                                    <td className="ui-td" />
                                    <td className="ui-td text-right tabular-nums">
                                      {fmt2(totals.taxable)}
                                    </td>
                                    <td className="ui-td text-right tabular-nums">
                                      {fmt2(totals.tax)}
                                    </td>
                                    <td className="ui-td text-right tabular-nums">
                                      {fmt2(totals.amount)}
                                    </td>
                                  </tr>
                                </tbody>
                              </table>
                            </div>
                            {items.length > visibleItems.length && (
                              <button
                                type="button"
                                className={`ui-btn ui-btn-outline ui-btn-sm ${styles.loadMoreBtn}`}
                                onClick={() =>
                                  dispatch(loadMoreInvoiceItems(inv.id))
                                }
                              >
                                Load More ({items.length - visibleItems.length}{' '}
                                remaining)
                              </button>
                            )}
                          </>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      )}
    </div>
  )
}
