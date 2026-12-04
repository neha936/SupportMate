import api from './api'

export const customerService = {
  list({ skip = 0, limit = 20 } = {}) {
    return api
      .get('/customers', { params: { skip, limit } })
      .then((res) => res.data)
  },

  listAll(limit = 100) {
    return api
      .get('/customers', { params: { skip: 0, limit } })
      .then((res) => res.data)
  },

  get(id) {
    return api.get(`/customers/${id}`).then((res) => res.data)
  },
}
