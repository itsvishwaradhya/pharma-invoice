import { Hospital } from 'lucide-react'
import { useAppSelector } from '../store/hooks'
import { selectTotalClaimValue } from '../store/selectors'
import { fmt2 } from '../utils/format'
import styles from './Header.module.css'

export function Header() {
  const count = useAppSelector((s) => s.claimForm.invoices.length)
  const totalClaimValue = useAppSelector(selectTotalClaimValue)

  return (
    <header className={styles.header}>
      <div className={styles.brand}>
        <div className={styles.logoBox}>
          <Hospital size={20} />
        </div>
        <div>
          <h1 className={styles.title}>Hospital Invoice Claim</h1>
        </div>
      </div>
      <div className={styles.badges}>
        <span className={`ui-badge tabular-nums ${styles.countBadge}`}>
          Invoices: <strong>{count}</strong>
        </span>
        <span className={`ui-badge tabular-nums ${styles.totalBadge}`}>
          Total Claim Amount: <strong>{fmt2(totalClaimValue)}</strong>
        </span>
      </div>
    </header>
  )
}
