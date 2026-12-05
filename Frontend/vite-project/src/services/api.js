import axios from 'axios'

function resolveBaseUrl() {
  // Production: VITE_BACKEND_URL is the backend origin (e.g. https://api.onrender.com).
  // Legacy: VITE_API_BASE_URL may be a full base URL ending in /api/v1.
  // localhost fallback is only for local dev — never in production builds.
  const envUrl =
    import.meta.env.VITE_BACKEND_URL ||
    import.meta.env.VITE_API_BASE_URL ||
    (import.meta.env.DEV ? 'http://localhost:8000' : '')
  if (!envUrl) {
    throw new Error('VITE_BACKEND_URL is not configured for this build.')
  }
  const raw = envUrl.replace(/\/+$/, '')
  // Accept either the bare origin or a full base URL ending in /api/v1
  return raw.endsWith('/api/v1') ? raw : `${raw}/api/v1`
}

const baseURL = resolveBaseUrl()

export const api = axios.create({
  baseURL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 120000,
})

export function getApiBaseUrl() {
  return baseURL
}

export function getBackendOrigin() {
  try {
    return new URL(baseURL).origin
  } catch {
    return 'http://localhost:8000'
  }
}

export function getErrorMessage(error, fallback = 'Something went wrong. Please try again.') {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item?.msg || JSON.stringify(item)).join(', ')
  }
  if (error?.response?.status === 404) return 'The requested resource was not found.'
  if (error?.response?.status >= 500) {
    return 'The server encountered an error. Please try again later.'
  }
  if (error?.request) {
    return 'Unable to reach the backend server. Make sure it is running.'
  }
  return fallback
}

export default api
