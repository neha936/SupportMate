import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck, Trash2 } from 'lucide-react'
import { listNotifications } from '../../services/aiService'
import { formatDateTime } from '../../utils/format'
import { useToast } from '../common/Toast'

const READ_KEY = 'supportmate_read_notifications'
const CLEARED_KEY = 'supportmate_cleared_notifications'

const TYPE_STYLES = {
  auto_reply: 'bg-emerald-100 text-emerald-700',
  needs_review: 'bg-amber-100 text-amber-800',
  send_failed: 'bg-rose-100 text-rose-700',
}

const TYPE_LABELS = {
  auto_reply: 'Auto-reply',
  needs_review: 'Needs review',
  send_failed: 'Send failed',
}

function loadSet(key) {
  try {
    return new Set(JSON.parse(localStorage.getItem(key) || '[]'))
  } catch {
    return new Set()
  }
}

function saveSet(key, set) {
  try {
    localStorage.setItem(key, JSON.stringify([...set].slice(-500)))
  } catch {
    /* storage full/unavailable */
  }
}

export default function NotificationBell() {
  const navigate = useNavigate()
  const toast = useToast()
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const [readIds, setReadIds] = useState(() => loadSet(READ_KEY))
  const [clearedIds, setClearedIds] = useState(() => loadSet(CLEARED_KEY))
  const seenIds = useRef(new Set())
  const initialized = useRef(false)
  const dropdownRef = useRef(null)

  const refresh = useCallback(async () => {
    try {
      const data = await listNotifications(50)
      setItems(data || [])
      // Toast for genuinely new notifications (skip first load)
      if (initialized.current) {
        const fresh = (data || []).filter((n) => !seenIds.current.has(n.id))
        for (const n of fresh.slice(0, 3)) {
          const tone = n.type === 'send_failed' ? 'error' : n.type === 'needs_review' ? 'info' : 'success'
          toast(`${TYPE_LABELS[n.type] || 'Notification'}: ${n.ticket_subject || `Ticket #${n.ticket_id}`}`, tone)
        }
      }
      initialized.current = true
      seenIds.current = new Set((data || []).map((n) => n.id))
    } catch {
      /* notifications are best-effort */
    }
  }, [toast])

  useEffect(() => {
    refresh()
    const interval = setInterval(refresh, 20000)
    return () => clearInterval(interval)
  }, [refresh])

  useEffect(() => {
    saveSet(READ_KEY, readIds)
  }, [readIds])

  // Close dropdown on outside click
  useEffect(() => {
    function onClickOutside(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onClickOutside)
    return () => document.removeEventListener('mousedown', onClickOutside)
  }, [])

  const visible = items.filter((n) => !clearedIds.has(n.id))
  const unreadCount = visible.filter((n) => !readIds.has(n.id)).length

  function markAllRead() {
    setReadIds(new Set([...readIds, ...visible.map((n) => n.id)]))
  }

  function clearAll() {
    const next = new Set([...clearedIds, ...visible.map((n) => n.id)])
    saveSet(CLEARED_KEY, next)
    setClearedIds(next)
    setOpen(false)
  }

  function handleClick(item) {
    setReadIds(new Set([...readIds, item.id]))
    setOpen(false)
    navigate(`/tickets/${item.ticket_id}`)
  }

  return (
    <div className="relative" ref={dropdownRef}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="relative rounded-lg p-2 text-slate-400 hover:bg-white/5 hover:text-slate-200"
        aria-label="Notifications"
      >
        <Bell className="h-5 w-5" />
        {unreadCount > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-50 mt-2 w-80 max-w-[90vw] overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-xl">
          <div className="flex items-center justify-between border-b border-white/5 px-4 py-2.5">
            <p className="text-sm font-semibold text-white">Notifications</p>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={markAllRead}
                className="rounded p-1 text-slate-400 hover:bg-white/5 hover:text-slate-300"
                title="Mark all read"
              >
                <CheckCheck className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={clearAll}
                className="rounded p-1 text-slate-400 hover:bg-white/5 hover:text-slate-300"
                title="Clear all"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div className="max-h-96 overflow-y-auto">
            {visible.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-slate-500">
                No notifications yet.
              </p>
            ) : (
              visible.slice(0, 30).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleClick(item)}
                  className={`flex w-full items-start gap-3 border-b border-white/5 px-4 py-3 text-left hover:bg-white/5 ${
                    readIds.has(item.id) ? 'opacity-60' : ''
                  }`}
                >
                  <span
                    className={`mt-0.5 shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${TYPE_STYLES[item.type] || 'bg-slate-100 text-slate-600'}`}
                  >
                    {TYPE_LABELS[item.type] || item.type}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-100">
                      {item.ticket_subject || `Ticket #${item.ticket_id}`}
                    </span>
                    <span className="block truncate text-xs text-slate-400">
                      {item.message}
                      {item.customer_email ? ` · ${item.customer_email}` : ''}
                    </span>
                    <span className="mt-0.5 block text-[10px] text-slate-500">
                      {formatDateTime(item.created_at)}
                    </span>
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
