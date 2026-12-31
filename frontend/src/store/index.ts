import { configureStore } from '@reduxjs/toolkit'
import claimFormReducer from './slices/claimFormSlice'
import claimsReducer from './slices/claimsSlice'
import uiReducer from './slices/uiSlice'

export const store = configureStore({
  reducer: {
    claimForm: claimFormReducer,
    claims: claimsReducer,
    ui: uiReducer,
  },
})

export type RootState = ReturnType<typeof store.getState>
export type AppDispatch = typeof store.dispatch
