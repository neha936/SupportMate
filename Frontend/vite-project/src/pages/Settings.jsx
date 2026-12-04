import { useEffect, useState } from 'react'
import { ExternalLink, Globe, Mail, Server } from 'lucide-react'
import { getApiBaseUrl, getBackendOrigin, getErrorMessage } from '../services/api'
import { gmailService } from '../services/gmailService'
import StatusBadge from '../components/common/StatusBadge'
import { CardSkeleton } from '../components/common/Loading'

const API_BASE_URL = getApiBaseUrl()
const BACKEND_ORIGIN = getBackendOrigin()

export default function Settings() {
  const [health, setHealth] = useState(null)
  const [healthError, setHealthError] = useState(null)
  const [gmail, setGmail] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function load() {
      try {
        const response = await fetch(`${BACKEND_ORIGIN}/health`)
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        const data = await response.json()
        if (!cancelled) setHealth(data)
      } catch (err) {
        if (!cancelled) setHealthError(getErrorMessage(err, 'Backend is unreachable.'))
      }
      try {
        const status = await gmailService.getStatus()
        if (!cancelled) setGmail(status)
      } catch {
        if (!cancelled) setGmail(null)
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-100">Settings</h2>
        <p className="mt-0.5 text-sm text-slate-500">
          Application configuration and backend connection details.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <Server className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-semibold text-slate-100">Backend Connection</h3>
          </div>
          <dl className="space-y-3 text-sm">
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">API base URL</dt>
              <dd className="truncate font-mono text-xs text-slate-100">{API_BASE_URL}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">Backend health</dt>
              <dd>
                {healthError ? (
                  <StatusBadge status="failed" />
                ) : health ? (
                  <StatusBadge status="connected" />
                ) : (
                  <span className="text-xs text-slate-400">Checking…</span>
                )}
              </dd>
            </div>
            {health && (
              <div className="flex items-center justify-between gap-4">
                <dt className="text-slate-500">Health response</dt>
                <dd className="font-mono text-xs text-slate-100">{JSON.stringify(health)}</dd>
              </div>
            )}
            {healthError && (
              <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-600">{healthError}</p>
            )}
          </dl>
          <a
            href={`${BACKEND_ORIGIN}/docs`}
            target="_blank"
            rel="noreferrer"
            className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-brand-400 hover:text-brand-300"
          >
            Open API documentation
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </section>

        <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <Mail className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-semibold text-slate-100">Gmail Synchronization</h3>
          </div>
          {gmail ? (
            <dl className="space-y-3 text-sm">
              <div className="flex items-center justify-between gap-4">
                <dt className="text-slate-500">Connection</dt>
                <dd>
                  <StatusBadge status={gmail.connected ? 'connected' : 'disconnected'} />
                </dd>
              </div>
              {gmail.email && (
                <div className="flex items-center justify-between gap-4">
                  <dt className="text-slate-500">Account</dt>
                  <dd className="truncate text-slate-100">{gmail.email}</dd>
                </div>
              )}
              <div className="flex items-center justify-between gap-4">
                <dt className="text-slate-500">Background sync</dt>
                <dd className="text-slate-100">
                  {gmail.background_sync_enabled ? 'Enabled' : 'Disabled'}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-slate-500">Sync interval</dt>
                <dd className="text-slate-100">every {gmail.sync_interval_seconds} seconds</dd>
              </div>
            </dl>
          ) : (
            <div className="space-y-2">
              <CardSkeleton lines={2} />
              <p className="text-xs text-slate-400">
                Gmail status is unavailable while the backend is not reachable.
              </p>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-white/10 bg-night-850 p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <Globe className="h-4 w-4 text-slate-500" />
            <h3 className="text-sm font-semibold text-slate-100">Environment</h3>
          </div>
          <dl className="space-y-3 text-sm">
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">Frontend mode</dt>
              <dd className="text-slate-100">{import.meta.env.MODE}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">App version</dt>
              <dd className="text-slate-100">0.1.0</dd>
            </div>
          </dl>
          <p className="mt-4 text-xs text-slate-400">
            Configure the backend URL via <code className="rounded bg-night-750 px-1">VITE_API_BASE_URL</code> in{' '}
            <code className="rounded bg-night-750 px-1">.env</code>.
          </p>
        </section>
      </div>
    </div>
  )
}
