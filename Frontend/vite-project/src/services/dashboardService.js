import api from './api'

export const dashboardService = {
  getStats() {
    return api.get('/dashboard/stats').then((res) => res.data)
  },
  getAnalytics() {
    return api.get('/dashboard/analytics').then((res) => res.data)
  },
}
