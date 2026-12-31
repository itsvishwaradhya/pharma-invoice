import { createSlice, type PayloadAction } from '@reduxjs/toolkit'
import type {
  ModalState,
  ToastMessage,
  ValidationErrorItem,
} from '../../types/claim'

export interface ErrorBannerState {
  title: string
  errors: ValidationErrorItem[]
}

interface UiState {
  errorBanner: ErrorBannerState | null
  toasts: ToastMessage[]
  nextToastId: number
  modal: ModalState
}

const initialState: UiState = {
  errorBanner: null,
  toasts: [],
  nextToastId: 1,
  modal: null,
}

const uiSlice = createSlice({
  name: 'ui',
  initialState,
  reducers: {
    showErrorBanner(
      state,
      action: PayloadAction<{ title: string; errors?: ValidationErrorItem[] }>,
    ) {
      state.errorBanner = {
        title: action.payload.title,
        errors: action.payload.errors ?? [],
      }
    },
    clearErrorBanner(state) {
      state.errorBanner = null
    },
    addToast(
      state,
      action: PayloadAction<{
        message: string
        type?: ToastMessage['type']
      }>,
    ) {
      state.toasts.push({
        id: state.nextToastId++,
        message: action.payload.message,
        type: action.payload.type ?? 'default',
      })
    },
    removeToast(state, action: PayloadAction<number>) {
      state.toasts = state.toasts.filter((t) => t.id !== action.payload)
    },
    openModal(state, action: PayloadAction<Exclude<ModalState, null>>) {
      state.modal = action.payload
    },
    closeModal(state) {
      state.modal = null
    },
  },
})

export const {
  showErrorBanner,
  clearErrorBanner,
  addToast,
  removeToast,
  openModal,
  closeModal,
} = uiSlice.actions

export default uiSlice.reducer
