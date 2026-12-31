import { useAppDispatch, useAppSelector } from '../store/hooks'
import { clearErrorBanner } from '../store/slices/uiSlice'
import styles from './ErrorBanner.module.css'

export function ErrorBanner() {
  const errorBanner = useAppSelector((s) => s.ui.errorBanner)
  const dispatch = useAppDispatch()

  if (!errorBanner) return null

  return (
    <div role="alert" className={styles.banner}>
      <div>
        <strong className={styles.title}>{errorBanner.title}</strong>
        {errorBanner.errors.length > 0 && (
          <ul className={styles.list}>
            {errorBanner.errors.map((err, idx) => (
              <li key={`${err.field ?? 'err'}-${idx}`}>{err.message}</li>
            ))}
          </ul>
        )}
      </div>
      <button
        type="button"
        className={`ui-btn ui-btn-outline ui-btn-sm ${styles.dismissBtn}`}
        onClick={() => dispatch(clearErrorBanner())}
      >
        Dismiss
      </button>
    </div>
  )
}
