import { AlertTriangle, CircleAlert, LoaderCircle } from 'lucide-react'
import { useEffect, type ReactNode } from 'react'
import { Link } from 'react-router'

import { percent } from '../format'

export function Page({
  title,
  intro,
  actions,
  children,
}: {
  title: string
  intro?: ReactNode
  actions?: ReactNode
  children: ReactNode
}) {
  useEffect(() => {
    document.title = `${title} · ADEGuard`
  }, [title])
  return (
    <>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>{title}</h1>
          {intro && <p className="text-muted mt-1.5 max-w-2xl leading-relaxed">{intro}</p>}
        </div>
        {actions}
      </header>
      {children}
    </>
  )
}

export function Loading() {
  return (
    <p role="status" className="text-muted flex items-center gap-2 py-10">
      <LoaderCircle className="size-4 animate-spin" aria-hidden /> Loading…
    </p>
  )
}

export function ErrorNote({ error, retry }: { error: Error; retry?: () => unknown }) {
  return (
    <div
      role="alert"
      className="bg-critical-wash text-critical flex flex-wrap items-center gap-3 rounded-lg px-4 py-3"
    >
      <CircleAlert className="size-4 shrink-0" aria-hidden />
      <span>{error.message}</span>
      {retry && (
        <button className="font-medium underline" onClick={() => retry()}>
          Try again
        </button>
      )}
    </div>
  )
}

/** Show a query's data, or its loading or error state. */
export function Loaded<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: Error | null; refetch: () => unknown }
  children: (data: T) => ReactNode
}) {
  if (query.data !== undefined) return children(query.data)
  if (query.error) return <ErrorNote error={query.error} retry={query.refetch} />
  return <Loading />
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="text-muted py-10 text-center">{children}</p>
}

export function SeriousBadge({ label = 'Serious' }: { label?: string }) {
  return (
    <span className="bg-critical-wash text-critical inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium">
      <AlertTriangle className="size-3" aria-hidden /> {label}
    </span>
  )
}

export function Tag({ children }: { children: ReactNode }) {
  return <span className="bg-sunken rounded-md px-2 py-0.5 text-xs">{children}</span>
}

export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="card">
      <dt className="text-muted">{label}</dt>
      <dd>
        <span className="mt-1 block text-3xl font-semibold tracking-tight">{value}</span>
        {note && <span className="text-muted mt-1 block text-xs">{note}</span>}
      </dd>
    </div>
  )
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="text-muted mb-1 block text-xs font-medium">{label}</span>
      {children}
    </label>
  )
}

/** The model's score against the threshold above which it flags a report. */
export function ScoreMeter({ score, threshold }: { score: number; threshold: number }) {
  return (
    <div>
      <div
        className="bg-track relative h-2 rounded-full"
        role="meter"
        aria-label="Estimated probability that the report is serious"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(100 * score)}
      >
        <div
          className="bg-series-1 h-full rounded-full"
          style={{ width: `${Math.max(1, 100 * score)}%` }}
        />
        <div
          className="bg-ink absolute -top-1 h-4 w-0.5"
          style={{ left: `${100 * threshold}%` }}
          aria-hidden
        />
      </div>
      <p className="text-muted mt-2 text-xs">
        The upright mark is the cut-off. Reports at {percent(threshold)} or more are flagged.
      </p>
    </div>
  )
}

/** A link to the part of the guide that explains what is on this page. */
export function GuideLink({
  to,
  children = 'How to read this',
}: {
  to: string
  children?: ReactNode
}) {
  return (
    <Link className="link whitespace-nowrap" to={`/guide#${to}`}>
      {children}
    </Link>
  )
}
