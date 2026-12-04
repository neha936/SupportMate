const STATUS_STYLES = {
  open: 'bg-sky-100 text-sky-700 ring-sky-200',
  pending: 'bg-amber-100 text-amber-700 ring-amber-200',
  resolved: 'bg-emerald-100 text-emerald-700 ring-emerald-200',
  success: 'bg-emerald-100 text-emerald-700 ring-emerald-200',
  failed: 'bg-rose-100 text-rose-700 ring-rose-200',
  error: 'bg-rose-100 text-rose-700 ring-rose-200',
  running: 'bg-sky-100 text-sky-700 ring-sky-200',
  in_progress: 'bg-sky-100 text-sky-700 ring-sky-200',
  disconnected: 'bg-night-750 text-slate-600 ring-slate-200',
  connected: 'bg-emerald-100 text-emerald-700 ring-emerald-200',
}

export default function StatusBadge({ status, className = '' }) {
  const key = (status || '').toString().toLowerCase().replace(/\s+/g, '_')
  const styles = STATUS_STYLES[key] || 'bg-night-750 text-slate-600 ring-slate-200'
  const label = (status || 'unknown').toString().replace(/_/g, ' ')
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset capitalize ${styles} ${className}`}
    >
      {label}
    </span>
  )
}
