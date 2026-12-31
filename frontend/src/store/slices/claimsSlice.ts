import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'
import { HOSPITALS } from '../../constants/claim'
import {
  ApiError,
  checkHealth,
  deleteClaim,
  fetchClaims,
  fetchHospitals,
} from '../../services/api'
import type { Hospital, SavedClaim } from '../../types/claim'
import { addToast, showErrorBanner } from './uiSlice'

interface ClaimsState {
  online: boolean
  healthChecked: boolean
  loading: boolean
  items: SavedClaim[]
  hospitals: Hospital[]
}

const initialState: ClaimsState = {
  online: false,
  healthChecked: false,
  loading: false,
  items: [],
  hospitals: HOSPITALS,
}

export const loadSavedClaims = createAsyncThunk(
  'claims/loadSavedClaims',
  async (_, { dispatch, rejectWithValue }) => {
    try {
      const data = await fetchClaims()
      return data.claims ?? []
    } catch (err) {
      const apiErr = err as ApiError
      dispatch(
        showErrorBanner({
          title: apiErr.message || 'Failed to load saved claims.',
          errors: apiErr.errors ?? [],
        }),
      )
      return rejectWithValue(apiErr.message)
    }
  },
)

export const loadHospitals = createAsyncThunk(
  'claims/loadHospitals',
  async (_, { rejectWithValue }) => {
    try {
      const data = await fetchHospitals()
      return data.hospitals ?? []
    } catch (err) {
      return rejectWithValue((err as ApiError).message)
    }
  },
)

export const checkBackendHealth = createAsyncThunk(
  'claims/checkBackendHealth',
  async (_, { dispatch }) => {
    try {
      await checkHealth()
      await Promise.all([
        dispatch(loadHospitals()),
        dispatch(loadSavedClaims()),
      ])
      return true
    } catch {
      return false
    }
  },
)

export const removeSavedClaim = createAsyncThunk(
  'claims/removeSavedClaim',
  async (claimId: number, { dispatch, rejectWithValue }) => {
    try {
      await deleteClaim(claimId)
      dispatch(addToast({ message: `Deleted claim #${claimId}.` }))
      await dispatch(loadSavedClaims())
      return claimId
    } catch (err) {
      const apiErr = err as ApiError
      dispatch(
        showErrorBanner({
          title: apiErr.message || `Failed to delete claim #${claimId}.`,
          errors: apiErr.errors ?? [],
        }),
      )
      return rejectWithValue(apiErr.message)
    }
  },
)

const claimsSlice = createSlice({
  name: 'claims',
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(checkBackendHealth.fulfilled, (state, action) => {
        state.online = action.payload
        state.healthChecked = true
      })
      .addCase(loadHospitals.fulfilled, (state, action) => {
        if (action.payload.length > 0) {
          state.hospitals = action.payload
        }
      })
      .addCase(loadSavedClaims.pending, (state) => {
        state.loading = true
      })
      .addCase(loadSavedClaims.fulfilled, (state, action) => {
        state.loading = false
        state.items = action.payload
      })
      .addCase(loadSavedClaims.rejected, (state) => {
        state.loading = false
      })
  },
})

export default claimsSlice.reducer
