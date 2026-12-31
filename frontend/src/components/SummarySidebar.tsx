import { Receipt } from 'lucide-react'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import {
  selectFormValidation,
  selectInvoicesWithRunningTotal,
  selectTotalClaimValue,
  selectTotalInvoiceAmount,
  selectTotalItemCount,
} from '../store/selectors'
import { submitClaim } from '../store/slices/claimFormSlice'
import { fmt2 } from '../utils/format'
import styles from './SummarySidebar.module.css'

export function SummarySidebar() {
  const rows = useAppSelector(selectInvoicesWithRunningTotal)
  const submitting = useAppSelector((s) => s.claimForm.submitting)
  const totalClaimValue = useAppSelector(selectTotalClaimValue)
  const totalInvoiceAmount = useAppSelector(selectTotalInvoiceAmount)
  const totalItems = useAppSelector(selectTotalItemCount)
  const validation = useAppSelector(selectFormValidation)
  const dispatch = useAppDispatch()

  const count = rows.length
  const metaText =
    totalItems > 0
      ? `${count} ${count === 1 ? 'invoice' : 'invoices'} · ${totalItems} ${totalItems === 1 ? 'item' : 'items'} · Invoices: ${fmt2(totalInvoiceAmount)}`
      : `${count} ${count === 1 ? 'invoice' : 'invoices'}`

  const stepsData = rows.map(({ inv, idx, running }) => {
    const ownAmt = inv.amount || 0
    const sharePct =
      totalInvoiceAmount > 0
        ? Math.min(100, (ownAmt / totalInvoiceAmount) * 100)
        : 0
    const itemCount = Array.isArray(inv.items) ? inv.items.length : 0
    return {
      inv,
      idx,
      ownAmt,
      running,
      sharePct,
      itemCount,
    }
  })

  const handleSubmit = () => {
    if (!validation.valid) {
      const targetId = validation.hospitalError
        ? 'hospitalTrigger'
        : 'periodFromTrigger'
      const el = document.getElementById(targetId)
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      el?.focus()
    }
    dispatch(submitClaim())
  }

  return (
    <aside className={styles.aside}>
      <h3 className={styles.title}>Total Claim Amount</h3>
      <div className={`tabular-nums ${styles.total}`}>
        {fmt2(totalClaimValue)}
      </div>
      <p className={styles.meta}>{metaText}</p>

      <div className={styles.steps}>
        {count === 0 ? (
          <div className={styles.emptySteps}>
            <Receipt size={24} className={styles.emptyIcon} />
            <span className={styles.emptyHeading}>No invoices added</span>
            <span className={styles.emptySub}>
              Summary appears here after upload
            </span>
          </div>
        ) : (
          stepsData.map(({ inv, idx, ownAmt, running: run, sharePct, itemCount }) => (
            <div key={inv.id} className={styles.stepCard}>
              <div className={`tabular-nums ${styles.stepTop}`}>
                <span className={styles.stepName}>
                  #{idx + 1} {inv.name}
                </span>
                {inv.status === 'extracting' ? (
                  <span className={styles.stepSumMuted}>…</span>
                ) : inv.status === 'error' ? (
                  <span className={styles.stepSumError}>Failed</span>
                ) : (
                  <span className={styles.stepSum}>{fmt2(ownAmt)}</span>
                )}
              </div>
              <div className={styles.barTrack}>
                <div
                  className={styles.barFill}
                  style={{ width: `${sharePct}%` }}
                />
              </div>
              <div className={`tabular-nums ${styles.stepBottom}`}>
                <span>
                  {inv.status === 'extracting'
                    ? 'Extracting…'
                    : inv.status === 'error'
                      ? 'Error'
                      : `${itemCount} ${itemCount === 1 ? 'item' : 'items'}`}
                </span>
                <span>Running: {fmt2(run)}</span>
              </div>
            </div>
          ))
        )}
      </div>

      <button
        type="button"
        disabled={submitting}
        className={`ui-btn ui-btn-primary ${styles.submitBtn}`}
        onClick={handleSubmit}
      >
        {submitting ? 'Saving...' : 'Submit Claim'}
      </button>
    </aside>
  )
}
