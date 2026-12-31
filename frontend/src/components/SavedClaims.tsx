import { RefreshCw, Trash2 } from 'lucide-react'
import { apiUrl } from '../services/api'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { loadSavedClaims, removeSavedClaim } from '../store/slices/claimsSlice'
import { openModal } from '../store/slices/uiSlice'
import { fmt2 } from '../utils/format'
import styles from './SavedClaims.module.css'

export function SavedClaims() {
  const online = useAppSelector((s) => s.claims.online)
  const claims = useAppSelector((s) => s.claims.items)
  const dispatch = useAppDispatch()

  if (!online) return null

  return (
    <section className={`ui-card ${styles.section}`}>
      <div className={styles.headerRow}>
        <div>
          <h2 className={styles.title}>Saved Claims</h2>
        </div>
        <button
          type="button"
          className="ui-btn ui-btn-outline ui-btn-sm"
          onClick={() => dispatch(loadSavedClaims())}
        >
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      <div className={styles.tableWrap}>
        {claims.length === 0 ? (
          <div className={styles.empty}>No saved claims</div>
        ) : (
          <table className={styles.table}>
            <thead className={styles.thead}>
              <tr>
                <th className="ui-th">Claim #</th>
                <th className="ui-th">Hospital</th>
                <th className="ui-th">Claim Period</th>
                <th className="ui-th">Invoices</th>
                <th className="ui-th text-right">Total Claim Amount</th>
                <th className="ui-th text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {claims.map((c) => (
                <tr key={c.id} className={styles.row}>
                  <td className="ui-td font-medium">#{c.id}</td>
                  <td className="ui-td">{c.hospital_name}</td>
                  <td className="ui-td text-muted">
                    {c.period_from} to {c.period_to}
                  </td>
                  <td className="ui-td">{c.invoice_count}</td>
                  <td className="ui-td text-right font-semibold tabular-nums">
                    {fmt2(c.total_amount)}
                  </td>
                  <td className="ui-td text-right whitespace-nowrap">
                    <button
                      type="button"
                      className={`ui-btn ui-btn-outline ui-btn-sm ${styles.actionBtn}`}
                      onClick={() =>
                        dispatch(
                          openModal({
                            kind: 'summary',
                            title: `Claim #${c.id}`,
                            claim: c,
                          }),
                        )
                      }
                    >
                      View
                    </button>
                    <a
                      className={`ui-btn ui-btn-outline ui-btn-sm ${styles.actionBtn}`}
                      href={apiUrl(`/api/claims/${c.id}/export`)}
                    >
                      CSV
                    </a>
                    <button
                      type="button"
                      className={`ui-btn ui-btn-destructive-ghost ui-btn-sm ${styles.delBtn}`}
                      title="Delete claim"
                      onClick={() => {
                        if (c.id !== null) {
                          dispatch(removeSavedClaim(c.id))
                        }
                      }}
                    >
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}
