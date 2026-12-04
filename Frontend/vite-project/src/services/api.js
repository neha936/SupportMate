import axios from 'axios'

function resolveBaseUrl() {
  const raw = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')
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
