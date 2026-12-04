import { useState } from 'react'
import { Bot, RefreshCw, Send, Sparkles } from 'lucide-react'
import { getErrorMessage } from '../../services/api'
import {
  approveDraft,
  generateDraft,
  listDrafts,
  regenerateDraft,
  rejectDraft,
  sendDraft,
  updateDraft,
} from '../../services/aiService'
import ConfirmDialog from '../common/ConfirmDialog'
import { useToast } from '../common/Toast'
import { formatDateTime } from '../../utils/format'

const STATUS_STYLES = {
  pending_review: 'bg-amber-100 text-amber-700',
  edited: 'bg-sky-100 text-sky-700',
  approved: 'bg-emerald-100 text-emerald-700',
  sending: 'bg-brand-500/15 text-brand-300',
  sent: 'bg-emerald-100 text-emerald-700',
  failed: 'bg-rose-100 text-rose-700',
  rejected: 'bg-rose-100 text-rose-700',
}

export default function AICopilotPanel({ ticketId, onDraftSaved, onSent }) {
  const toast = useToast()
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [result, setResult] = useState(null)
  const [draft, setDraft] = useState(null)
  const [editing, setEditing] = useState(false)
  const [editText, setEditText] = useState('')
  const [showSendConfirm, setShowSendConfirm] = useState(false)

  async function analyze() {
    setLoading(true)
    try {
      const data = await generateDraft(ticketId)
      setResult(data)
      setDraft(data.draft)
      setEditText(data.draft.reply_text || '')
      onDraftSaved?.()
    } catch (err) {
      toast(getErrorMessage(err, 'AI draft generation failed.'), 'error')
    } finally {
      setLoading(false)
    }
  }

  async function loadLatest() {
    try {
      const drafts = await listDrafts(ticketId)
      if (drafts.length > 0) {
        setDraft(drafts[0])
        setEditText(drafts[0].reply_text || '')
      }
    } catch {
      /* ignore */
    }
  }

  async function handleRegenerate() {
    if (!draft) return
    setLoading(true)
    try {
      const data = await regenerateDraft(draft.id)
      setResult(data)
      setDraft(data.draft)
      setEditText(data.draft.reply_text || '')
      setEditing(false)
      toast('Draft regenerated.', 'success')
    } catch (err) {
      toast(getErrorMessage(err, 'Regeneration failed.'), 'error')
    } finally {
      setLoading(false)
    }
  }

  async function handleSaveEdit() {
    if (!draft) return
    try {
      const updated = await updateDraft(draft.id, { reply_text: editText })
      setDraft(updated)
      setEditing(false)
      toast('Draft saved.', 'success')
      onDraftSaved?.()
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to update draft.'), 'error')
    }
  }

  async function handleApprove() {
    if (!draft) return
    try {
      const updated = await approveDraft(draft.id)
      setDraft(updated)
      toast('Draft approved — ready to send.', 'success')
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to approve draft.'), 'error')
    }
  }

  async function handleReject() {
    if (!draft) return
    const reason = window.prompt('Rejection reason (optional):', '')
    if (reason === null) return
    try {
      const updated = await rejectDraft(draft.id, reason || null)
      setDraft(updated)
      toast('Draft rejected.', 'info')
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to reject draft.'), 'error')
    }
  }

  async function handleSend() {
    setShowSendConfirm(false)
    if (!draft) return
    setSending(true)
    try {
      const result = await sendDraft(draft.id)
      setDraft(result.draft)
      toast(
        `Reply sent to ${result.recipient} via Gmail (message ${result.gmail_message_id}).`,
        'success'
      )
      onSent?.()
      onDraftSaved?.()
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to send reply.'), 'error')
      // refresh draft to reflect failed status
      try {
        const drafts = await listDrafts(ticketId)
        if (drafts.length > 0) setDraft(drafts[0])
      } catch {
        /* ignore */
      }
    } finally {
      setSending(false)
    }
  }

  const intent = result?.intent || null
  const sources = result?.rag_sources || draft?.sources || []
  const toolResults = result?.tool_results || []
  const isSent = draft?.status === 'sent'
  const canApprove = draft && !['approved', 'sent', 'rejected', 'sending'].includes(draft.status)
  const canReject = draft && !['sent', 'rejected', 'sending'].includes(draft.status)
  const canSend = draft?.status === 'approved' && !sending

  return (
    <section className="rounded-xl border border-brand-500/30 bg-night-850 shadow-sm">
      <div className="border-b border-indigo-100 px-5 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-brand-400" />
            <h3 className="text-sm font-semibold text-slate-100">AI Copilot</h3>
          </div>
          <button
            type="button"
            onClick={analyze}
            disabled={loading || isSent}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-500 disabled:opacity-50"
          >
            <Bot className="h-3.5 w-3.5" />
            {loading ? 'Analyzing…' : draft ? 'Analyze again' : 'Analyze ticket'}
          </button>
        </div>
        {!draft && !result && (
          <p className="mt-2 text-xs text-slate-500">
            Analyze this ticket to get an intent, retrieved policies, tool results, and a reply draft.
          </p>
        )}
        <button type="button" onClick={loadLatest} className="mt-1 text-xs text-brand-400 hover:underline">
          Load latest draft
        </button>
      </div>

      {draft && (
        <div className="space-y-4 px-5 py-4">
          {(intent || draft.intent) && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-medium text-slate-600">Intent:</span>
              <span className="rounded-full bg-brand-500/15 px-2.5 py-0.5 font-medium text-brand-300">
                {(intent?.intent || draft.intent || '').replace(/_/g, ' ')}
              </span>
              <span className="text-slate-500">
                {Math.round((intent?.confidence ?? draft.intent_confidence ?? 0) * 100)}% confidence
              </span>
              {(intent?.needs_human_agent || draft.requires_human) && (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-medium text-amber-700">
                  Human review recommended
                </span>
              )}
              {draft.summary && <span className="text-slate-500">· {draft.summary}</span>}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-500">Status:</span>
            <span className={`rounded-full px-2.5 py-0.5 font-medium capitalize ${STATUS_STYLES[draft.status] || ''}`}>
              {draft.status?.replace(/_/g, ' ')}
            </span>
            <span className="text-slate-400">{formatDateTime(draft.created_at)}</span>
            {draft.approved_at && <span className="text-slate-400">· approved {formatDateTime(draft.approved_at)}</span>}
            {draft.sent_at && <span className="text-slate-400">· sent {formatDateTime(draft.sent_at)}</span>}
          </div>

          {draft.rejection_reason && (
            <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
              Rejected: {draft.rejection_reason}
            </p>
          )}
          {draft.send_error && (
            <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
              Send error: {draft.send_error}
            </p>
          )}
          {draft.error_message && (
            <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {draft.error_message}
            </p>
          )}
          {isSent && draft.sent_gmail_message_id && (
            <p className="rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
              Sent via Gmail · message {draft.sent_gmail_message_id}
            </p>
          )}

          {sources.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-slate-200">Policy sources</p>
              <ul className="space-y-1">
                {sources.map((s, i) => (
                  <li key={i} className="flex items-center justify-between rounded-lg bg-night-800 px-3 py-1.5 text-xs text-slate-600">
                    <span>{s.filename}{s.page_number != null ? ` · p.${s.page_number}` : ''}</span>
                    <span className="text-slate-400">{Math.round((s.score || 0) * 100)}%</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {toolResults.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-slate-200">Tool results</p>
              <ul className="space-y-1">
                {toolResults.map((t, i) => (
                  <li key={i} className="rounded-lg bg-night-800 px-3 py-1.5 text-xs text-slate-600">
                    <span className="font-medium">{t.tool}</span>
                    <span className="ml-2 text-slate-400">{JSON.stringify(t.result).slice(0, 120)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div>
            <div className="mb-1 flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-200">Reply draft</p>
              {!isSent && (
                <div className="flex gap-2">
                  {!editing ? (
                    <button type="button" onClick={() => setEditing(true)}
                      className="text-xs text-brand-400 hover:underline">Edit</button>
                  ) : (
                    <>
                      <button type="button" onClick={handleSaveEdit}
                        className="text-xs text-emerald-600 hover:underline">Save</button>
                      <button type="button" onClick={() => { setEditing(false); setEditText(draft.reply_text || '') }}
                        className="text-xs text-slate-500 hover:underline">Cancel</button>
                    </>
                  )}
                </div>
              )}
            </div>
            {editing ? (
              <textarea value={editText} onChange={(e) => setEditText(e.target.value)} rows={6}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none" />
            ) : (
              <p className="whitespace-pre-wrap rounded-lg bg-brand-500/10/50 px-3 py-2 text-sm leading-6 text-slate-200">
                {draft.reply_text || 'No draft text.'}
              </p>
            )}
          </div>

          {!isSent && (
            <div className="flex flex-wrap gap-2 border-t border-white/5 pt-3">
              <button type="button" onClick={handleRegenerate} disabled={loading}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/5 disabled:opacity-50">
                <RefreshCw className="h-3.5 w-3.5" /> Regenerate
              </button>
              <button type="button" onClick={handleApprove} disabled={!canApprove || editing}
                className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50">
                Approve Draft
              </button>
              <button type="button" onClick={handleReject} disabled={!canReject || editing}
                className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50">
                Reject
              </button>
              <button type="button" onClick={() => setShowSendConfirm(true)} disabled={!canSend || editing}
                className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-brand-500 disabled:opacity-50">
                <Send className="h-3.5 w-3.5" />
                {sending ? 'Sending…' : 'Send Reply'}
              </button>
            </div>
          )}
          {isSent && (
            <p className="border-t border-white/5 pt-3 text-xs text-emerald-700">
              This reply was sent to the customer via Gmail and added to the conversation.
            </p>
          )}
          {!isSent && (
            <p className="text-[10px] text-slate-400">
              Sending requires an approved draft and an explicit confirmation. Nothing is sent automatically.
            </p>
          )}
        </div>
      )}

      <ConfirmDialog
        open={showSendConfirm}
        title="Send reply via Gmail?"
        message={`This will email the approved draft to the customer in the original Gmail thread. This action cannot be undone.`}
        confirmLabel="Send reply"
        onConfirm={handleSend}
        onCancel={() => setShowSendConfirm(false)}
        loading={sending}
      />
    </section>
  )
}
