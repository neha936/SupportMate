import api from './api'

export const gmailService = {
  getAuthUrl() {
    return api.get('/gmail/auth-url').then((res) => res.data)
  },

  getStatus() {
    return api.get('/gmail/status').then((res) => res.data)
  },

  disconnect() {
    return api.post('/gmail/disconnect').then((res) => res.data)
  },

  sync(payload = {}) {
    return api
      .post('/gmail/sync', payload, { timeout: 180000 })
      .then((res) => res.data)
  },

  getSyncHistory(limit = 20) {
    return api
      .get('/gmail/sync-history', { params: { limit } })
      .then((res) => res.data)
  },
}
