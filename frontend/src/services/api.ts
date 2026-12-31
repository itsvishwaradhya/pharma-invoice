import type {
  Hospital,
  LineItem,
  ParseAmountResponse,
  SavedClaim,
  ValidationErrorItem,
} from '../types/claim'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(
  /\/+$/,
  '',
)

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  const normalized = path.startsWith('/') ? path : `/${path}`
  return `${API_BASE_URL}${normalized}`
}

export class ApiError extends Error {
  status?: number
  code?: string
  errors: ValidationErrorItem[]

  constructor(
    message: string,
    options?: {
      status?: number
      code?: string
      errors?: ValidationErrorItem[]
    },
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = options?.status
    this.code = options?.code
    this.errors = options?.errors ?? []
  }
}

export async function apiFetch<T>(
  url: string,
  options?: RequestInit,
): Promise<T> {
  let res: Response
  try {
    res = await fetch(apiUrl(url), options)
  } catch {
    throw new ApiError(
      'Unable to reach the Python backend. Check that it is running.',
      { code: 'NETWORK_ERROR' },
    )
  }

  let data: {
    error?: string
    code?: string
    errors?: ValidationErrorItem[]
  } | null = null

  try {
    data = await res.json()
  } catch {
    if (!res.ok) {
      throw new ApiError(`Server returned HTTP ${res.status}.`, {
        status: res.status,
      })
    }
  }

  if (!res.ok) {
    throw new ApiError(
      data?.error || `Request failed (HTTP ${res.status}).`,
      {
        status: res.status,
        code: data?.code,
        errors: data?.errors ?? [],
      },
    )
  }

  return data as T
}

export function checkHealth(): Promise<{ status: string }> {
  return apiFetch<{ status: string }>('/api/health')
}

export function fetchHospitals(): Promise<{ hospitals: Hospital[] }> {
  return apiFetch<{ hospitals: Hospital[] }>('/api/hospitals')
}

export function parseInvoiceAmount(
  fileName: string,
  contentBase64: string,
): Promise<ParseAmountResponse> {
  return apiFetch<ParseAmountResponse>('/api/parse-amount', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      file_name: fileName,
      content_base64: contentBase64,
    }),
  })
}

export function fetchClaims(): Promise<{ claims: SavedClaim[] }> {
  return apiFetch<{ claims: SavedClaim[] }>('/api/claims')
}

export interface CreateClaimPayload {
  hospital_id: string
  period_from: string
  period_to: string
  invoices: Array<{
    name: string
    size: number
    amount: number
    items: LineItem[]
    printed_grand_total: number | null
    calculation_source: string
    invoice_number: string | null
    invoice_date: string | null
    vendor_name: string | null
    content_base64: string | null
  }>
  item_claim_adjustments: Array<{
    description: string
    mrp: number
    discount: number
  }>
}

export function createClaim(
  payload: CreateClaimPayload,
): Promise<{ claim: SavedClaim }> {
  return apiFetch<{ claim: SavedClaim }>('/api/claims', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteClaim(claimId: number): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/claims/${claimId}`, {
    method: 'DELETE',
  })
}
