import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  ArrowDownRight,
  BookOpen,
  CheckCircle2,
  Clock,
  Cpu,
  Inbox,
  Mail,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Ticket,
  TrendingUp,
  Users,
  Zap,
} from 'lucide-react'
import { customerService } from '../services/customerService'
import { dashboardService } from '../services/dashboardService'
import { gmailService } from '../services/gmailService'
import { getErrorMessage } from '../services/api'
import { ticketService } from '../services/ticketService'
import { listReviewQueue } from '../services/aiService'
import { formatDate, formatDateTime } from '../utils/format'
import { derivedTicketStatus } from '../utils/ticketStatus'
import { useToast } from '../components/common/Toast'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import PriorityBadge from '../components/common/PriorityBadge'
import StatusBadge from '../components/common/StatusBadge'
import { CardSkeleton, TableSkeleton } from '../components/common/Loading'

const STAT_CARDS = [
  {
    key: 'total_tickets',
    label: 'Total Tickets',
    icon: Ticket,
    accent: 'from-brand-500/20 to-brand-500/5 text-brand-400',
    ring: 'hover:border-brand-500/40',
    to: '/tickets',
  },
  {
    key: 'open_tickets',
    label: 'Open Tickets',
    icon: Inbox,
    accent: 'from-sky-500/20 to-sky-500/5 text-sky-400',
    ring: 'hover:border-sky-500/40',
    to: '/tickets?status=open',
  },
  {
    key: 'pending_tickets',
    label: 'Pending Tickets',
    icon: Clock,
    accent: 'from-amber-500/20 to-amber-500/5 text-amber-400',
    ring: 'hover:border-amber-500/40',
    to: '/tickets?status=pending',
  },
  {
    key: 'resolved_tickets',
    label: 'Resolved Tickets',
    icon: CheckCircle2,
    accent: 'from-emerald-500/20 to-emerald-500/5 text-emerald-400',
    ring: 'hover:border-emerald-500/40',
    to: '/tickets?status=resolved',
  },
  {
    key: 'total_customers',
    label: 'Total Customers',
    icon: Users,
    accent: 'from-violet-500/20 to-violet-500/5 text-violet-400',
    ring: 'hover:border-violet-500/40',
    to: '/customers',
  },
]

const STATUS_COLORS = {
  open: '#38bdf8',
  pending: '#fbbf24',
  resolved: '#34d399',
}

const PRIORITY_COLORS = {
  low: '#94a3b8',
  medium: '#fbbf24',
  high: '#fb7185',
}

function TrendBadge({ current, previous }) {
  if (previous === undefined || previous === null) return null
  if (previous === 0 && current === 0) return null
  const pct = previous === 0 ? 100 : Math.round(((current - previous) / previous) * 100)
  const up = pct >= 0
  const good = up // more tickets/customers = growth (neutral-positive framing)
  return (
    <span
      className={`inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
        up ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'
      }`}
      title={`vs previous 14 days (${previous})`}
    >
      {up ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
      {Math.abs(pct)}%
    </span>
  )
}

function VolumeChart({ data }) {
  const points = useMemo(() => {
    const w = 560
    const h = 160
    const pad = 8
    const max = Math.max(1, ...data.map((d) => d.count))
    return data.map((d, i) => {
      const x = pad + (i / Math.max(1, data.length - 1)) * (w - pad * 2)
      const y = h - pad - (d.count / max) * (h - pad * 2 - 20)
      return { x, y, ...d }
    })
  }, [data])

  if (!data.length) return null
  const line = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x},${p.y}`).join(' ')
  const area = `${line} L${points[points.length - 1].x},160 L${points[0].x},160 Z`

  return (
    <div>
      <svg viewBox="0 0 560 170" className="h-44 w-full" preserveAspectRatio="none">
        <defs>
          <linearGradient id="volFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7c3aed" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#7c3aed" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="volLine" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#7c3aed" />
            <stop offset="100%" stopColor="#06b6d4" />
          </linearGradient>
        </defs>
        {[40, 80, 120].map((y) => (
          <line key={y} x1="0" y1={y} x2="560" y2={y} stroke="#1e293b" strokeWidth="1" strokeDasharray="3 5" />
        ))}
        <path d={area} fill="url(#volFill)" />
        <path d={line} fill="none" stroke="url(#volLine)" strokeWidth="2.5" strokeLinecap="round" />
        {points.map((p) => (
          <circle key={p.date} cx={p.x} cy={p.y} r="3" fill="#0b1020" stroke="#a78bfa" strokeWidth="1.5" />
        ))}
      </svg>
      <div className="mt-1 flex justify-between text-[10px] text-slate-500">
        <span>{formatDate(points[0].date)}</span>
        <span>Last 14 days</span>
        <span>{formatDate(points[points.length - 1].date)}</span>
      </div>
    </div>
  )
}

function DonutChart({ distribution, total }) {
  const entries = Object.entries(distribution || {}).filter(([, c]) => c > 0)
  const size = 120
  const stroke = 14
  const r = (size - stroke) / 2
  const circ = 2 * Math.PI * r
  let offset = 0

  return (
    <div className="flex items-center gap-5">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#1e293b" strokeWidth={stroke} />
        {entries.map(([key, count]) => {
          const frac = total > 0 ? count / total : 0
          const dash = frac * circ
          const el = (
            <circle
              key={key}
              cx={size / 2}
              cy={size / 2}
              r={r}
              fill="none"
              stroke={STATUS_COLORS[key] || '#64748b'}
              strokeWidth={stroke}
              strokeDasharray={`${dash} ${circ - dash}`}
              strokeDashoffset={-offset}
              strokeLinecap="butt"
            />
          )
          offset += dash
          return el
        })}
      </svg>
      <ul className="space-y-1.5 text-xs">
        {['open', 'pending', 'resolved'].map((key) => (
          <li key={key} className="flex items-center gap-2 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: STATUS_COLORS[key] }} />
            <span className="capitalize">{key}</span>
            <span className="ml-auto pl-4 font-semibold text-white">{distribution?.[key] || 0}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function PriorityBars({ distribution }) {
  const entries = ['high', 'medium', 'low']
    .map((key) => ({ key, count: distribution?.[key] || 0 }))
    .filter((e) => e.count > 0)
  const max = Math.max(1, ...entries.map((e) => e.count))
  if (!entries.length) return <p className="text-xs text-slate-500">No priority data yet.</p>
  return (
    <ul className="space-y-3">
      {entries.map(({ key, count }) => (
        <li key={key}>
          <div className="mb-1 flex items-center justify-between text-xs">
            <span className="flex items-center gap-1.5 capitalize text-slate-300">
              <span className="h-2 w-2 rounded-full" style={{ background: PRIORITY_COLORS[key] }} />
              {key}
            </span>
            <span className="font-semibold text-white">{count}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-night-750">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${(count / max) * 100}%`,
                background: `linear-gradient(90deg, ${PRIORITY_COLORS[key]}88, ${PRIORITY_COLORS[key]})`,
              }}
            />
          </div>
        </li>
      ))}
    </ul>
  )
}

function initials(name = '') {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('') || '?'
}

const AVATAR_GRADIENTS = [
  'from-brand-500 to-accent-500',
  'from-emerald-500 to-teal-500',
  'from-amber-500 to-orange-500',
  'from-rose-500 to-pink-500',
  'from-sky-500 to-indigo-500',
]

function avatarGradient(seed) {
  let h = 0
  for (const ch of String(seed)) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return AVATAR_GRADIENTS[h % AVATAR_GRADIENTS.length]
}

export default function Dashboard() {
  const toast = useToast()
  const [stats, setStats] = useState(null)
  const [statsLoading, setStatsLoading] = useState(true)
  const [statsError, setStatsError] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [tickets, setTickets] = useState([])
  const [ticketsLoading, setTicketsLoading] = useState(true)
  const [ticketsError, setTicketsError] = useState(null)
  const [customers, setCustomers] = useState({})
  const [gmail, setGmail] = useState(null)
  const [gmailLoading, setGmailLoading] = useState(true)
  const [gmailError, setGmailError] = useState(null)
  const [syncing, setSyncing] = useState(false)
  const [lastSyncResult, setLastSyncResult] = useState(null)
  const [reviewQueue, setReviewQueue] = useState([])

  const loadStats = useCallback(async () => {
    setStatsLoading(true)
    setStatsError(null)
    try {
      const [s, a] = await Promise.all([dashboardService.getStats(), dashboardService.getAnalytics()])
      setStats(s)
      setAnalytics(a)
    } catch (error) {
      setStatsError(getErrorMessage(error))
    } finally {
      setStatsLoading(false)
    }
  }, [])

  const loadTickets = useCallback(async () => {
    setTicketsLoading(true)
    setTicketsError(null)
    try {
      const [ticketData, customerData] = await Promise.all([
        ticketService.listAll(10),
        customerService.listAll(100),
      ])
      setTickets(ticketData.items || [])
      const map = {}
      for (const customer of customerData.items || []) {
        map[customer.id] = customer
      }
      setCustomers(map)
      try {
        setReviewQueue(await listReviewQueue())
      } catch {
        setReviewQueue([])
      }
    } catch (error) {
      setTicketsError(getErrorMessage(error))
    } finally {
      setTicketsLoading(false)
    }
  }, [])

  const loadGmail = useCallback(async () => {
    setGmailLoading(true)
    setGmailError(null)
    try {
      setGmail(await gmailService.getStatus())
    } catch (error) {
      setGmailError(getErrorMessage(error))
    } finally {
      setGmailLoading(false)
    }
  }, [])

  useEffect(() => {
    loadStats()
    loadTickets()
    loadGmail()
    // Auto-refresh every 20s so newly synced emails appear without manual reload
    const interval = setInterval(() => {
      loadStats()
      loadTickets()
    }, 20000)
    return () => clearInterval(interval)
  }, [loadStats, loadTickets, loadGmail])

  async function handleSync() {
    setSyncing(true)
    setLastSyncResult(null)
    try {
      const result = await gmailService.sync({})
      setLastSyncResult(result)
      toast(
        `Sync complete: ${result.emails_fetched} emails fetched, ${result.tickets_created} new tickets.`,
        'success'
      )
      loadGmail()
      loadTickets()
      loadStats()
    } catch (error) {
      toast(getErrorMessage(error, 'Gmail sync failed.'), 'error')
    } finally {
      setSyncing(false)
    }
  }

  const reviewTicketIds = new Set(reviewQueue.map((d) => d.ticket_id))
  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'

  return (
    <div className="space-y-6">
      {/* Welcome header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-bold text-white">{greeting}, Support Agent</h2>
            <Sparkles className="h-5 w-5 text-brand-400" />
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Here's what's happening with your support operations today.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {reviewQueue.length > 0 && (
            <Link
              to="/tickets"
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm font-medium text-amber-300 transition hover:bg-amber-400/20"
            >
              <Clock className="h-4 w-4" />
              Pending AI Review: {reviewQueue.length}
            </Link>
          )}
          <Link
            to="/tickets"
            className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-brand-600 to-brand-500 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-brand-500/25 transition hover:from-brand-500 hover:to-brand-400"
          >
            View all tickets
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {statsError && <ErrorMessage message={statsError} onRetry={loadStats} />}

      {/* KPI cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {statsLoading
          ? STAT_CARDS.map((card) => <CardSkeleton key={card.key} lines={1} />)
          : STAT_CARDS.map((card) => {
              const Icon = card.icon
              return (
                <Link
                  key={card.key}
                  to={card.to}
                  className={`group rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lg ${card.ring}`}
                >
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-medium text-slate-400">{card.label}</p>
                    <div className={`flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br ${card.accent}`}>
                      <Icon className="h-4.5 w-4.5" />
                    </div>
                  </div>
                  <div className="mt-2 flex items-end gap-2">
                    <p className="text-3xl font-bold text-white">
                      {stats ? stats[card.key] ?? 0 : '—'}
                    </p>
                    {card.key === 'total_tickets' && analytics && (
                      <TrendBadge current={analytics.tickets_last_14d} previous={analytics.tickets_prev_14d} />
                    )}
                    {card.key === 'total_customers' && analytics && (
                      <TrendBadge current={analytics.new_customers_14d} previous={analytics.new_customers_prev_14d} />
                    )}
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {card.key === 'total_tickets' && analytics
                      ? `${analytics.tickets_last_14d} new in last 14 days`
                      : card.key === 'total_customers' && analytics
                        ? `${analytics.new_customers_14d} new in last 14 days`
                        : 'Click to view'}
                  </p>
                </Link>
              )
            })}
      </section>

      {/* Analytics */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
                <TrendingUp className="h-4 w-4 text-brand-400" /> Ticket Volume
              </h3>
              <p className="text-xs text-slate-500">Tickets created per day, last 14 days</p>
            </div>
            {analytics && (
              <span className="rounded-full bg-brand-500/10 px-2.5 py-1 text-xs font-semibold text-brand-300">
                {analytics.tickets_last_14d} total
              </span>
            )}
          </div>
          {analytics ? (
            <VolumeChart data={analytics.volume_14d} />
          ) : (
            <CardSkeleton lines={4} />
          )}
        </div>

        <div className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-white">Status Distribution</h3>
          {analytics ? (
            <DonutChart
              distribution={analytics.status_distribution}
              total={Object.values(analytics.status_distribution || {}).reduce((a, b) => a + b, 0)}
            />
          ) : (
            <CardSkeleton lines={3} />
          )}
        </div>

        <div className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-white">Priority Breakdown</h3>
          {analytics ? (
            <PriorityBars distribution={analytics.priority_distribution} />
          ) : (
            <CardSkeleton lines={3} />
          )}
        </div>

        <div className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm lg:col-span-2">
          <h3 className="mb-1 text-sm font-semibold text-white">Customer Support Activity</h3>
          <p className="mb-4 text-xs text-slate-500">New customer accounts and ticket throughput</p>
          {analytics ? (
            <div className="grid grid-cols-2 gap-4">
              <div className="rounded-lg border border-white/5 bg-night-800 p-4">
                <p className="text-xs text-slate-400">New customers (14d)</p>
                <p className="mt-1 text-2xl font-bold text-white">{analytics.new_customers_14d}</p>
                <TrendBadge current={analytics.new_customers_14d} previous={analytics.new_customers_prev_14d} />
              </div>
              <div className="rounded-lg border border-white/5 bg-night-800 p-4">
                <p className="text-xs text-slate-400">Tickets resolved rate</p>
                <p className="mt-1 text-2xl font-bold text-white">
                  {stats && stats.total_tickets > 0
                    ? `${Math.round((stats.resolved_tickets / stats.total_tickets) * 100)}%`
                    : '—'}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">of all tickets resolved</p>
              </div>
            </div>
          ) : (
            <CardSkeleton lines={2} />
          )}
        </div>
      </section>

      {/* Pending AI Review */}
      {reviewQueue.length > 0 && (
        <section className="rounded-xl border border-amber-400/25 bg-gradient-to-r from-amber-400/10 via-night-850 to-night-850 p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-400/15 text-amber-300">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  {reviewQueue.length} ticket{reviewQueue.length === 1 ? '' : 's'} awaiting human review
                </h3>
                <p className="text-xs text-slate-400">
                  AI drafted replies held for approval — critical or uncertain cases
                </p>
              </div>
            </div>
            <Link
              to="/tickets"
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-400/90 px-4 py-2 text-sm font-semibold text-night-950 transition hover:bg-amber-300"
            >
              Review now <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {reviewQueue.slice(0, 6).map((d) => (
              <Link
                key={d.draft_id}
                to={`/tickets/${d.ticket_id}`}
                className="flex items-center gap-3 rounded-lg border border-white/5 bg-night-900/60 px-3 py-2.5 transition hover:border-amber-400/30 hover:bg-night-800"
              >
                <PriorityBadge priority={d.priority || 'medium'} />
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-slate-200">
                    {d.ticket_subject || `Ticket #${d.ticket_id}`}
                  </p>
                  <p className="truncate text-[11px] text-slate-500">{d.customer_email || ''}</p>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* Recent tickets + Gmail */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <section className="rounded-xl border border-white/10 bg-night-850 shadow-sm xl:col-span-2">
          <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-white">Recent Tickets</h3>
              <p className="text-xs text-slate-500">Latest support tickets across all customers.</p>
            </div>
            <Link to="/tickets" className="text-xs font-medium text-brand-400 hover:text-brand-300">
              View all
            </Link>
          </div>
          {ticketsLoading ? (
            <div className="p-5">
              <TableSkeleton rows={5} cols={4} />
            </div>
          ) : ticketsError ? (
            <div className="p-5">
              <ErrorMessage message={ticketsError} onRetry={loadTickets} />
            </div>
          ) : tickets.length === 0 ? (
            <div className="p-5">
              <EmptyState
                icon={Ticket}
                title="No tickets yet"
                description="Tickets created from Gmail or manually will appear here."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr className="border-b border-white/5 text-xs uppercase tracking-wide text-slate-500">
                    <th className="px-5 py-3 font-medium">Ticket</th>
                    <th className="px-5 py-3 font-medium">Customer</th>
                    <th className="px-5 py-3 font-medium">Priority</th>
                    <th className="px-5 py-3 font-medium">Status</th>
                    <th className="px-5 py-3 font-medium">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {tickets.map((ticket) => {
                    const customer = customers[ticket.customer_id]
                    return (
                      <tr key={ticket.id} className="transition-colors hover:bg-white/[0.03]">
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-2.5">
                            <Link
                              to={`/tickets/${ticket.id}`}
                              className="font-medium text-slate-100 transition hover:text-brand-300"
                            >
                              <span className="block max-w-[220px] truncate" title={ticket.subject}>
                                {ticket.subject}
                              </span>
                            </Link>
                          </div>
                          <p className="text-xs text-slate-500">#{ticket.id}</p>
                        </td>
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-2.5">
                            <div
                              className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br text-[10px] font-bold text-white ${avatarGradient(customer?.email || ticket.id)}`}
                            >
                              {initials(customer?.name)}
                            </div>
                            <div className="min-w-0">
                              <p className="truncate text-slate-200">{customer?.name || 'Unknown customer'}</p>
                              <p className="truncate text-xs text-slate-500">{customer?.email || '—'}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-5 py-3">
                          <PriorityBadge priority={ticket.priority} />
                        </td>
                        <td className="px-5 py-3">
                          <div className="flex flex-col gap-1">
                            <StatusBadge status={derivedTicketStatus(ticket)} />
                            {reviewTicketIds.has(ticket.id) && (
                              <span className="inline-flex w-fit items-center rounded-full bg-amber-400/15 px-2 py-0.5 text-[10px] font-semibold text-amber-300 ring-1 ring-inset ring-amber-400/30">
                                Pending AI Review
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-5 py-3 text-slate-400">{formatDateTime(ticket.created_at)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <div className="space-y-6">
          {/* Gmail integration card */}
          <section className="overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-sm">
            <div className="border-b border-white/5 bg-gradient-to-r from-emerald-500/10 to-transparent px-5 py-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/5">
                    <Mail className="h-5 w-5 text-emerald-400" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-white">Gmail Sync</h3>
                    <p className="text-xs text-slate-500">Inbox → tickets automation</p>
                  </div>
                </div>
                <span
                  className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                    gmail?.connected
                      ? 'bg-emerald-500/10 text-emerald-400'
                      : 'bg-night-8000/10 text-slate-400'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      gmail?.connected ? 'bg-emerald-400' : 'bg-night-8000'
                    }`}
                  />
                  {gmail?.connected ? 'Connected' : 'Offline'}
                </span>
              </div>
            </div>
            <div className="space-y-4 p-5">
              {gmailLoading ? (
                <CardSkeleton lines={2} />
              ) : gmailError ? (
                <ErrorMessage message={gmailError} onRetry={loadGmail} />
              ) : gmail?.connected ? (
                <>
                  <div className="rounded-lg border border-white/5 bg-night-800 p-3">
                    <p className="truncate text-sm font-medium text-slate-200">{gmail.email || 'Gmail account'}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      Last sync: {gmail.last_sync_at ? formatDateTime(gmail.last_sync_at) : 'never'}
                    </p>
                  </div>
                  <dl className="space-y-2 text-sm">
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Status</dt>
                      <dd><StatusBadge status={gmail.last_sync_status || 'never'} /></dd>
                    </div>
                    {gmail.last_sync_error && (
                      <p className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                        {gmail.last_sync_error}
                      </p>
                    )}
                  </dl>
                  <button
                    type="button"
                    onClick={handleSync}
                    disabled={syncing || gmail.sync_in_progress}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-brand-600 to-brand-500 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-brand-500/20 transition hover:from-brand-500 hover:to-brand-400 disabled:opacity-60"
                  >
                    <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
                    {syncing ? 'Syncing…' : 'Sync Now'}
                  </button>
                  {lastSyncResult && (
                    <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 p-3 text-xs text-emerald-300">
                      <p className="font-medium">Last sync result</p>
                      <p className="mt-1">
                        {lastSyncResult.emails_fetched} emails fetched ·{' '}
                        {lastSyncResult.tickets_created} tickets created ·{' '}
                        {lastSyncResult.duplicates_skipped} duplicates skipped
                      </p>
                    </div>
                  )}
                  <Link
                    to="/gmail"
                    className="block text-center text-xs font-medium text-brand-400 hover:text-brand-300"
                  >
                    Open Gmail integration
                  </Link>
                </>
              ) : (
                <>
                  <p className="text-sm text-slate-400">
                    Connect your Gmail account to automatically create support tickets from incoming
                    emails.
                  </p>
                  <Link
                    to="/gmail"
                    className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-brand-600 to-brand-500 px-4 py-2 text-sm font-medium text-white transition hover:from-brand-500 hover:to-brand-400"
                  >
                    <Mail className="h-4 w-4" />
                    Connect Gmail
                  </Link>
                </>
              )}
            </div>
          </section>

          {/* AI Copilot section */}
          <section className="relative overflow-hidden rounded-xl border border-brand-500/25 bg-gradient-to-br from-brand-600/15 via-night-850 to-accent-500/10 p-5 shadow-sm">
            <div className="pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full bg-brand-500/20 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-10 -left-10 h-32 w-32 rounded-full bg-accent-500/15 blur-3xl" />
            <div className="relative">
              <div className="flex items-center gap-2">
                <Cpu className="h-5 w-5 text-brand-400" />
                <h3 className="text-sm font-semibold text-white">AI Support Copilot</h3>
                <span className="rounded-full bg-brand-500/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-brand-300">
                  Active
                </span>
              </div>
              <ul className="mt-3 space-y-2 text-xs text-slate-300">
                <li className="flex items-center gap-2">
                  <Zap className="h-3.5 w-3.5 text-accent-400" /> AI ticket classification & intent detection
                </li>
                <li className="flex items-center gap-2">
                  <Sparkles className="h-3.5 w-3.5 text-brand-400" /> AI-generated reply suggestions
                </li>
                <li className="flex items-center gap-2">
                  <BookOpen className="h-3.5 w-3.5 text-emerald-400" /> Knowledge base retrieval (RAG)
                </li>
                <li className="flex items-center gap-2">
                  <ShieldCheck className="h-3.5 w-3.5 text-amber-400" /> Human review workflow for critical cases
                </li>
              </ul>
              <Link
                to="/tickets"
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-brand-300 hover:text-brand-200"
              >
                Open AI drafts <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </section>
        </div>
      </div>
    </div>
  )
}
