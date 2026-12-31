import { Download } from 'lucide-react'
import { useEffect } from 'react'
import styles from './App.module.css'
import { ClaimPeriodPicker } from './components/DatePicker'
import { ErrorBanner } from './components/ErrorBanner'
import { Header } from './components/Header'
import { HospitalSelect } from './components/HospitalSelect'
import { InvoicesTable } from './components/InvoicesTable'
import { ItemAggregates } from './components/ItemAggregates'
import { Modal } from './components/Modal'
import { SavedClaims } from './components/SavedClaims'
import { SummarySidebar } from './components/SummarySidebar'
import { ToastContainer } from './components/ToastContainer'
import { UploadZone } from './components/UploadZone'
import { useAppDispatch, useAppSelector } from './store/hooks'
import { selectTotalInvoiceAmount } from './store/selectors'
import { clearAllInvoices, setSubtab } from './store/slices/claimFormSlice'
import { checkBackendHealth } from './store/slices/claimsSlice'
import { showErrorBanner } from './store/slices/uiSlice'
import { exportInvoicesCsv, fmt2 } from './utils/format'

function App() {
  const dispatch = useAppDispatch()
  const hospitalId = useAppSelector((s) => s.claimForm.hospitalId)
  const hospitals = useAppSelector((s) => s.claims.hospitals)
  const periodFrom = useAppSelector((s) => s.claimForm.periodFrom)
  const periodTo = useAppSelector((s) => s.claimForm.periodTo)
  const invoices = useAppSelector((s) => s.claimForm.invoices)
  const subtab = useAppSelector((s) => s.claimForm.subtab)
  const totalInvoiceAmount = useAppSelector(selectTotalInvoiceAmount)

  useEffect(() => {
    dispatch(checkBackendHealth())
  }, [dispatch])

  useEffect(() => {
    const onError = (e: ErrorEvent) => {
      dispatch(showErrorBanner({ title: e.message || 'Unexpected UI error.' }))
    }
    const onRejection = (e: PromiseRejectionEvent) => {
      const reason = e.reason as { message?: string } | undefined
      dispatch(
        showErrorBanner({
          title: reason?.message || 'Unexpected async error.',
        }),
      )
    }
    window.addEventListener('error', onError)
    window.addEventListener('unhandledrejection', onRejection)
    return () => {
      window.removeEventListener('error', onError)
      window.removeEventListener('unhandledrejection', onRejection)
    }
  }, [dispatch])

  const count = invoices.length
  const itemsTab = subtab === 'items'

  return (
    <div className={styles.container}>
      <Header />
      <ErrorBanner />

      <main className={`ui-card ${styles.mainCard}`}>
        <section className={styles.formSection}>
          <div className={styles.formGrid}>
            <HospitalSelect />
            <ClaimPeriodPicker />
          </div>
        </section>

        <section className={styles.splitSection}>
          <UploadZone />
          <SummarySidebar />
        </section>

        <section className={styles.gridSection}>
          <div className={styles.gridHeader}>
            <div className={styles.gridTitleRow}>
              <h2 className={styles.gridTitle}>Uploaded Files Grid</h2>
              <span className="ui-badge ui-badge-secondary">
                {count} {count === 1 ? 'file' : 'files'}
              </span>
            </div>
            <div className={styles.gridActions}>
              <button
                type="button"
                disabled={count === 0}
                className="ui-btn ui-btn-outline ui-btn-sm"
                onClick={() => dispatch(clearAllInvoices())}
              >
                Clear All
              </button>
              <button
                type="button"
                disabled={count === 0}
                className="ui-btn ui-btn-outline ui-btn-sm"
                onClick={() =>
                  exportInvoicesCsv(
                    hospitalId,
                    periodFrom,
                    periodTo,
                    invoices,
                    hospitals,
                  )
                }
              >
                <Download size={14} /> Export CSV
              </button>
            </div>
          </div>

          <div className={styles.subtabs} role="tablist" aria-label="Grid views">
            <button
              type="button"
              role="tab"
              aria-selected={!itemsTab}
              className={`ui-btn ui-btn-sm ${!itemsTab ? 'ui-btn-primary' : 'ui-btn-outline'}`}
              onClick={() => dispatch(setSubtab('invoices'))}
            >
              Invoices
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={itemsTab}
              className={`ui-btn ui-btn-sm ${itemsTab ? 'ui-btn-primary' : 'ui-btn-outline'}`}
              onClick={() => dispatch(setSubtab('items'))}
            >
              Item-wise Aggregates
            </button>
          </div>

          {itemsTab ? <ItemAggregates /> : <InvoicesTable />}

          {!itemsTab && count > 0 && (
            <div className={styles.formulaBar}>
              <div className="tabular-nums">
                Total:{' '}
                <strong className="font-semibold">
                  {fmt2(totalInvoiceAmount)}
                </strong>
              </div>
            </div>
          )}
        </section>
      </main>

      <SavedClaims />
      <Modal />
      <ToastContainer />
    </div>
  )
}

export default App
