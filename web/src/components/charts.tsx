import { useId, useState, type ReactNode } from 'react'

import { count, month } from '../format'

interface Row {
  label: string
  reports: number
  serious: number
}

/** A chart card with a switch to the same numbers as a table. */
export function ChartCard({
  title,
  note,
  rows,
  first,
  legend,
  children,
}: {
  title: string
  note?: string
  rows: Row[]
  first: string
  legend?: boolean
  children: ReactNode
}) {
  const [table, setTable] = useState(false)
  const id = useId()
  return (
    <section className="card" aria-labelledby={id}>
      <div className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h2 id={id}>{title}</h2>
          {note && <p className="text-muted mt-0.5 text-xs">{note}</p>}
        </div>
        <button
          className="link shrink-0 text-xs"
          aria-pressed={table}
          onClick={() => setTable(!table)}
        >
          {table ? 'Show chart' : 'Show table'}
        </button>
      </div>
      {table ? (
        <table className="table">
          <thead>
            <tr>
              <th>{first}</th>
              <th className="num">Reports</th>
              <th className="num">Serious</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td>{row.label}</td>
                <td className="num">{count(row.reports)}</td>
                <td className="num">{count(row.serious)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <>
          {legend && (
            <div className="text-muted mb-3 flex gap-4 text-xs" aria-hidden>
              <span className="flex items-center gap-1.5">
                <span className="bg-series-2 size-2.5 rounded-sm" /> Serious
              </span>
              <span className="flex items-center gap-1.5">
                <span className="bg-series-1 size-2.5 rounded-sm" /> Not serious
              </span>
            </div>
          )}
          {children}
        </>
      )}
    </section>
  )
}

function Tooltip({ row }: { row: Row }) {
  return (
    <span className="border-line bg-surface pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 rounded-lg border px-3 py-2 text-left text-xs whitespace-nowrap shadow-lg group-hover:block group-focus-visible:block">
      <span className="text-muted block">{row.label}</span>
      <strong className="font-semibold">{count(row.reports)}</strong> reports
      <br />
      <strong className="font-semibold">{count(row.serious)}</strong> serious
    </span>
  )
}

/** The top of an axis with four equal steps, each a round whole number. */
export function axisEnd(max: number): number {
  const step = Math.max(1, max / 4)
  const power = 10 ** Math.floor(Math.log10(step))
  return 4 * power * ([1, 2, 3, 4, 5, 6, 8].find((s) => s * power >= step) ?? 10)
}

export function MonthColumns({
  months,
}: {
  months: { month: string; reports: number; serious: number }[]
}) {
  const top = axisEnd(Math.max(...months.map((m) => m.reports)))
  const height = 200
  const ticks = [1, 0.75, 0.5, 0.25, 0]
  return (
    <div className="flex gap-2 pt-2">
      <div className="text-muted flex flex-col justify-between text-right text-xs tabular-nums">
        <div className="flex flex-col justify-between" style={{ height }} aria-hidden>
          {ticks.map((t) => (
            <span key={t} className="-my-2">
              {count(t * top)}
            </span>
          ))}
        </div>
        <span className="h-6" />
      </div>
      <div className="relative flex-1">
        <div className="absolute inset-x-0 flex flex-col justify-between" style={{ height }}>
          {ticks.map((t) => (
            <span key={t} className={`border-t ${t ? 'border-line' : 'border-line-strong'}`} />
          ))}
        </div>
        <ul className="relative flex justify-around">
          {months.map((m) => {
            const row = { ...m, label: `${month(m.month)} ${m.month.slice(0, 4)}` }
            const scale = (n: number) => (n / top) * height
            return (
              <li key={m.month} className="flex-1">
                <button
                  className="group block w-full cursor-default"
                  aria-label={`${row.label}: ${count(m.reports)} reports, ${count(m.serious)} serious`}
                >
                  <span className="flex flex-col items-center justify-end" style={{ height }}>
                    <span className="relative flex w-full max-w-6 flex-col gap-0.5 group-hover:brightness-110">
                      <Tooltip row={row} />
                      <span
                        className="bg-series-1 rounded-t"
                        style={{ height: Math.max(0, scale(m.reports - m.serious) - 2) }}
                      />
                      <span className="bg-series-2" style={{ height: scale(m.serious) }} />
                    </span>
                  </span>
                  <span className="text-muted block h-6 pt-2 text-xs">{month(m.month)}</span>
                </button>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}

/** Ranked bars. `children` renders each label, for example as a link. */
export function RankedBars<T extends Row>({
  rows,
  children,
}: {
  rows: T[]
  children?: (row: T) => ReactNode
}) {
  const top = Math.max(1, ...rows.map((r) => r.reports))
  return (
    <ul className="space-y-1">
      {rows.map((row) => (
        <li
          key={row.label}
          className="group grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] items-center gap-3 py-1"
        >
          <span className="truncate" title={row.label}>
            {children ? children(row) : row.label}
          </span>
          <span className="relative flex items-center gap-2">
            <Tooltip row={row} />
            <span
              className="bg-series-1 h-3 rounded-r group-hover:brightness-110"
              style={{ width: `${(80 * row.reports) / top}%`, minWidth: 2 }}
            />
            <span className="text-muted text-xs tabular-nums">{count(row.reports)}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
