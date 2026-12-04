const PRIORITY_STYLES = {
  low: 'bg-night-750 text-slate-600 ring-slate-200',
  medium: 'bg-amber-100 text-amber-700 ring-amber-200',
  high: 'bg-rose-100 text-rose-700 ring-rose-200',
}

export default function PriorityBadge({ priority, className = '' }) {
  const key = (priority || '').toString().toLowerCase()
  const styles = PRIORITY_STYLES[key] || PRIORITY_STYLES.medium
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset capitalize ${styles} ${className}`}
    >
      {key || 'medium'}
    </span>
  )
}
