import { createAsyncThunk, createSlice, type PayloadAction } from '@reduxjs/toolkit'
import {
  ALLOWED_EXTENSIONS,
  ITEM_PAGE_SIZE,
  MAX_FILE_SIZE,
  MAX_INVOICES,
} from '../../constants/claim'
import { ApiError, createClaim, parseInvoiceAmount } from '../../services/api'
import type {
  GridSubtab,
  InvoiceItem,
  ParseAmountResponse,
  SavedClaim,
  ValidationErrorItem,
} from '../../types/claim'
import {
  computeAggregatedItems,
  computeTotalClaimValue,
  resolveItemDiscount,
  resolveItemMrp,
  validateClaimForm,
  validateRowAmount,
} from '../../utils/calculations'
import {
  clearRegisteredFiles,
  getRegisteredFile,
  registerFile,
  unregisterFile,
} from '../../utils/fileRegistry'
import { extOf, fmt2, hospitalNameOf, toBase64 } from '../../utils/format'
import type { RootState } from '../index'
import { loadSavedClaims } from './claimsSlice'
import { addToast, clearErrorBanner, openModal, showErrorBanner } from './uiSlice'

interface ClaimFormState {
  hospitalId: string
  periodFrom: string
  periodTo: string
  validationAttempted: boolean
  invoices: InvoiceItem[]
  nextId: number
  expandedIds: number[]
  itemLimits: Record<number, number>
  subtab: GridSubtab
  aggLimit: number
  itemPrices: Record<string, number>
  itemDiscounts: Record<string, number>
  submitting: boolean
}

const initialState: ClaimFormState = {
  hospitalId: '',
  periodFrom: '',
  periodTo: '',
  validationAttempted: false,
  invoices: [],
  nextId: 1,
  expandedIds: [],
  itemLimits: {},
  subtab: 'invoices',
  aggLimit: ITEM_PAGE_SIZE,
  itemPrices: {},
  itemDiscounts: {},
  submitting: false,
}

async function runExtractionForFile(
  file: File,
  online: boolean,
): Promise<ParseAmountResponse> {
  if (!online) {
    return { amount: 0, source: 'none' }
  }
  try {
    const contentBase64 = await toBase64(file)
    return await parseInvoiceAmount(file.name, contentBase64)
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Extraction failed'
    return { amount: 0, source: 'error', error: message }
  }
}

export const addAndExtractFiles = createAsyncThunk<
  void,
  File[],
  { state: RootState }
>('claimForm/addAndExtractFiles', async (files, { dispatch, getState }) => {
  const existing = getState().claimForm.invoices
  let nextId = getState().claimForm.nextId
  const toAdd: InvoiceItem[] = []
  const filePairs: Array<{ item: InvoiceItem; file: File }> = []

  for (const file of files) {
    if (existing.length + toAdd.length >= MAX_INVOICES) {
      dispatch(
        addToast({
          message: `Max ${MAX_INVOICES} invoices per claim.`,
          type: 'error',
        }),
      )
      continue
    }
    const ext = extOf(file.name)
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      dispatch(
        addToast({ message: `Unsupported: ${file.name}`, type: 'error' }),
      )
      continue
    }
    if (file.size === 0) {
      dispatch(addToast({ message: `Empty file: ${file.name}`, type: 'error' }))
      continue
    }
    if (file.size > MAX_FILE_SIZE) {
      dispatch(
        addToast({
          message: `Too large (>10MB): ${file.name}`,
          type: 'error',
        }),
      )
      continue
    }
    const isDuplicate = [...existing, ...toAdd].some(
      (i) =>
        i.name.toLowerCase() === file.name.toLowerCase() &&
        i.size === file.size,
    )
    if (isDuplicate) {
      dispatch(
        addToast({
          message: `Duplicate skipped: ${file.name}`,
          type: 'error',
        }),
      )
      continue
    }

    const id = nextId++
    registerFile(id, file)
    const item: InvoiceItem = {
      id,
      name: file.name,
      size: file.size,
      ext,
      amount: 0,
      items: [],
      status: 'extracting',
      errorMsg: '',
      incompleteItemCount: 0,
      printed_grand_total: null,
      calculation_source: 'none',
      invoice_number: null,
      invoice_date: null,
      vendor_name: null,
      hasFile: true,
    }
    toAdd.push(item)
    filePairs.push({ item, file })
  }

  if (toAdd.length === 0) return

  dispatch(clearErrorBanner())
  dispatch(claimFormSlice.actions.appendInvoices({ items: toAdd, nextId }))

  let extractedCount = 0
  const failures: ValidationErrorItem[] = []

  // Extract sequentially to avoid bursting Gemini rate/concurrency limits.
  for (const { item, file } of filePairs) {
    dispatch(claimFormSlice.actions.markInvoiceExtracting(item.id))
    const online = getState().claims.online
    const parsed = await runExtractionForFile(file, online)

    if (parsed.source === 'error') {
      const errorMsg = parsed.error || 'Extraction failed'
      dispatch(
        claimFormSlice.actions.applyInvoiceExtractionError({
          id: item.id,
          errorMsg,
        }),
      )
      failures.push({ message: `${item.name}: ${errorMsg}` })
      continue
    }

    dispatch(
      claimFormSlice.actions.applyInvoiceExtractionResult({
        id: item.id,
        parsed,
      }),
    )

    const incompleteCount = parsed.incomplete_item_count ?? 0
    if (incompleteCount > 0) {
      failures.push({
        message: `${item.name}: ${incompleteCount} item(s) missing qty/list_price — click Retry`,
      })
    } else if (parsed.amount > 0) {
      extractedCount++
    }
  }

  if (failures.length > 0) {
    dispatch(
      showErrorBanner({
        title: `Extraction failed for ${failures.length} of ${toAdd.length} file(s). Click Retry on failed rows.`,
        errors: failures,
      }),
    )
  }

  if (extractedCount > 0) {
    dispatch(
      addToast({
        message: `Extracted amount from ${extractedCount}/${toAdd.length} file(s).`,
        type: 'success',
      }),
    )
  } else if (failures.length === 0) {
    dispatch(
      addToast({
        message: `Added ${toAdd.length} file(s). No amounts found.`,
      }),
    )
  }
})

export const retryInvoiceExtraction = createAsyncThunk<
  void,
  number,
  { state: RootState }
>('claimForm/retryInvoiceExtraction', async (invoiceId, { dispatch, getState }) => {
  const invoice = getState().claimForm.invoices.find((i) => i.id === invoiceId)
  const file = getRegisteredFile(invoiceId)
  if (!invoice || !file) return

  dispatch(claimFormSlice.actions.markInvoiceExtracting(invoiceId))
  const parsed = await runExtractionForFile(file, getState().claims.online)

  if (parsed.source === 'error') {
    const errorMsg = parsed.error || 'Extraction failed'
    dispatch(
      claimFormSlice.actions.applyInvoiceExtractionError({
        id: invoiceId,
        errorMsg,
      }),
    )
    dispatch(
      showErrorBanner({
        title: 'Extraction failed',
        errors: [{ message: `${invoice.name}: ${errorMsg}` }],
      }),
    )
    return
  }

  dispatch(
    claimFormSlice.actions.applyInvoiceExtractionResult({
      id: invoiceId,
      parsed,
    }),
  )

  const incompleteCount = parsed.incomplete_item_count ?? 0
  if (incompleteCount > 0) {
    dispatch(
      showErrorBanner({
        title: 'Extraction failed',
        errors: [
          {
            message: `${invoice.name}: ${incompleteCount} item(s) missing qty/list_price — click Retry`,
          },
        ],
      }),
    )
    return
  }

  dispatch(clearErrorBanner())
  dispatch(
    addToast({
      message: `Extracted ${fmt2(parsed.amount)} from ${invoice.name}.`,
      type: 'success',
    }),
  )
})

export const submitClaim = createAsyncThunk<
  void,
  void,
  { state: RootState }
>('claimForm/submitClaim', async (_, { dispatch, getState, rejectWithValue }) => {
  dispatch(claimFormSlice.actions.setValidationAttempted(true))

  const state = getState()
  const { hospitalId, periodFrom, periodTo, invoices, itemPrices, itemDiscounts } =
    state.claimForm
  const { online } = state.claims

  const validation = validateClaimForm(hospitalId, periodFrom, periodTo)
  if (!validation.valid) {
    const msg =
      validation.hospitalError ||
      validation.periodError ||
      'Please fix required fields.'
    dispatch(addToast({ message: msg, type: 'error' }))
    return rejectWithValue(msg)
  }

  if (invoices.length === 0) {
    dispatch(addToast({ message: 'Add at least one invoice.', type: 'error' }))
    return rejectWithValue('No invoices')
  }

  const incompleteRow = invoices.find((i) => i.incompleteItemCount > 0)
  if (incompleteRow) {
    dispatch(
      addToast({
        message: `'${incompleteRow.name}' has missing qty/price. Click Retry first.`,
        type: 'error',
      }),
    )
    return rejectWithValue('Incomplete row')
  }

  const failedRow = invoices.find((i) => i.status === 'error')
  if (failedRow) {
    dispatch(
      addToast({
        message: `'${failedRow.name}' failed extraction. Click Retry first.`,
        type: 'error',
      }),
    )
    return rejectWithValue('Failed row')
  }

  const invalidRow = invoices.find((i) => validateRowAmount(i.amount))
  if (invalidRow) {
    dispatch(
      addToast({
        message: `Fix amount for ${invalidRow.name}: ${validateRowAmount(invalidRow.amount)}`,
        type: 'error',
      }),
    )
    return rejectWithValue('Invalid amount')
  }

  const totalInvoiceAmt = invoices.reduce((s, i) => s + (i.amount || 0), 0)
  if (totalInvoiceAmt <= 0) {
    dispatch(
      addToast({ message: 'Total must be greater than 0.', type: 'error' }),
    )
    return rejectWithValue('Zero total')
  }

  const aggItems = computeAggregatedItems(invoices)
  const itemClaimAdjustments = aggItems.map((item) => ({
    description: item.description,
    mrp: resolveItemMrp(item, itemPrices),
    discount: resolveItemDiscount(item, itemDiscounts),
  }))
  const totalClaimValue = computeTotalClaimValue(
    aggItems,
    itemPrices,
    itemDiscounts,
  )
  const submitTotal = aggItems.length > 0 ? totalClaimValue : totalInvoiceAmt

  if (!online) {
    let run = 0
    const previewClaim: SavedClaim = {
      id: null,
      hospital_name: hospitalNameOf(hospitalId, state.claims.hospitals),
      period_from: periodFrom,
      period_to: periodTo,
      total_amount: submitTotal,
      invoices: invoices.map((i, idx) => {
        run += i.amount || 0
        return {
          sort_order: idx + 1,
          file_name: i.name,
          amount: i.amount || 0,
          cumulative_sum: run,
        }
      }),
    }
    dispatch(
      openModal({
        kind: 'summary',
        title: 'Claim Summary',
        claim: previewClaim,
      }),
    )
    return
  }

  dispatch(clearErrorBanner())

  try {
    const payloadInvoices = await Promise.all(
      invoices.map(async (inv) => {
        const file = getRegisteredFile(inv.id)
        return {
          name: inv.name,
          size: inv.size || 0,
          amount: inv.amount || 0,
          items: inv.items || [],
          printed_grand_total: inv.printed_grand_total ?? null,
          calculation_source: inv.calculation_source || 'line_items',
          invoice_number: inv.invoice_number || null,
          invoice_date: inv.invoice_date || null,
          vendor_name: inv.vendor_name || null,
          content_base64: file ? await toBase64(file) : null,
        }
      }),
    )

    const data = await createClaim({
      hospital_id: hospitalId,
      period_from: periodFrom,
      period_to: periodTo,
      invoices: payloadInvoices,
      item_claim_adjustments: itemClaimAdjustments,
    })

    dispatch(
      addToast({ message: `Claim #${data.claim.id} saved.`, type: 'success' }),
    )
    dispatch(
      openModal({
        kind: 'summary',
        title: `Claim #${data.claim.id} Saved`,
        claim: data.claim,
      }),
    )
    await dispatch(loadSavedClaims())
  } catch (err) {
    const apiErr = err as ApiError
    dispatch(
      showErrorBanner({
        title: apiErr.message || 'Failed to save claim.',
        errors: apiErr.errors ?? [],
      }),
    )
    dispatch(
      addToast({
        message: apiErr.message || 'Failed to save claim.',
        type: 'error',
      }),
    )
    return rejectWithValue(apiErr.message)
  }
})

const claimFormSlice = createSlice({
  name: 'claimForm',
  initialState,
  reducers: {
    setHospitalId(state, action: PayloadAction<string>) {
      state.hospitalId = action.payload
      state.validationAttempted = true
    },
    setPeriodFrom(state, action: PayloadAction<string>) {
      state.periodFrom = action.payload
      state.validationAttempted = true
    },
    setPeriodTo(state, action: PayloadAction<string>) {
      state.periodTo = action.payload
      state.validationAttempted = true
    },
    setValidationAttempted(state, action: PayloadAction<boolean>) {
      state.validationAttempted = action.payload
    },
    appendInvoices(
      state,
      action: PayloadAction<{ items: InvoiceItem[]; nextId: number }>,
    ) {
      state.invoices.push(...action.payload.items)
      state.nextId = action.payload.nextId
    },
    markInvoiceExtracting(state, action: PayloadAction<number>) {
      const inv = state.invoices.find((i) => i.id === action.payload)
      if (!inv) return
      inv.status = 'extracting'
      inv.errorMsg = ''
      inv.incompleteItemCount = 0
    },
    applyInvoiceExtractionError(
      state,
      action: PayloadAction<{ id: number; errorMsg: string }>,
    ) {
      const inv = state.invoices.find((i) => i.id === action.payload.id)
      if (!inv) return
      inv.status = 'error'
      inv.errorMsg = action.payload.errorMsg
    },
    applyInvoiceExtractionResult(
      state,
      action: PayloadAction<{ id: number; parsed: ParseAmountResponse }>,
    ) {
      const inv = state.invoices.find((i) => i.id === action.payload.id)
      if (!inv) return
      const { parsed } = action.payload
      inv.status = 'done'
      inv.incompleteItemCount = parsed.incomplete_item_count ?? 0
      inv.printed_grand_total = parsed.printed_grand_total ?? null
      inv.calculation_source = parsed.calculation_source || 'none'
      inv.invoice_number = parsed.invoice_number || null
      inv.invoice_date = parsed.invoice_date || null
      inv.vendor_name = parsed.vendor_name || null
      if (parsed.amount > 0) inv.amount = parsed.amount
      if (Array.isArray(parsed.items)) inv.items = parsed.items
    },
    removeInvoice(state, action: PayloadAction<number>) {
      const id = action.payload
      unregisterFile(id)
      state.invoices = state.invoices.filter((i) => i.id !== id)
      state.expandedIds = state.expandedIds.filter((eid) => eid !== id)
      delete state.itemLimits[id]
    },
    clearAllInvoices(state) {
      clearRegisteredFiles()
      state.invoices = []
      state.expandedIds = []
      state.itemLimits = {}
      state.itemPrices = {}
      state.itemDiscounts = {}
      state.aggLimit = ITEM_PAGE_SIZE
    },
    toggleExpandedInvoice(state, action: PayloadAction<number>) {
      const id = action.payload
      const idx = state.expandedIds.indexOf(id)
      if (idx >= 0) {
        state.expandedIds.splice(idx, 1)
      } else {
        state.expandedIds.push(id)
      }
    },
    loadMoreInvoiceItems(state, action: PayloadAction<number>) {
      const id = action.payload
      state.itemLimits[id] =
        (state.itemLimits[id] ?? ITEM_PAGE_SIZE) + ITEM_PAGE_SIZE
    },
    setSubtab(state, action: PayloadAction<GridSubtab>) {
      state.subtab = action.payload
    },
    loadMoreAggItems(state) {
      state.aggLimit += ITEM_PAGE_SIZE
    },
    setItemPrice(
      state,
      action: PayloadAction<{ description: string; value: number }>,
    ) {
      state.itemPrices[action.payload.description] = action.payload.value
    },
    setItemDiscount(
      state,
      action: PayloadAction<{ description: string; value: number }>,
    ) {
      state.itemDiscounts[action.payload.description] = action.payload.value
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(submitClaim.pending, (state) => {
        state.submitting = true
      })
      .addCase(submitClaim.fulfilled, (state) => {
        state.submitting = false
      })
      .addCase(submitClaim.rejected, (state) => {
        state.submitting = false
      })
  },
})

export const {
  setHospitalId,
  setPeriodFrom,
  setPeriodTo,
  setValidationAttempted,
  removeInvoice,
  clearAllInvoices,
  toggleExpandedInvoice,
  loadMoreInvoiceItems,
  setSubtab,
  loadMoreAggItems,
  setItemPrice,
  setItemDiscount,
} = claimFormSlice.actions

export default claimFormSlice.reducer
