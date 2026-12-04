import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Eye, Search, Users } from 'lucide-react'
import { customerService } from '../services/customerService'
import { getErrorMessage } from '../services/api'
import { ticketService } from '../services/ticketService'
import { formatDate } from '../utils/format'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import { TableSkeleton } from '../components/common/Loading'

const PAGE_SIZE = 10

export default function Customers() {
  const [customers, setCustomers] = useState([])
  const [ticketCounts, setTicketCounts] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)

  async function loadCustomers() {
    setLoading(true)
    setError(null)
    try {
      const [customerData, ticketData] = await Promise.all([
        customerService.listAll(100),
        ticketService.listAll(100),
      ])
      setCustomers(customerData.items || [])
      const counts = {}
      for (const ticket of ticketData.items || []) {
        counts[ticket.customer_id] = (counts[ticket.customer_id] || 0) + 1
      }
      setTicketCounts(counts)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadCustomers()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    setPage(1)
  }, [search])

  const filteredCustomers = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return customers
    return customers.filter(
      (customer) =>
        (customer.name || '').toLowerCase().includes(query) ||
        (customer.email || '').toLowerCase().includes(query)
    )
  }, [customers, search])

  const totalPages = Math.max(1, Math.ceil(filteredCustomers.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageItems = filteredCustomers.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Customers</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            {filteredCustomers.length} customer{filteredCustomers.length === 1 ? '' : 's'} found
          </p>
        </div>
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by name or email…"
            className="w-full rounded-lg border border-slate-300 bg-night-850 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            aria-label="Search customers"
          />
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-sm">
        {loading ? (
          <div className="p-5">
            <TableSkeleton rows={6} cols={5} />
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorMessage message={error} onRetry={loadCustomers} />
          </div>
        ) : filteredCustomers.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={Users}
              title={search.trim() ? 'No matching customers' : 'No customers yet'}
              description={
                search.trim()
                  ? 'Try a different search term.'
                  : 'Customers are created automatically when tickets are synced from Gmail.'
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead>
                <tr className="border-b border-white/5 bg-night-800 text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-4 py-3 font-medium">Customer</th>
                  <th className="px-4 py-3 font-medium">Email</th>
                  <th className="px-4 py-3 font-medium">Phone</th>
                  <th className="px-4 py-3 font-medium">Tickets</th>
                  <th className="px-4 py-3 font-medium">Created</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {pageItems.map((customer) => (
                  <tr key={customer.id} className="hover:bg-white/5">
                    <td className="px-4 py-3">
                      <Link
                        to={`/customers/${customer.id}`}
                        className="font-medium text-slate-100 hover:text-brand-400"
                      >
                        {customer.name}
                      </Link>
                      <p className="text-xs text-slate-400">#{customer.id}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{customer.email}</td>
                    <td className="px-4 py-3 text-slate-600">{customer.phone || '—'}</td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center rounded-full bg-night-750 px-2.5 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-inset ring-slate-200">
                        {ticketCounts[customer.id] || 0}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatDate(customer.created_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end">
                        <Link
                          to={`/customers/${customer.id}`}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-night-750 hover:text-brand-400"
                          aria-label={`View customer ${customer.id}`}
                        >
                          <Eye className="h-4 w-4" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !error && filteredCustomers.length > 0 && (
          <div className="flex items-center justify-between border-t border-white/5 px-4 py-3 text-sm text-slate-600">
            <p>
              Showing {(safePage - 1) * PAGE_SIZE + 1}–
              {Math.min(safePage * PAGE_SIZE, filteredCustomers.length)} of{' '}
              {filteredCustomers.length}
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
    </div>
  )
}
