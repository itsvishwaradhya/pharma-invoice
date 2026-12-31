import { Calendar, ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { MONTHS } from '../constants/claim'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { selectFormValidation } from '../store/selectors'
import { setPeriodFrom, setPeriodTo } from '../store/slices/claimFormSlice'
import { fmtDisplayDate, todayStr } from '../utils/format'
import styles from './DatePicker.module.css'

interface SingleDatePopoverProps {
  id: string
  value: string
  placeholder: string
  rangeFrom: string
  rangeTo: string
  align: 'left' | 'right'
  invalid: boolean
  isOpen: boolean
  onToggle: () => void
  onSelect: (iso: string) => void
}

function SingleDatePopover({
  id,
  value,
  placeholder,
  rangeFrom,
  rangeTo,
  align,
  invalid,
  isOpen,
  onToggle,
  onSelect,
}: SingleDatePopoverProps) {
  const now = new Date()
  const [viewYear, setViewYear] = useState(now.getFullYear())
  const [viewMonth, setViewMonth] = useState(now.getMonth())

  const handleToggle = () => {
    if (!isOpen && value) {
      const [y, m] = value.split('-').map(Number)
      setViewYear(y)
      setViewMonth(m - 1)
    }
    onToggle()
  }

  const today = todayStr()
  const firstDay = new Date(viewYear, viewMonth, 1).getDay()
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate()

  const navigate = (dir: number) => {
    let nextMonth = viewMonth + dir
    let nextYear = viewYear
    if (nextMonth < 0) {
      nextMonth = 11
      nextYear--
    } else if (nextMonth > 11) {
      nextMonth = 0
      nextYear++
    }
    setViewMonth(nextMonth)
    setViewYear(nextYear)
  }

  return (
    <div className={styles.pickerWrap}>
      <button
        type="button"
        id={id}
        className={`ui-input ${styles.trigger} ${invalid ? 'invalid' : ''}`}
        onClick={handleToggle}
      >
        <Calendar size={16} className={styles.calIcon} />
        <span
          className={`${styles.triggerText} ${!value ? styles.placeholder : ''}`}
        >
          {value ? fmtDisplayDate(value) : placeholder}
        </span>
      </button>

      {isOpen && (
        <div
          className={`${styles.popover} ${align === 'right' ? styles.alignRight : styles.alignLeft}`}
        >
          <div className={styles.calHeader}>
            <button
              type="button"
              aria-label="Previous month"
              className={styles.navBtn}
              onClick={() => navigate(-1)}
            >
              <ChevronLeft size={16} />
            </button>
            <span className={styles.monthLabel}>
              {MONTHS[viewMonth]} {viewYear}
            </span>
            <button
              type="button"
              aria-label="Next month"
              className={styles.navBtn}
              onClick={() => navigate(1)}
            >
              <ChevronRight size={16} />
            </button>
          </div>

          <div className={styles.weekdays}>
            <span>Su</span>
            <span>Mo</span>
            <span>Tu</span>
            <span>We</span>
            <span>Th</span>
            <span>Fr</span>
            <span>Sa</span>
          </div>

          <div className={styles.daysGrid}>
            {Array.from({ length: firstDay }).map((_, idx) => (
              <div key={`empty-${idx}`} />
            ))}
            {Array.from({ length: daysInMonth }).map((_, idx) => {
              const day = idx + 1
              const iso = `${viewYear}-${String(viewMonth + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`
              const isFuture = iso > today
              const isSelected = iso === value
              const isToday = iso === today
              const inRange =
                Boolean(rangeFrom && rangeTo) && iso > rangeFrom && iso < rangeTo

              const cls = [
                styles.dayBtn,
                isFuture ? styles.dayFuture : '',
                isSelected ? styles.daySelected : '',
                !isSelected && inRange ? styles.dayInRange : '',
                !isSelected && !inRange && isToday ? styles.dayToday : '',
              ]
                .filter(Boolean)
                .join(' ')

              return (
                <button
                  key={iso}
                  type="button"
                  disabled={isFuture}
                  className={cls}
                  onClick={() => onSelect(iso)}
                >
                  {day}
                </button>
              )
            })}
          </div>

          <div className={styles.calFooter}>
            <button
              type="button"
              className={`ui-btn ui-btn-ghost ${styles.clearBtn}`}
              onClick={() => onSelect('')}
            >
              Clear
            </button>
            <button
              type="button"
              className={`ui-btn ui-btn-outline ${styles.todayBtn}`}
              onClick={() => onSelect(today)}
            >
              Today
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export function ClaimPeriodPicker() {
  const periodFrom = useAppSelector((s) => s.claimForm.periodFrom)
  const periodTo = useAppSelector((s) => s.claimForm.periodTo)
  const validationAttempted = useAppSelector(
    (s) => s.claimForm.validationAttempted,
  )
  const { periodError } = useAppSelector(selectFormValidation)
  const dispatch = useAppDispatch()

  const [openWhich, setOpenWhich] = useState<'from' | 'to' | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const showError = validationAttempted && Boolean(periodError)

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setOpenWhich(null)
      }
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpenWhich(null)
    }
    document.addEventListener('click', onDocClick)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('click', onDocClick)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [])

  return (
    <div className={styles.field} ref={containerRef}>
      <label className={styles.label}>
        Claim Period <span className={styles.required}>*</span>
      </label>
      <div className={styles.row}>
        <SingleDatePopover
          id="periodFromTrigger"
          value={periodFrom}
          placeholder="Pick start date"
          rangeFrom={periodFrom}
          rangeTo={periodTo}
          align="left"
          invalid={showError}
          isOpen={openWhich === 'from'}
          onToggle={() =>
            setOpenWhich((prev) => (prev === 'from' ? null : 'from'))
          }
          onSelect={(iso) => {
            dispatch(setPeriodFrom(iso))
            setOpenWhich(null)
          }}
        />
        <span className={styles.separator}>to</span>
        <SingleDatePopover
          id="periodToTrigger"
          value={periodTo}
          placeholder="Pick end date"
          rangeFrom={periodFrom}
          rangeTo={periodTo}
          align="right"
          invalid={showError}
          isOpen={openWhich === 'to'}
          onToggle={() => setOpenWhich((prev) => (prev === 'to' ? null : 'to'))}
          onSelect={(iso) => {
            dispatch(setPeriodTo(iso))
            setOpenWhich(null)
          }}
        />
      </div>
      <p className={styles.error}>{showError ? periodError : ''}</p>
    </div>
  )
}
