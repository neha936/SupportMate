import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Mail, Phone, Ticket, User } from 'lucide-react'
import { customerService } from '../services/customerService'
import { getErrorMessage } from '../services/api'
import { ticketService } from '../services/ticketService'
import { formatDate } from '../utils/format'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import PriorityBadge from '../components/common/PriorityBadge'
import StatusBadge from '../components/common/StatusBadge'
import { CardSkeleton, TableSkeleton } from '../components/common/Loading'

export default function CustomerDetails() {
  const { id } = useParams()
  const [customer, setCustomer] = useState(null)
  const [tickets, setTickets] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  async function loadCustomer() {
    setLoading(true)
    setError(null)
    try {
      const [customerData, ticketData] = await Promise.all([
        customerService.get(id),
        ticketService.listAll(100),
      ])
      setCustomer(customerData)
      setTickets(
        (ticketData.items || []).filter((ticket) => ticket.customer_id === Number(id))
      )
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadCustomer()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  if (loading) {
    return (
      <div className="space-y-6">
        <CardSkeleton lines={2} />
        <TableSkeleton rows={4} cols={4} />
      </div>
    )
  }

  if (error) {
    return (
      <div className="space-y-6">
        <Link
          to="/customers"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to customers
        </Link>
        <ErrorMessage message={error} onRetry={loadCustomer} />
      </div>
    )
  }

  if (!customer) return null

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/customers"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-brand-400"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to customers
        </Link>
      </div>

      <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-500/15 text-brand-300">
            <User className="h-7 w-7" />
          </div>
          <div className="min-w-0">
            <h2 className="text-xl font-semibold text-slate-100">{customer.name}</h2>
            <p className="text-sm text-slate-500">Customer #{customer.id}</p>
          </div>
        </div>
        <dl className="mt-5 grid grid-cols-1 gap-4 border-t border-white/5 pt-5 sm:grid-cols-3">
          <div>
            <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-400">
              <Mail className="h-3.5 w-3.5" />
              Email
            </dt>
            <dd className="mt-1 text-sm text-slate-100">{customer.email}</dd>
          </div>
          <div>
            <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-400">
              <Phone className="h-3.5 w-3.5" />
              Phone
            </dt>
            <dd className="mt-1 text-sm text-slate-100">{customer.phone || '—'}</dd>
          </div>
          <div>
            <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-400">
              <Ticket className="h-3.5 w-3.5" />
              Tickets
            </dt>
            <dd className="mt-1 text-sm text-slate-100">{tickets.length}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">Created</dt>
            <dd className="mt-1 text-sm text-slate-100">{formatDate(customer.created_at)}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">Last updated</dt>
            <dd className="mt-1 text-sm text-slate-100">{formatDate(customer.updated_at)}</dd>
          </div>
        </dl>
      </section>

      <section className="overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-sm">
        <div className="border-b border-white/5 px-5 py-4">
          <h3 className="text-sm font-semibold text-slate-100">Tickets</h3>
          <p className="text-xs text-slate-500">
            {tickets.length} ticket{tickets.length === 1 ? '' : 's'} raised by this customer.
          </p>
        </div>
        {tickets.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={Ticket}
              title="No tickets for this customer"
              description="Tickets created from this customer's emails will appear here."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 bg-night-800 text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-4 py-3 font-medium">Subject</th>
                  <th className="px-4 py-3 font-medium">Priority</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Created</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {tickets.map((ticket) => (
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
                      <PriorityBadge priority={ticket.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={ticket.status} />
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatDate(ticket.created_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/tickets/${ticket.id}`}
                        className="text-xs font-medium text-brand-400 hover:text-brand-300"
                      >
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
