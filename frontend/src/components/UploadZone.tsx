import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { useAppDispatch } from '../store/hooks'
import { addAndExtractFiles } from '../store/slices/claimFormSlice'
import styles from './UploadZone.module.css'

export function UploadZone() {
  const dispatch = useAppDispatch()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return
    dispatch(addAndExtractFiles(Array.from(fileList)))
  }

  return (
    <div className={styles.zone}>
      <div className={styles.headingRow}>
        <div>
          <h2 className={styles.title}>Upload Invoice</h2>
          <p className={styles.subtitle}>PDF, PNG, JPG, CSV, XLSX, TXT</p>
        </div>
      </div>

      <div
        role="button"
        tabIndex={0}
        className={`${styles.dropzone} ${dragging ? styles.dragging : ''}`}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            inputRef.current?.click()
          }
        }}
        onDragEnter={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={(e) => {
          e.preventDefault()
          setDragging(false)
        }}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          handleFiles(e.dataTransfer.files)
        }}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.png,.jpg,.jpeg,.csv,.xlsx,.xls,.txt"
          hidden
          onChange={(e) => {
            handleFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <div className={styles.iconCircle}>
          <Upload size={16} />
        </div>
        <p className={styles.prompt}>
          <span className={styles.browse}>Browse</span> or drop files
        </p>
        <p className={styles.hint}>Max 10 MB each &bull; 50 max</p>
      </div>
    </div>
  )
}
