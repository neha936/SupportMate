import api from './api'

export async function uploadDocument(file) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post('/knowledge/documents', formData, {
    headers: { 'Content-Type': undefined },
  })
  return data
}

export async function listDocuments() {
  const { data } = await api.get('/knowledge/documents')
  return data
}

export async function getDocument(documentId) {
  const { data } = await api.get(`/knowledge/documents/${documentId}`)
  return data
}

export async function deleteDocument(documentId) {
  await api.delete(`/knowledge/documents/${documentId}`)
}

export async function reprocessDocument(documentId) {
  const { data } = await api.post(`/knowledge/documents/${documentId}/reprocess`)
  return data
}

export async function retrieveKnowledge(query, topK = null, documentId = null) {
  const { data } = await api.post('/knowledge/retrieve', {
    question: query,
    top_k: topK,
    document_id: documentId,
  })
  return data
}
