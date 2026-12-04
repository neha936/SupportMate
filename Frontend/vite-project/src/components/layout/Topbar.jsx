import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Menu, Search, ChevronDown } from 'lucide-react'
import { gmailService } from '../../services/gmailService'
import NotificationBell from './NotificationBell'
import AutoReplyToggle from './AutoReplyToggle'

const TITLE_RULES = [
  { test: (path) => path === '/', title: 'Dashboard', crumb: 'Overview' },
  { test: (path) => path.startsWith('/tickets/'), title: 'Ticket Details', crumb: 'Tickets' },
  { test: (path) => path.startsWith('/tickets'), title: 'Tickets', crumb: 'Support' },
  { test: (path) => path.startsWith('/customers/'), title: 'Customer Details', crumb: 'Customers' },
  { test: (path) => path.startsWith('/customers'), title: 'Customers', crumb: 'Support' },
  { test: (path) => path.startsWith('/gmail'), title: 'Gmail Integration', crumb: 'Integrations' },
  { test: (path) => path.startsWith('/knowledge'), title: 'Knowledge Base', crumb: 'AI' },
  { test: (path) => path.startsWith('/settings'), title: 'Settings', crumb: 'Workspace' },
]

function pageTitle(pathname) {
  const rule = TITLE_RULES.find((entry) => entry.test(pathname))
  return rule || { title: 'SupportMate AI', crumb: 'Workspace' }
}

export default function Topbar({ onMenuClick }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [gmailStatus, setGmailStatus] = useState(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const profileRef = useRef(null)

  const { title, crumb } = pageTitle(location.pathname)

  useEffect(() => {
    let cancelled = false
    gmailService
      .getStatus()
      .then((data) => {
        if (!cancelled) setGmailStatus(data)
      })
      .catch(() => {
        if (!cancelled) setGmailStatus(null)
      })
    return () => {
      cancelled = true
    }
  }, [location.pathname])

  useEffect(() => {
    function onClickOutside(e) {
      if (profileRef.current && !profileRef.current.contains(e.target)) setProfileOpen(false)
    }
    document.addEventListener('mousedown', onClickOutside)
    return () => document.removeEventListener('mousedown', onClickOutside)
  }, [])

  function handleSearch(event) {
    event.preventDefault()
    const trimmed = query.trim()
    navigate(trimmed ? `/tickets?q=${encodeURIComponent(trimmed)}` : '/tickets')
  }

  const gmailConnected = Boolean(gmailStatus?.connected)

  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b border-white/5 bg-night-900/80 px-4 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onMenuClick}
        className="rounded-lg p-2 text-slate-400 hover:bg-white/5 hover:text-slate-200 md:hidden"
        aria-label="Open sidebar"
      >
        <Menu className="h-5 w-5" />
      </button>

      <div className="hidden min-w-0 sm:block">
        <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{crumb}</p>
        <h1 className="truncate text-base font-semibold text-white">{title}</h1>
      </div>
      <h1 className="truncate text-base font-semibold text-white sm:hidden">{title}</h1>

      <form onSubmit={handleSearch} className="mx-auto hidden w-full max-w-md sm:block">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search tickets…"
            className="w-full rounded-lg border border-white/10 bg-night-850 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-brand-500/60 focus:bg-night-800 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
            aria-label="Search tickets"
          />
        </div>
      </form>

      <div className="ml-auto flex items-center gap-3 sm:gap-4">
        <AutoReplyToggle />
        <NotificationBell />

        <button
          type="button"
          onClick={() => navigate('/gmail')}
          className={`hidden items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors sm:inline-flex ${
            gmailConnected
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/15'
              : 'border-white/10 bg-night-850 text-slate-400 hover:bg-night-800'
          }`}
          title={gmailStatus?.email || 'Gmail integration'}
        >
          <span
            className={`h-2 w-2 rounded-full ${
              gmailConnected ? 'bg-emerald-400 shadow-[0_0_6px_rgba(52,211,153,0.8)]' : 'bg-slate-500'
            }`}
          />
          {gmailConnected ? 'Gmail Connected' : 'Gmail Not Connected'}
        </button>

        <div className="relative" ref={profileRef}>
          <button
            type="button"
            onClick={() => setProfileOpen((v) => !v)}
            className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 hover:bg-white/5"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-accent-500 text-sm font-semibold text-white">
              SA
            </div>
            <div className="hidden leading-tight lg:block">
              <p className="text-sm font-medium text-slate-200">Support Agent</p>
              <p className="text-xs text-slate-500">Administrator</p>
            </div>
            <ChevronDown className="hidden h-4 w-4 text-slate-500 lg:block" />
          </button>

          {profileOpen && (
            <div className="absolute right-0 z-50 mt-2 w-48 overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-xl">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen(false)
                  navigate('/settings')
                }}
                className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-slate-300 hover:bg-white/5"
              >
                Profile & Settings
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
