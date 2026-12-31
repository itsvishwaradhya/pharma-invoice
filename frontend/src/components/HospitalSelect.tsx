import { Check, ChevronDown } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useAppDispatch, useAppSelector } from '../store/hooks'
import { selectFormValidation } from '../store/selectors'
import { setHospitalId } from '../store/slices/claimFormSlice'
import { hospitalNameOf } from '../utils/format'
import styles from './HospitalSelect.module.css'

export function HospitalSelect() {
  const hospitalId = useAppSelector((s) => s.claimForm.hospitalId)
  const hospitals = useAppSelector((s) => s.claims.hospitals)
  const validationAttempted = useAppSelector(
    (s) => s.claimForm.validationAttempted,
  )
  const { hospitalError } = useAppSelector(selectFormValidation)
  const dispatch = useAppDispatch()

  const [open, setOpen] = useState(false)
  const wrapRef = useRef<HTMLDivElement>(null)

  const selectedName = hospitalNameOf(hospitalId, hospitals)
  const showError = validationAttempted && Boolean(hospitalError)

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('click', onDocClick)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('click', onDocClick)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [])

  return (
    <div className={styles.field}>
      <label htmlFor="hospitalTrigger" className={styles.label}>
        Hospital <span className={styles.required}>*</span>
      </label>
      <div className={styles.selectWrap} ref={wrapRef}>
        <button
          type="button"
          id="hospitalTrigger"
          aria-haspopup="listbox"
          aria-expanded={open}
          className={`ui-input ${styles.trigger} ${showError ? 'invalid' : ''}`}
          onClick={() => setOpen((prev) => !prev)}
        >
          <span
            className={`${styles.triggerText} ${!selectedName ? styles.placeholder : ''}`}
          >
            {selectedName || 'Select a hospital...'}
          </span>
          <ChevronDown size={16} className={styles.chevron} />
        </button>
        {open && (
          <div role="listbox" className={styles.menu}>
            {hospitals.map((h) => {
              const isSelected = hospitalId === h.id
              return (
                <button
                  key={h.id}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  className={styles.option}
                  onClick={() => {
                    dispatch(setHospitalId(h.id))
                    setOpen(false)
                  }}
                >
                  {isSelected && (
                    <span className={styles.checkWrap}>
                      <Check size={16} />
                    </span>
                  )}
                  <span className={styles.optionText}>{h.name}</span>
                </button>
              )
            })}
          </div>
        )}
      </div>
      <p className={styles.error}>{showError ? hospitalError : ''}</p>
    </div>
  )
}
