import { useEffect } from 'react'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { removeToast } from '../store/slices/uiSlice'
import type { ToastMessage } from '../types/claim'
import styles from './ToastContainer.module.css'

function ToastItem({ toast }: { toast: ToastMessage }) {
  const dispatch = useAppDispatch()

  useEffect(() => {
    const timer = setTimeout(() => {
      dispatch(removeToast(toast.id))
    }, 3000)
    return () => clearTimeout(timer)
  }, [dispatch, toast.id])

  const toneClass = toast.type === 'error' ? styles.error : styles.default

  return <div className={`${styles.toast} ${toneClass}`}>{toast.message}</div>
}

export function ToastContainer() {
  const toasts = useAppSelector((s) => s.ui.toasts)

  if (toasts.length === 0) return null

  return (
    <div className={styles.stack} aria-live="polite">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} />
      ))}
    </div>
  )
}
