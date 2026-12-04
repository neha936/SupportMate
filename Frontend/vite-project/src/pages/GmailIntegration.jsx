import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  CheckCircle2,
  Mail,
  MailX,
  RefreshCw,
  Unplug,
} from 'lucide-react'
import { gmailService } from '../services/gmailService'
import { getErrorMessage } from '../services/api'
import { formatDateTime } from '../utils/format'
import { useToast } from '../components/common/Toast'
import ConfirmDialog from '../components/common/ConfirmDialog'
import EmptyState from '../components/common/EmptyState'
import ErrorMessage from '../components/common/ErrorMessage'
import StatusBadge from '../components/common/StatusBadge'
import { CardSkeleton } from '../components/common/Loading'

export default function GmailIntegration() {
  const toast = useToast()
  const [status, setStatus] = useState(null)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [connecting, setConnecting] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [disconnecting, setDisconnecting] = useState(false)
  const [showDisconnect, setShowDisconnect] = useState(false)
  const [searchParams, setSearchParams] = useSearchParams()

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [statusData, historyData] = await Promise.all([
        gmailService.getStatus(),
        gmailService.getSyncHistory(15),
      ])
      setStatus(statusData)
      setHistory(historyData.items || [])
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Handle post-OAuth redirect params from the backend callback
  useEffect(() => {
    if (searchParams.get('gmail_connected')) {
      toast('Gmail connected successfully.', 'success')
      const next = new URLSearchParams(searchParams)
      next.delete('gmail_connected')
      setSearchParams(next, { replace: true })
      loadData()
    } else if (searchParams.get('gmail_error')) {
      toast(`Gmail connection failed: ${searchParams.get('gmail_error')}`, 'error')
      const next = new URLSearchParams(searchParams)
      next.delete('gmail_error')
      setSearchParams(next, { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams])

  async function handleConnect() {
    setConnecting(true)
    try {
      const { auth_url } = await gmailService.getAuthUrl()
      window.location.assign(auth_url)
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to start Gmail authorization.'), 'error')
      setConnecting(false)
    }
  }

  async function handleSync() {
    setSyncing(true)
    try {
      const result = await gmailService.sync({})
      toast(
        `Sync complete: ${result.emails_fetched} emails fetched, ${result.tickets_created} tickets created, ${result.duplicates_skipped} duplicates skipped.`,
        'success'
      )
      await loadData()
    } catch (err) {
      toast(getErrorMessage(err, 'Gmail sync failed.'), 'error')
    } finally {
      setSyncing(false)
    }
  }

  async function handleDisconnect() {
    setDisconnecting(true)
    try {
      await gmailService.disconnect()
      toast('Gmail disconnected successfully.', 'success')
      setShowDisconnect(false)
      await loadData()
    } catch (err) {
      toast(getErrorMessage(err, 'Failed to disconnect Gmail.'), 'error')
    } finally {
      setDisconnecting(false)
    }
  }

  const connected = Boolean(status?.connected)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-100">Gmail Integration</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            Connect Gmail to automatically convert incoming emails into support tickets.
          </p>
        </div>
        {connected && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleSync}
              disabled={syncing || status?.sync_in_progress}
              className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-500 disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing…' : 'Sync Now'}
            </button>
            <button
              type="button"
              onClick={() => setShowDisconnect(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm font-medium text-rose-700 hover:bg-rose-100"
            >
              <Unplug className="h-4 w-4" />
              Disconnect
            </button>
          </div>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <CardSkeleton lines={4} />
          <CardSkeleton lines={3} />
          <CardSkeleton lines={3} />
        </div>
      ) : error ? (
        <ErrorMessage message={error} onRetry={loadData} />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
              <div className="mb-4 flex items-center gap-2">
                {connected ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <MailX className="h-4 w-4 text-slate-400" />
                )}
                <h3 className="text-sm font-semibold text-slate-100">Connection</h3>
              </div>
              {connected ? (
                <dl className="space-y-3 text-sm">
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">
                      Connected account
                    </dt>
                    <dd className="mt-0.5 text-slate-100">{status.email || '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">
                      Connected at
                    </dt>
                    <dd className="mt-0.5 text-slate-100">{formatDateTime(status.connected_at)}</dd>
                  </div>
                  <div className="flex items-center justify-between pt-2">
                    <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">
                      Status
                    </dt>
                    <dd>
                      <StatusBadge status="connected" />
                    </dd>
                  </div>
                  {(status.granted_scopes || []).length > 0 && (
                    <div>
                      <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">
                        Granted scopes
                      </dt>
                      <dd className="mt-1 space-y-1">
                        {(status.granted_scopes || []).map((scope) => (
                          <div key={scope} className="flex items-center gap-1.5 text-xs text-slate-600">
                            <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                            <code className="break-all">{scope.replace('https://www.googleapis.com/auth/', '')}</code>
                          </div>
                        ))}
                        {(status.missing_scopes || []).length > 0 && (
                          <p className="pt-1 text-xs font-medium text-amber-700">
                            Missing: {(status.missing_scopes || []).map((s) => s.replace('https://www.googleapis.com/auth/', '')).join(', ')} — reconnect Gmail to grant them.
                          </p>
                        )}
                      </dd>
                    </div>
                  )}
                </dl>
              ) : (
                <div className="space-y-3">
                  <p className="text-sm text-slate-600">
                    Gmail is not connected yet. Authorize read-only access to start syncing emails
                    into tickets.
                  </p>
                  <button
                    type="button"
                    onClick={handleConnect}
                    disabled={connecting}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-500 disabled:opacity-60"
                  >
                    <Mail className="h-4 w-4" />
                    {connecting ? 'Preparing authorization…' : 'Connect Gmail'}
                  </button>
                  <p className="text-xs text-slate-400">
                    You will be redirected to Google to sign in and approve access.
                  </p>
                </div>
              )}
            </section>

            <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
              <div className="mb-4 flex items-center gap-2">
                <RefreshCw className="h-4 w-4 text-slate-500" />
                <h3 className="text-sm font-semibold text-slate-100">Last Synchronization</h3>
              </div>
              {connected ? (
                <dl className="space-y-3 text-sm">
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">Last sync at</dt>
                    <dd className="font-medium text-slate-100">{formatDateTime(status.last_sync_at)}</dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">Result</dt>
                    <dd>
                      <StatusBadge status={status.last_sync_status || 'never'} />
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">Background sync</dt>
                    <dd className="text-slate-100">
                      {status.background_sync_enabled ? 'Enabled' : 'Disabled'}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between">
                    <dt className="text-slate-500">Interval</dt>
                    <dd className="text-slate-100">every {status.sync_interval_seconds}s</dd>
                  </div>
                  {status.sync_in_progress && (
                    <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-700">
                      A synchronization is currently in progress…
                    </p>
                  )}
                  {status.last_sync_error && (
                    <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-600">
                      {status.last_sync_error}
                    </p>
                  )}
                </dl>
              ) : (
                <EmptyState
                  icon={RefreshCw}
                  title="No sync data"
                  description="Sync information will appear once Gmail is connected."
                />
              )}
            </section>

            <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
              <div className="mb-4 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-slate-500" />
                <h3 className="text-sm font-semibold text-slate-100">How it works</h3>
              </div>
              <ol className="list-decimal space-y-2 pl-4 text-sm text-slate-600">
                <li>Click “Connect Gmail” and sign in with Google.</li>
                <li>Approve read-only Gmail access.</li>
                <li>New emails are matched to tickets by Gmail thread.</li>
                <li>Replies are appended to existing tickets automatically.</li>
              </ol>
            </section>
          </div>

          <section className="overflow-hidden rounded-xl border border-white/10 bg-night-850 shadow-sm">
            <div className="border-b border-white/5 px-5 py-4">
              <h3 className="text-sm font-semibold text-slate-100">Synchronization History</h3>
              <p className="text-xs text-slate-500">Recent manual and background sync runs.</p>
            </div>
            {history.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  icon={RefreshCw}
                  title="No sync history yet"
                  description="Run a manual sync or wait for the background worker to fetch emails."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-white/5 bg-night-800 text-xs uppercase tracking-wide text-slate-500">
                      <th className="px-4 py-3 font-medium">Started</th>
                      <th className="px-4 py-3 font-medium">Trigger</th>
                      <th className="px-4 py-3 font-medium">Status</th>
                      <th className="px-4 py-3 font-medium">Emails</th>
                      <th className="px-4 py-3 font-medium">Tickets</th>
                      <th className="px-4 py-3 font-medium">Duplicates</th>
                      <th className="px-4 py-3 font-medium">Error</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {history.map((item) => (
                      <tr key={item.id} className="hover:bg-white/5">
                        <td className="px-4 py-3 text-slate-600">{formatDateTime(item.started_at)}</td>
                        <td className="px-4 py-3">
                          <span className="inline-flex items-center rounded-full bg-night-750 px-2.5 py-0.5 text-xs font-medium capitalize text-slate-600 ring-1 ring-inset ring-slate-200">
                            {item.trigger_type}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="px-4 py-3 text-slate-600">{item.emails_fetched}</td>
                        <td className="px-4 py-3 text-slate-600">{item.tickets_created}</td>
                        <td className="px-4 py-3 text-slate-600">{item.duplicates_skipped}</td>
                        <td className="max-w-[200px] truncate px-4 py-3 text-xs text-rose-600">
                          {item.error_message || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <ConfirmDialog
        open={showDisconnect}
        title="Disconnect Gmail?"
        message="This will remove the stored OAuth credentials and stop email synchronization. Existing tickets and messages will be kept. You can reconnect at any time."
        confirmLabel="Disconnect"
        onConfirm={handleDisconnect}
        onCancel={() => setShowDisconnect(false)}
        loading={disconnecting}
      />
    </div>
  )
}
