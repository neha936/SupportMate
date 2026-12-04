import api from './api'

export const ticketService = {
  list({ skip = 0, limit = 20, status } = {}) {
    const params = { skip, limit }
    if (status) params.status = status
    return api.get('/tickets', { params }).then((res) => res.data)
  },

  listAll(limit = 100) {
    return api
      .get('/tickets', { params: { skip: 0, limit } })
      .then((res) => res.data)
  },

  get(id) {
    return api.get(`/tickets/${id}`).then((res) => res.data)
  },

  update(id, payload) {
    return api.patch(`/tickets/${id}`, payload).then((res) => res.data)
  },

  remove(id) {
    return api.delete(`/tickets/${id}`).then((res) => res.status)
  },
}
