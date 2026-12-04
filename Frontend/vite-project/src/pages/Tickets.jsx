import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Eye, Search, Ticket, Trash2 } from 'lucide-react'
import { customerService } from '../services/customerService'
import { getErrorMessage } from '../services/api'
import { ticketService } from '../services/ticketService'
import { formatDate } from '../utils/format'
import { derivedTicketStatus } from '../utils/ticketStatus'
import { useToast } from '../components/common/Toast'
import ConfirmDialog from '../components/common/ConfirmDialog'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import PriorityBadge from '../components/common/PriorityBadge'
import StatusBadge from '../components/common/StatusBadge'
import { TableSkeleton } from '../components/common/Loading'

const PAGE_SIZE = 10
const STATUS_OPTIONS = ['all', 'open', 'pending', 'resolved']
const PRIORITY_OPTIONS = ['all', 'low', 'medium', 'high']

const selectClass =
  'rounded-lg border border-slate-300 bg-night-850 px-2 py-1.5 text-xs font-medium text-slate-200 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20'

export default function Tickets() {
  const toast = useToast()
  const [searchParams] = useSearchParams()
  const [tickets, setTickets] = useState([])
  const [customers, setCustomers] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState(searchParams.get('q') || '')
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || 'all')
  const [priorityFilter, setPriorityFilter] = useState('all')
  const [page, setPage] = useState(1)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  async function loadTickets() {
    setLoading(true)
    setError(null)
    try {
      const [ticketData, customerData] = await Promise.all([
        ticketService.listAll(100),
        customerService.listAll(100),
      ])
      setTickets(ticketData.items || [])
      const map = {}
      for (const customer of customerData.items || []) {
        map[customer.id] = customer
      }
      setCustomers(map)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadTickets()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const urlQuery = searchParams.get('q') || ''
  useEffect(() => {
    setSearch(urlQuery)
  }, [urlQuery])

  useEffect(() => {
    setPage(1)
  }, [search, statusFilter, priorityFilter])

  const filteredTickets = useMemo(() => {
    const query = search.trim().toLowerCase()
    return tickets.filter((ticket) => {
      const customer = customers[ticket.customer_id]
      const matchesSearch =
        !query ||
        (ticket.subject || '').toLowerCase().includes(query) ||
        (customer?.name || '').toLowerCase().includes(query) ||
        (customer?.email || '').toLowerCase().includes(query)
      const matchesStatus = statusFilter === 'all' || derivedTicketStatus(ticket) === statusFilter
      const matchesPriority = priorityFilter === 'all' || ticket.priority === priorityFilter
      return matchesSearch && matchesStatus && matchesPriority
    })
  }, [tickets, customers, search, statusFilter, priorityFilter])

  const totalPages = Math.max(1, Math.ceil(filteredTickets.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageItems = filteredTickets.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  async function handleUpdate(ticketId, field, value) {
    try {
      const updated = await ticketService.update(ticketId, { [field]: value })
      setTickets((current) =>
        current.map((ticket) => (ticket.id === ticketId ? { ...ticket, ...updated } : ticket))
      )
      toast(`Ticket #${ticketId} ${field} updated to ${value}.`, 'success')
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to update ticket.'), 'error')
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await ticketService.remove(deleteTarget.id)
      setTickets((current) => current.filter((ticket) => ticket.id !== deleteTarget.id))
      toast(`Ticket #${deleteTarget.id} deleted.`, 'success')
      setDeleteTarget(null)
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to delete ticket.'), 'error')
    } finally {
      setDeleting(false)
    }
  }

  const hasActiveFilters = search.trim() !== '' || statusFilter !== 'all' || priorityFilter !== 'all'

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Tickets</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            {filteredTickets.length} ticket{filteredTickets.length === 1 ? '' : 's'} found
          </p>
        </div>
        {hasActiveFilters && (
          <button
            type="button"
            onClick={() => {
              setSearch('')
              setStatusFilter('all')
              setPriorityFilter('all')
            }}
            className="text-sm font-medium text-brand-400 hover:text-brand-300"
          >
            Clear filters
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-white/10 bg-night-850 p-3 shadow-sm">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by subject or customer…"
            className="w-full rounded-lg border border-slate-300 bg-night-800 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-400 focus:border-brand-500 focus:bg-night-850 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            aria-label="Search tickets"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          className={selectClass}
          aria-label="Filter by status"
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option === 'all' ? 'All statuses' : option.charAt(0).toUpperCase() + option.slice(1)}
            </option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(event) => setPriorityFilter(event.target.value)}
          className={selectClass}
          aria-label="Filter by priority"
        >
          {PRIORITY_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {option === 'all' ? 'All priorities' : option.charAt(0).toUpperCase() + option.slice(1)}
            </option>
          ))}
        </select>
      </div>

      <div className="overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-sm">
        {loading ? (
          <div className="p-5">
            <TableSkeleton rows={6} cols={5} />
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorMessage message={error} onRetry={loadTickets} />
          </div>
        ) : filteredTickets.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={Ticket}
              title={hasActiveFilters ? 'No matching tickets' : 'No tickets yet'}
              description={
                hasActiveFilters
                  ? 'Try adjusting your search or filters.'
                  : 'Tickets will appear here once created from Gmail or manually.'
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 bg-night-800 text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-4 py-3 font-medium">Subject</th>
                  <th className="px-4 py-3 font-medium">Customer</th>
                  <th className="px-4 py-3 font-medium">Priority</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Created</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {pageItems.map((ticket) => {
                  const customer = customers[ticket.customer_id]
                  return (
                    <tr key={ticket.id} className="hover:bg-white/5">
                      <td className="px-4 py-3">
                        <Link
                          to={`/tickets/${ticket.id}`}
                          className="font-medium text-slate-100 hover:text-brand-400"
                        >
                          {ticket.subject}
                        </Link>
                        <p className="text-xs text-slate-400">#{ticket.id}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-slate-100">{customer?.name || 'Unknown customer'}</p>
                        <p className="text-xs text-slate-500">{customer?.email || '—'}</p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <PriorityBadge priority={ticket.priority} />
                          <select
                            value={ticket.priority}
                            onChange={(event) => handleUpdate(ticket.id, 'priority', event.target.value)}
                            className={`${selectClass} hidden xl:block`}
                            aria-label={`Change priority for ticket ${ticket.id}`}
                          >
                            {PRIORITY_OPTIONS.filter((option) => option !== 'all').map((option) => (
                              <option key={option} value={option}>
                                {option}
                              </option>
                            ))}
                          </select>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <StatusBadge status={derivedTicketStatus(ticket)} />
                          <select
                            value={ticket.status}
                            onChange={(event) => handleUpdate(ticket.id, 'status', event.target.value)}
                            className={`${selectClass} hidden xl:block`}
                            aria-label={`Change status for ticket ${ticket.id}`}
                          >
                            {STATUS_OPTIONS.filter((option) => option !== 'all').map((option) => (
                              <option key={option} value={option}>
                                {option}
                              </option>
                            ))}
                          </select>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-500">{formatDate(ticket.created_at)}</td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          <Link
                            to={`/tickets/${ticket.id}`}
                            className="rounded-lg p-1.5 text-slate-500 hover:bg-night-750 hover:text-brand-400"
                            aria-label={`View ticket ${ticket.id}`}
                          >
                            <Eye className="h-4 w-4" />
                          </Link>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(ticket)}
                            className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600"
                            aria-label={`Delete ticket ${ticket.id}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !error && filteredTickets.length > 0 && (
          <div className="flex items-center justify-between border-t border-white/5 px-4 py-3 text-sm text-slate-600">
            <p>
              Showing {(safePage - 1) * PAGE_SIZE + 1}–
              {Math.min(safePage * PAGE_SIZE, filteredTickets.length)} of {filteredTickets.length}
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPage((current) => Math.max(1, current - 1))}
                disabled={safePage <= 1}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-night-850 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/5 disabled:opacity-50"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Previous
              </button>
              <span className="text-xs text-slate-500">
                Page {safePage} of {totalPages}
              </span>
              <button
                type="button"
                onClick={() => setPage((current) => Math.min(totalPages, current + 1))}
                disabled={safePage >= totalPages}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-night-850 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/5 disabled:opacity-50"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete ticket?"
        message={
          deleteTarget
            ? `This will permanently delete ticket #${deleteTarget.id} "${deleteTarget.subject}" and all of its messages. This action cannot be undone.`
            : ''
        }
        confirmLabel="Delete ticket"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
        loading={deleting}
      />
    </div>
  )
}
