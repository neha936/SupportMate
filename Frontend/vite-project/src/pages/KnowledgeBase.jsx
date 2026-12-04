import { useCallback, useEffect, useRef, useState } from 'react'
import {
  BookOpen,
  FileText,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import ConfirmDialog from '../components/common/ConfirmDialog'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import Loading from '../components/common/Loading'
import { useToast } from '../components/common/Toast'
import { getErrorMessage } from '../services/api'
import {
  deleteDocument,
  listDocuments,
  reprocessDocument,
  retrieveKnowledge,
  uploadDocument,
} from '../services/knowledgeService'
import { formatDateTime } from '../utils/format'

const ACCEPTED_TYPES = '.pdf,.txt,.docx'
const STATUS_STYLES = {
  pending: 'bg-night-750 text-slate-600',
  processing: 'bg-amber-100 text-amber-700',
  completed: 'bg-emerald-100 text-emerald-700',
  failed: 'bg-rose-100 text-rose-700',
}

function formatSize(bytes) {
  if (!bytes) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function StatusPill({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${
        STATUS_STYLES[status] || STATUS_STYLES.pending
      }`}
    >
      {status}
    </span>
  )
}

export default function KnowledgeBase() {
  const toast = useToast()
  const fileInputRef = useRef(null)

  const [documents, setDocuments] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const [question, setQuestion] = useState('')
  const [topK, setTopK] = useState(5)
  const [filterDocId, setFilterDocId] = useState('')
  const [retrieving, setRetrieving] = useState(false)
  const [retrieveResult, setRetrieveResult] = useState(null)

  const loadDocuments = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const data = await listDocuments()
      setDocuments(data.items || [])
      setTotal(data.total ?? (data.items || []).length)
      setError('')
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to load knowledge documents.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments])

  const hasPending = documents.some(
    (doc) => doc.status === 'pending' || doc.status === 'processing'
  )

  useEffect(() => {
    if (!hasPending) return undefined
    const timer = window.setInterval(() => loadDocuments(true), 4000)
    return () => window.clearInterval(timer)
  }, [hasPending, loadDocuments])

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || [])
    if (files.length === 0) return
    setUploading(true)
    let succeeded = 0
    for (const file of files) {
      try {
        await uploadDocument(file)
        succeeded += 1
      } catch (err) {
        toast(getErrorMessage(err, `Failed to upload ${file.name}.`), 'error')
      }
    }
    if (succeeded > 0) {
      toast(
        `${succeeded} document${succeeded > 1 ? 's' : ''} uploaded and queued for processing.`,
        'success'
      )
      await loadDocuments(true)
    }
    setUploading(false)
  }

  const handleDrop = (event) => {
    event.preventDefault()
    setDragActive(false)
    handleFiles(event.dataTransfer.files)
  }

  const handleReprocess = async (doc) => {
    setBusyId(doc.id)
    try {
      await reprocessDocument(doc.id)
      toast(`Reprocessing ${doc.filename}.`, 'info')
      await loadDocuments(true)
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to reprocess document.'), 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleDelete = async () => {
    const doc = deleteTarget
    setDeleteTarget(null)
    if (!doc) return
    setBusyId(doc.id)
    try {
      await deleteDocument(doc.id)
      toast(`${doc.filename} deleted.`, 'success')
      await loadDocuments(true)
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to delete document.'), 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleRetrieve = async (event) => {
    event.preventDefault()
    if (!question.trim()) return
    setRetrieving(true)
    setRetrieveResult(null)
    try {
      const result = await retrieveKnowledge(
        question.trim(),
        topK || null,
        filterDocId ? Number(filterDocId) : null
      )
      setRetrieveResult(result)
    } catch (err) {
      toast(getErrorMessage(err, 'Retrieval failed.'), 'error')
    } finally {
      setRetrieving(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">Knowledge Base</h1>
        <p className="mt-1 text-sm text-slate-500">
          Upload support documents (PDF, TXT, DOCX) and query them with RAG retrieval.
        </p>
      </div>

      {/* Upload */}
      <div
        onDragOver={(event) => {
          event.preventDefault()
          setDragActive(true)
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
          dragActive
            ? 'border-indigo-400 bg-brand-500/10'
            : 'border-slate-300 bg-night-850 hover:border-brand-500/40'
        }`}
      >
        <UploadCloud className="mx-auto h-10 w-10 text-slate-400" />
        <p className="mt-3 text-sm font-medium text-slate-200">
          Drag and drop documents here, or{' '}
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="text-brand-400 hover:underline"
          >
            browse files
          </button>
        </p>
        <p className="mt-1 text-xs text-slate-500">
          PDF, TXT, DOCX · max {`10`} MB per file
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept={ACCEPTED_TYPES}
          multiple
          className="hidden"
          onChange={(event) => {
            handleFiles(event.target.files)
            event.target.value = ''
          }}
        />
        {uploading && (
          <p className="mt-3 text-sm text-brand-400">Uploading…</p>
        )}
      </div>

      {/* Documents table */}
      <section className="rounded-xl border border-white/10 bg-night-850">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <h2 className="text-sm font-semibold text-slate-100">
            Documents <span className="text-slate-400">({total})</span>
          </h2>
          <button
            type="button"
            onClick={() => loadDocuments()}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-night-750"
            aria-label="Refresh documents"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
        {loading ? (
          <div className="p-5">
            <Loading />
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorMessage message={error} />
          </div>
        ) : documents.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={FileText}
              title="No documents yet"
              description="Upload a support document to start building the knowledge base."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-white/5 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-3 font-medium">Filename</th>
                  <th className="px-5 py-3 font-medium">Type</th>
                  <th className="px-5 py-3 font-medium">Size</th>
                  <th className="px-5 py-3 font-medium">Chunks</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Uploaded</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr
                    key={doc.id}
                    className="border-b border-slate-50 last:border-0 hover:bg-white/5"
                  >
                    <td className="px-5 py-3">
                      <p className="font-medium text-slate-200">{doc.filename}</p>
                      {doc.status === 'failed' && doc.error_message && (
                        <p className="mt-0.5 max-w-xs truncate text-xs text-rose-600" title={doc.error_message}>
                          {doc.error_message}
                        </p>
                      )}
                    </td>
                    <td className="px-5 py-3 uppercase text-slate-600">{doc.file_type}</td>
                    <td className="px-5 py-3 text-slate-600">{formatSize(doc.file_size)}</td>
                    <td className="px-5 py-3 text-slate-600">{doc.chunk_count ?? '—'}</td>
                    <td className="px-5 py-3">
                      <StatusPill status={doc.status} />
                    </td>
                    <td className="px-5 py-3 text-slate-600">
                      {formatDateTime(doc.created_at)}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleReprocess(doc)}
                          disabled={busyId === doc.id}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-night-750 hover:text-slate-200 disabled:opacity-50"
                          aria-label={`Reprocess ${doc.filename}`}
                          title="Reprocess"
                        >
                          <RefreshCw className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(doc)}
                          disabled={busyId === doc.id}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                          aria-label={`Delete ${doc.filename}`}
                          title="Delete"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Retrieval */}
      <section className="rounded-xl border border-white/10 bg-night-850 p-5">
        <h2 className="text-sm font-semibold text-slate-100">Query the knowledge base</h2>
        <form onSubmit={handleRetrieve} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Ask a support question…"
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
          <select
            value={filterDocId}
            onChange={(event) => setFilterDocId(event.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
          >
            <option value="">All documents</option>
            {documents
              .filter((doc) => doc.status === 'completed')
              .map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
          </select>
          <input
            type="number"
            min="1"
            max="20"
            value={topK}
            onChange={(event) => setTopK(Number(event.target.value))}
            className="w-20 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            title="Top K results"
          />
          <button
            type="submit"
            disabled={retrieving || !question.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-500 disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            {retrieving ? 'Searching…' : 'Search'}
          </button>
        </form>

        {retrieveResult && (
          <div className="mt-5 space-y-3">
            <p className="text-sm text-slate-500">{retrieveResult.message}</p>
            {retrieveResult.results?.length === 0 ? (
              <p className="text-sm text-slate-500">
                No relevant information found in the knowledge base.
              </p>
            ) : (
              retrieveResult.results?.map((chunk) => (
                <div
                  key={chunk.chunk_id}
                  className="rounded-lg border border-white/10 bg-night-800 p-4"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-slate-200">{chunk.filename}</p>
                    <div className="flex items-center gap-2 text-xs text-slate-500">
                      {chunk.page_number != null && <span>Page {chunk.page_number}</span>}
                      <span>·</span>
                      <span>Chunk {chunk.chunk_index}</span>
                      <span>·</span>
                      <span className="font-medium text-brand-400">
                        {(chunk.score * 100).toFixed(0)}% match
                      </span>
                    </div>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm text-slate-200">
                    {chunk.text}
                  </p>
                </div>
              ))
            )}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete document?"
        message={`This will permanently delete "${deleteTarget?.filename}" and remove its indexed chunks. This cannot be undone.`}
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  )
}
