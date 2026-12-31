import { useEffect, useMemo } from 'react'
import { apiUrl } from '../services/api'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { closeModal } from '../store/slices/uiSlice'
import { getRegisteredFile } from '../utils/fileRegistry'
import { fmt2 } from '../utils/format'
import styles from './Modal.module.css'

export function Modal() {
  const modal = useAppSelector((s) => s.ui.modal)
  const dispatch = useAppDispatch()

  const previewUrl = useMemo(() => {
    if (!modal || modal.kind !== 'filePreview') return null
    const file = getRegisteredFile(modal.fileId)
    return file ? URL.createObjectURL(file) : null
  }, [modal])

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  useEffect(() => {
    if (!modal) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') dispatch(closeModal())
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [modal, dispatch])

  if (!modal) return null

  return (
    <div
      className={styles.backdrop}
      onClick={(e) => {
        if (e.target === e.currentTarget) dispatch(closeModal())
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={`ui-card ${styles.dialog}`}
      >
        <div className={styles.header}>
          <h3 className={styles.title}>{modal.title}</h3>
          <button
            type="button"
            className="ui-btn ui-btn-outline ui-btn-sm"
            onClick={() => dispatch(closeModal())}
          >
            Close
          </button>
        </div>

        <div className={styles.body}>
          {modal.kind === 'filePreview' ? (
            previewUrl ? (
              ['png', 'jpg', 'jpeg'].includes(modal.ext) ? (
                <img
                  src={previewUrl}
                  alt={modal.title}
                  className={styles.previewImg}
                />
              ) : (
                <iframe
                  src={previewUrl}
                  title={modal.title}
                  className={styles.previewFrame}
                />
              )
            ) : (
              <p className="text-muted">File preview unavailable.</p>
            )
          ) : (
            <>
              <div className={styles.metaList}>
                <div className={styles.metaRow}>
                  <span className="text-muted">Claim ID</span>
                  <strong>
                    {modal.claim.id ? `#${modal.claim.id}` : 'Local preview'}
                  </strong>
                </div>
                <div className={styles.metaRow}>
                  <span className="text-muted">Hospital</span>
                  <strong>{modal.claim.hospital_name}</strong>
                </div>
                <div className={styles.metaRow}>
                  <span className="text-muted">Claim Period</span>
                  <strong>
                    {modal.claim.period_from} to {modal.claim.period_to}
                  </strong>
                </div>
                <div className={styles.metaRowTotal}>
                  <span className="text-muted">Total Claim Amount</span>
                  <strong className="tabular-nums">
                    {fmt2(modal.claim.total_amount)}
                  </strong>
                </div>
              </div>

              <div className={styles.tableWrap}>
                <table className={styles.table}>
                  <thead className={styles.thead}>
                    <tr>
                      <th className="ui-th">#</th>
                      <th className="ui-th">Invoice</th>
                      <th className="ui-th text-right">Amount</th>
                      <th className="ui-th text-right">Running Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {modal.claim.invoices.map((inv, idx) => (
                      <tr
                        key={`${inv.file_name}-${idx}`}
                        className={styles.row}
                      >
                        <td className="ui-td">{inv.sort_order || idx + 1}</td>
                        <td className="ui-td">
                          {inv.url ? (
                            <a
                              href={apiUrl(inv.url)}
                              target="_blank"
                              rel="noreferrer"
                              className={styles.fileLink}
                            >
                              {inv.file_name}
                            </a>
                          ) : (
                            inv.file_name
                          )}
                        </td>
                        <td className="ui-td text-right tabular-nums">
                          {fmt2(inv.amount)}
                        </td>
                        <td className="ui-td text-right font-semibold tabular-nums">
                          {fmt2(inv.cumulative_sum)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {modal.claim.invoices
                .filter((i) => Array.isArray(i.items) && i.items.length > 0)
                .map((inv, idx) => (
                  <details
                    key={`detail-${inv.file_name}-${idx}`}
                    className={styles.details}
                  >
                    <summary className={styles.summary}>
                      {inv.file_name} — {inv.items?.length ?? 0} item(s)
                    </summary>
                    <div className={styles.detailsTableWrap}>
                      <table className={styles.detailsTable}>
                        <thead className={styles.thead}>
                          <tr>
                            <th className="ui-th">#</th>
                            <th className="ui-th">Item Description</th>
                            <th className="ui-th">HSN</th>
                            <th className="ui-th text-right">Qty</th>
                            <th className="ui-th text-right">Taxable</th>
                            <th className="ui-th text-right">Tax</th>
                            <th className="ui-th text-right">Amount</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(inv.items ?? []).map((it, n) => (
                            <tr key={`it-${n}`}>
                              <td className="ui-td">{n + 1}</td>
                              <td className="ui-td">{it.description}</td>
                              <td className="ui-td">{it.hsn}</td>
                              <td className="ui-td text-right tabular-nums">
                                {it.qty ?? ''}
                              </td>
                              <td className="ui-td text-right tabular-nums">
                                {fmt2(it.taxable)}
                              </td>
                              <td className="ui-td text-right tabular-nums">
                                {fmt2(it.tax)}
                              </td>
                              <td className="ui-td text-right tabular-nums">
                                {fmt2(it.amount)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                ))}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
