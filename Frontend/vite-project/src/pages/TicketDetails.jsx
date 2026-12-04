import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Mail,
  MessageSquare,
  Trash2,
  User,
} from 'lucide-react'
import { getErrorMessage } from '../services/api'
import { ticketService } from '../services/ticketService'
import { messageService } from '../services/messageService'
import { formatDateTime } from '../utils/format'
import { useToast } from '../components/common/Toast'
import ConfirmDialog from '../components/common/ConfirmDialog'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import PriorityBadge from '../components/common/PriorityBadge'
import StatusBadge from '../components/common/StatusBadge'
import { CardSkeleton } from '../components/common/Loading'
import AICopilotPanel from '../components/tickets/AICopilotPanel'

const selectClass =
  'rounded-lg border border-slate-300 bg-night-850 px-3 py-1.5 text-sm font-medium text-slate-200 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20'

const STATUS_OPTIONS = ['open', 'pending', 'resolved']
const PRIORITY_OPTIONS = ['low', 'medium', 'high']

export default function TicketDetails() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [ticket, setTicket] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [showDelete, setShowDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [replyBody, setReplyBody] = useState('')
  const [sendingReply, setSendingReply] = useState(false)

  const loadTicket = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setTicket(await ticketService.get(id))
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadTicket()
  }, [loadTicket])

  async function handleSendReply() {
    if (!ticket || !replyBody.trim() || sendingReply) return
    setSendingReply(true)
    try {
      await messageService.sendReply(ticket.id, replyBody.trim())
      setReplyBody('')
      toast('Reply sent to customer.', 'success')
      loadTicket()
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to send reply.'), 'error')
    } finally {
      setSendingReply(false)
    }
  }

  async function handleUpdate(field, value) {
    if (!ticket || saving) return
    const previous = ticket[field]
    setSaving(true)
    try {
      const updated = await ticketService.update(ticket.id, { [field]: value })
      setTicket((current) => ({ ...current, ...updated }))
      toast(`Ticket #${ticket.id} ${field} updated to ${value}.`, 'success')
    } catch (err) {
      setTicket((current) => ({ ...current, [field]: previous }))
      toast(getErrorMessage(err, 'Failed to update ticket.'), 'error')
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (!ticket) return
    setDeleting(true)
    try {
      await ticketService.remove(ticket.id)
      toast(`Ticket #${ticket.id} deleted.`, 'success')
      navigate('/tickets')
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to delete ticket.'), 'error')
      setDeleting(false)
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <CardSkeleton lines={2} />
        <CardSkeleton lines={4} />
      </div>
    )
  }

  if (error) {
    return (
      <div className="space-y-6">
        <Link
          to="/tickets"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to tickets
        </Link>
        <ErrorMessage message={error} onRetry={loadTicket} />
      </div>
    )
  }

  if (!ticket) return null

  const messages = [...(ticket.messages || [])].sort((a, b) =>
    (a.created_at || '').localeCompare(b.created_at || '')
  )

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/tickets"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to tickets
        </Link>
      </div>

      <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-semibold text-slate-100">{ticket.subject}</h2>
              <span className="text-sm text-slate-400">#{ticket.id}</span>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-slate-500">
              <span>
                Created{' '}
                <span className="font-medium text-slate-200">{formatDateTime(ticket.created_at)}</span>
              </span>
              <span>
                Updated{' '}
                <span className="font-medium text-slate-200">{formatDateTime(ticket.updated_at)}</span>
              </span>
              <span className="capitalize">
                Source <span className="font-medium text-slate-200">{ticket.source}</span>
              </span>
              {ticket.gmail_thread_id && (
                <span className="inline-flex items-center gap-1.5">
                  <Mail className="h-3.5 w-3.5" />
                  Gmail thread
                </span>
              )}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={ticket.status}
              onChange={(event) => handleUpdate('status', event.target.value)}
              disabled={saving}
              className={selectClass}
              aria-label="Ticket status"
            >
              {STATUS_OPTIONS.map((option) => (
                <option key={option} value={option} className="capitalize">
                  {option}
                </option>
              ))}
            </select>
            <select
              value={ticket.priority}
              onChange={(event) => handleUpdate('priority', event.target.value)}
              disabled={saving}
              className={selectClass}
              aria-label="Ticket priority"
            >
              {PRIORITY_OPTIONS.map((option) => (
                <option key={option} value={option} className="capitalize">
                  {option}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => setShowDelete(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-sm font-medium text-rose-700 hover:bg-rose-100"
            >
              <Trash2 className="h-4 w-4" />
              Delete
            </button>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <StatusBadge status={ticket.status} />
          <PriorityBadge priority={ticket.priority} />
        </div>
        {ticket.description && (
          <div className="mt-4 rounded-lg bg-night-800 p-4 text-sm leading-6 text-slate-200">
            {ticket.description}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm xl:col-span-2">
          <div className="mb-4 flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-semibold text-slate-100">Conversation</h3>
            <span className="text-xs text-slate-400">({messages.length})</span>
          </div>

          {messages.length === 0 ? (
            <EmptyState
              icon={MessageSquare}
              title="No messages yet"
              description="Messages synced from Gmail or added manually will appear here."
            />
          ) : (
            <div className="space-y-4">
              {messages.map((message) => {
                const isSupport = message.sender_type === 'support'
                return (
                  <div
                    key={message.id}
                    className={`flex ${isSupport ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                        isSupport
                          ? 'bg-brand-600 text-white'
                          : 'border border-white/10 bg-night-850 text-slate-200'
                      }`}
                    >
                      <div
                        className={`mb-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs ${
                          isSupport ? 'text-indigo-100' : 'text-slate-500'
                        }`}
                      >
                        <span className="font-medium">
                          {isSupport ? 'Support' : message.sender_email || 'Customer'}
                        </span>
                        {!isSupport && message.sender_email && (
                          <span className={isSupport ? '' : 'text-slate-400'}>
                            {message.sender_email}
                          </span>
                        )}
                        <span>{formatDateTime(message.created_at)}</span>
                      </div>
                      <p className="whitespace-pre-wrap leading-6">{message.body}</p>
                      {message.gmail_message_id && (
                        <p
                          className={`mt-2 text-[10px] ${
                            isSupport ? 'text-indigo-200' : 'text-slate-400'
                          }`}
                        >
                          Gmail message {message.gmail_message_id}
                        </p>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          <div className="mt-6 border-t border-white/5 pt-4">
            <label htmlFor="message-composer" className="mb-2 block text-sm font-medium text-slate-200">
              Reply to customer
            </label>
            <textarea
              id="message-composer"
              rows={3}
              value={replyBody}
              onChange={(e) => setReplyBody(e.target.value)}
              placeholder="Type a reply to the customer…"
              className="w-full rounded-lg border border-slate-300 bg-night-850 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            />
            <div className="mt-2 flex items-center justify-between">
              <span className="text-xs text-slate-400">
                Sends via Gmail to {ticket.customer?.email || 'the customer'}
              </span>
              <button
                type="button"
                onClick={handleSendReply}
                disabled={sendingReply || !replyBody.trim()}
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-500 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {sendingReply ? 'Sending…' : 'Send reply'}
              </button>
            </div>
          </div>
        </section>

        <aside className="space-y-4">
          <AICopilotPanel ticketId={ticket.id} onSent={loadTicket} />

          <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
            <div className="mb-3 flex items-center gap-2">
              <User className="h-4 w-4 text-slate-500" />
              <h3 className="text-sm font-semibold text-slate-100">Customer</h3>
            </div>
            {ticket.customer ? (
              <div className="space-y-2 text-sm">
                <Link
                  to={`/customers/${ticket.customer.id}`}
                  className="block font-medium text-brand-400 hover:text-brand-300"
                >
                  {ticket.customer.name}
                </Link>
                <p className="text-slate-600">{ticket.customer.email}</p>
                {ticket.customer.phone && (
                  <p className="text-slate-600">{ticket.customer.phone}</p>
                )}
                <p className="text-xs text-slate-400">
                  Customer #{ticket.customer.id}
                </p>
              </div>
            ) : (
              <p className="text-sm text-slate-500">Customer information unavailable.</p>
            )}
          </section>

          <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-semibold text-slate-100">Details</h3>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-500">Ticket ID</dt>
                <dd className="font-medium text-slate-100">#{ticket.id}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Customer ID</dt>
                <dd className="font-medium text-slate-100">#{ticket.customer_id}</dd>
              </div>
              {ticket.gmail_thread_id && (
                <div className="flex justify-between gap-4">
                  <dt className="shrink-0 text-slate-500">Gmail thread</dt>
                  <dd className="truncate font-mono text-xs text-slate-100" title={ticket.gmail_thread_id}>
                    {ticket.gmail_thread_id}
                  </dd>
                </div>
              )}
            </dl>
          </section>
        </aside>
      </div>

      <ConfirmDialog
        open={showDelete}
        title="Delete ticket?"
        message={`This will permanently delete ticket #${ticket.id} "${ticket.subject}" and all of its messages. This action cannot be undone.`}
        confirmLabel="Delete ticket"
        onConfirm={handleDelete}
        onCancel={() => setShowDelete(false)}
        loading={deleting}
      />
    </div>
  )
}
