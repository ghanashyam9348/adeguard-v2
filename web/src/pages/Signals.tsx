import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useCallback } from 'react'
import { Link } from 'react-router'

import { api, unwrap, type Schemas } from '../api/client'
import type { operations } from '../api/schema'
import { DelayedInput, useFilters, VaccineSelect } from '../components/filters'
import { Empty, Field, GuideLink, Loaded, Page } from '../components/ui'
import { count, vaccine } from '../format'
import { plain } from '../plain'

type Query = NonNullable<operations['signals_api_signals_get']['parameters']['query']>

const SIZE = 50
const CATEGORIES = {
  clinical: 'Health problems',
  investigation: 'Tests and measurements',
  product_use: 'Product and dosing errors',
  target_disease: 'The disease itself',
}
const SORTS = {
  ic025: 'Strength of evidence',
  reports: 'Reports',
  serious_reports: 'Serious reports',
  prr: 'Times more often',
}
const ratio = (value: number | null) => (value === null ? '–' : `${value.toFixed(1)}×`)

/** Use the URL's value only if it is one of the known options. */
function choice<T extends string>(
  options: Record<T, string>,
  value: string | null,
  fallback: T,
): T {
  return value !== null && Object.hasOwn(options, value) ? (value as T) : fallback
}

/** Read the first row aloud, so the columns explain themselves. */
function Example({ signal: s }: { signal: Schemas['SignalOut'] }) {
  return (
    <p className="bg-accent-wash mb-4 rounded-lg px-4 py-3 leading-relaxed">
      <strong className="font-semibold">Reading the first row:</strong> {count(s.reports)} reports
      name {s.symptom} with {vaccine(s.vax_type)} vaccines. If the symptom were as common there as
      in all reports, there would be about {s.expected < 1 ? 'one or none' : Math.round(s.expected)}
      .
    </p>
  )
}

export function Component() {
  const { params, set } = useFilters()
  const page = Math.max(0, Math.trunc(Number(params.get('page')) || 0))
  const category = choice(CATEGORIES, params.get('category'), 'clinical')
  const sort = choice(SORTS, params.get('sort'), 'ic025')
  const all = params.get('all') === '1'
  const filter: Query = {
    vax_type: params.get('vax_type') ?? undefined,
    q: params.get('q') ?? undefined,
    category,
    sort,
    only_signals: !all,
    offset: page * SIZE,
    limit: SIZE,
  }
  const query = useQuery({
    queryKey: ['signals', filter],
    queryFn: ({ signal }) => unwrap(api.GET('/api/signals', { params: { query: filter }, signal })),
    placeholderData: keepPreviousData,
  })
  const setText = useCallback((q: string) => set({ q, page: '' }, true), [set])

  return (
    <Page
      title="Safety signals"
      intro={
        <>
          Symptoms named more often in reports about one vaccine than in reports about the others. A
          signal is a reason to look closer. It does not show that the vaccine caused the symptom.{' '}
          <GuideLink to="signals" />
        </>
      }
    >
      <search className="card mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <VaccineSelect
          value={params.get('vax_type') ?? ''}
          onChange={(vax_type) => set({ vax_type, page: '' })}
        />
        <Field label="Symptom contains">
          <DelayedInput
            type="search"
            value={params.get('q') ?? ''}
            onSettle={setText}
            maxLength={100}
            placeholder="e.g. carditis"
          />
        </Field>
        <Field label="Kind of term">
          <select
            className="field"
            value={category}
            onChange={(e) => set({ category: e.target.value, page: '' })}
          >
            {Object.entries(CATEGORIES).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Sort by">
          <select
            className="field"
            value={sort}
            onChange={(e) => set({ sort: e.target.value, page: '' })}
          >
            {Object.entries(SORTS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <label className="col-span-2 flex items-center gap-2 md:col-span-4">
          <input
            type="checkbox"
            checked={all}
            onChange={(e) => set({ all: e.target.checked ? '1' : '', page: '' })}
          />
          Include pairs that are not signals
        </label>
      </search>
      <Loaded query={query}>
        {({ items, total }) =>
          total === 0 ? (
            <Empty>No pairs match.{!all && ' Try including pairs that are not signals.'}</Empty>
          ) : (
            <div className={query.isPlaceholderData ? 'opacity-50' : ''}>
              {items[0] && <Example signal={items[0]} />}
              <div className="card overflow-x-auto p-0">
                <table className="table">
                  <caption className="sr-only">Vaccine and symptom pairs</caption>
                  <thead>
                    <tr>
                      <th>Symptom</th>
                      <th>Vaccine</th>
                      <th className="num">Reported</th>
                      <th className="num">Expected</th>
                      <th className="num">Of these, serious</th>
                      <th className="num">Times more often</th>
                      <th className="num">After adjusting for age</th>
                      {all && <th>Signal</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((s) => (
                      <tr key={`${s.vax_type}/${s.symptom_id}`} className="hover:bg-sunken">
                        <td>
                          <Link
                            className="link font-medium"
                            to={`/signals/${encodeURIComponent(s.vax_type)}/${s.symptom_id}`}
                          >
                            {s.symptom}
                          </Link>
                          {plain(s.symptom) !== s.symptom && (
                            <span className="text-muted block text-xs">{plain(s.symptom)}</span>
                          )}
                        </td>
                        <td>{vaccine(s.vax_type)}</td>
                        <td className="num">{count(s.reports)}</td>
                        <td className="num text-muted">{s.expected.toFixed(1)}</td>
                        <td className="num">{count(s.serious_reports)}</td>
                        <td className="num">{s.prr === null ? 'Only here' : ratio(s.prr)}</td>
                        <td className="num">{ratio(s.ror_age_adjusted)}</td>
                        {all && <td>{s.is_signal ? 'Yes' : 'No'}</td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-3 flex items-center justify-between gap-4">
                <p role="status" className="text-muted">
                  {count(page * SIZE + 1)}–{count(page * SIZE + items.length)} of {count(total)}{' '}
                  pairs
                </p>
                <div className="flex gap-2">
                  <button
                    className="button"
                    disabled={page === 0}
                    onClick={() => set({ page: page > 1 ? String(page - 1) : '' })}
                  >
                    Previous
                  </button>
                  <button
                    className="button"
                    disabled={(page + 1) * SIZE >= total}
                    onClick={() => set({ page: String(page + 1) })}
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          )
        }
      </Loaded>
    </Page>
  )
}
