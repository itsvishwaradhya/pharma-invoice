export interface Hospital {
  id: string
  name: string
}

export interface LineItem {
  description: string
  hsn?: string
  batch?: string
  expiry?: string
  qty: number | null
  list_price: number | null
  disc?: number
  disc_pct?: number | null
  tax_pct: number
  cgst_pct?: number | null
  sgst_pct?: number | null
  taxable: number
  tax: number
  amount: number
  printed_line_amount?: number | null
  line_discrepancy?: number | null
  line_matches_printed?: boolean | null
  missing_fields?: string[]
}

export type InvoiceStatus = 'extracting' | 'done' | 'error'

export interface InvoiceItem {
  id: number
  name: string
  size: number
  ext: string
  amount: number
  items: LineItem[]
  status: InvoiceStatus
  errorMsg: string
  incompleteItemCount: number
  printed_grand_total: number | null
  calculation_source: string
  invoice_number: string | null
  invoice_date: string | null
  vendor_name: string | null
  hasFile: boolean
}

export interface ParseAmountResponse {
  file_name?: string
  amount: number
  source: string
  calculation_source?: string
  printed_grand_total?: number | null
  invoice_number?: string | null
  invoice_date?: string | null
  vendor_name?: string | null
  incomplete_item_count?: number
  items?: LineItem[]
  error?: string
}

export interface SavedInvoice {
  id?: number
  sort_order: number
  file_name: string
  stored_name?: string | null
  file_ext?: string
  file_size?: number
  amount: number
  cumulative_sum: number
  items?: LineItem[]
  calculation_source?: string
  printed_grand_total?: number | null
  discrepancy?: number | null
  invoice_number?: string | null
  invoice_date?: string | null
  vendor_name?: string | null
  url?: string | null
}

export interface SavedClaim {
  id: number | null
  hospital_id?: string
  hospital_name: string
  period_from: string
  period_to: string
  invoice_count?: number
  total_amount: number
  created_at?: string
  invoices: SavedInvoice[]
}

export interface ValidationErrorItem {
  field?: string
  message: string
}

export interface AggregatedItemData {
  description: string
  fileCount: number
  qty: number
  taxable: number
  tax: number
  amount: number
  defaultPrice: number
  defaultDiscountPct: number
}

export interface TaxSlabData {
  tax_pct: number
  count: number
  qty: number
  taxable: number
  tax: number
  amount: number
}

export interface ToastMessage {
  id: number
  message: string
  type: 'default' | 'success' | 'error'
}

export type ModalState =
  | { kind: 'summary'; title: string; claim: SavedClaim }
  | { kind: 'filePreview'; title: string; fileId: number; ext: string }
  | null

export type GridSubtab = 'invoices' | 'items'
