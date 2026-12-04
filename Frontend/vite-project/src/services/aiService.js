import api from './api'

export async function generateDraft(ticketId) {
  // Draft generation runs multiple LLM calls; allow extra time on cold starts
  const { data } = await api.post(`/ai/tickets/${ticketId}/draft`, null, {
    timeout: 180000,
  })
  return data
}

export async function listDrafts(ticketId) {
  const { data } = await api.get(`/ai/tickets/${ticketId}/drafts`)
  return data
}

export async function getDraft(draftId) {
  const { data } = await api.get(`/ai/drafts/${draftId}`)
  return data
}

export async function updateDraft(draftId, payload) {
  const { data } = await api.patch(`/ai/drafts/${draftId}`, payload)
  return data
}

export async function regenerateDraft(draftId) {
  const { data } = await api.post(`/ai/drafts/${draftId}/regenerate`, null, {
    timeout: 180000,
  })
  return data
}

export async function approveDraft(draftId) {
  const { data } = await api.post(`/ai/drafts/${draftId}/approve`)
  return data
}

export async function rejectDraft(draftId, reason = null) {
  const { data } = await api.post(`/ai/drafts/${draftId}/reject`, { reason })
  return data
}

export async function sendDraft(draftId) {
  const { data } = await api.post(`/ai/drafts/${draftId}/send`)
  return data
}

export async function listReviewQueue() {
  const { data } = await api.get('/ai/review-queue')
  return data
}

export async function listNotifications(limit = 50) {
  const { data } = await api.get('/ai/notifications', { params: { limit } })
  return data
}

export async function getAutoReply() {
  const { data } = await api.get('/ai/auto-reply')
  return data
}

export async function setAutoReply(enabled) {
  const { data } = await api.put('/ai/auto-reply', { enabled })
  return data
}
