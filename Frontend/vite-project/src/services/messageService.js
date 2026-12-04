import api from './api'

export const messageService = {
  list(ticketId) {
    return api.get(`/tickets/${ticketId}/messages`).then((res) => res.data)
  },

  add(ticketId, payload) {
    return api
      .post(`/tickets/${ticketId}/messages`, payload)
      .then((res) => res.data)
  },

  sendReply(ticketId, body) {
    return api
      .post(`/tickets/${ticketId}/messages/send-reply`, { body })
      .then((res) => res.data)
  },
}
