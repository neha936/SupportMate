import { useEffect, useState } from 'react'
import { Bot } from 'lucide-react'
import { getAutoReply, setAutoReply } from '../../services/aiService'
import { getErrorMessage } from '../../services/api'
import { useToast } from '../common/Toast'

export default function AutoReplyToggle() {
  const toast = useToast()
  const [enabled, setEnabled] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getAutoReply()
      .then((data) => setEnabled(Boolean(data?.enabled)))
      .catch(() => setEnabled(false))
  }, [])

  async function toggle() {
    if (enabled === null || saving) return
    const next = !enabled
    setSaving(true)
    try {
      const data = await setAutoReply(next)
      setEnabled(Boolean(data?.enabled))
      toast(
        next
          ? 'Auto-reply ON — AI will send replies automatically (critical cases still held for review).'
          : 'Auto-reply OFF — AI drafts will wait for manual approval.',
        'success'
      )
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to update auto-reply setting.'), 'error')
    } finally {
      setSaving(false)
    }
  }

  const on = enabled === true
  return (
    <button
      type="button"
      onClick={toggle}
      disabled={enabled === null || saving}
      className={`hidden items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors sm:inline-flex ${
        on
          ? 'border-brand-500/40 bg-brand-500/15 text-brand-300 hover:bg-brand-500/25'
          : 'border-white/10 bg-night-850 text-slate-400 hover:bg-night-800'
      }`}
      title={on ? 'AI auto-reply is ON' : 'AI auto-reply is OFF — drafts only'}
    >
      <Bot className="h-3.5 w-3.5" />
      <span>Auto-Reply {on ? 'ON' : 'OFF'}</span>
      <span
        className={`relative h-4 w-7 rounded-full transition-colors ${
          on ? 'bg-brand-500' : 'bg-slate-600'
        }`}
      >
        <span
          className={`absolute top-0.5 h-3 w-3 rounded-full bg-white transition-all ${
            on ? 'left-3.5' : 'left-0.5'
          }`}
        />
      </span>
    </button>
  )
}
