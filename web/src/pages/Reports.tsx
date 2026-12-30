import { keepPreviousData, useInfiniteQuery, useMutation, useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useLocation } from 'react-router'

import { api, unwrap } from '../api/client'
import type { operations } from '../api/schema'
import { useSignedIn } from '../api/session'
import { DelayedInput, SymptomInput, useFilters, VaccineSelect } from '../components/filters'
import { Empty, ErrorNote, Field, GuideLink, Loaded, Page, SeriousBadge } from '../components/ui'
import { age, count, day, sex } from '../format'
import { groupTitle } from '../plain'
import { clusters } from '../queries'
import { matches } from '../text'

type Filter = NonNullable<operations['export_api_reports_export_csv_get']['parameters']['query']>

/** Read filters from the URL, ignoring anything this page does not know. */
export function readFilter(params: URLSearchParams): Filter {
  const text = (key: string) => params.get(key) ?? undefined
  const number = (key: string) => {
    const value = params.get(key)
    return value && Number.isFinite(Number(value)) ? Number(value) : undefined
  }
  const serious = params.get('serious')
  return {
    q: text('q'),
    vax_type: text('vax_type'),
    symptom: text('symptom'),
    serious: serious === 'true' ? true : serious === 'false' ? false : undefined,
    sex: text('sex'),
    age_min: number('age_min'),
    age_max: number('age_max'),
    received_from: text('received_from'),
    received_to: text('received_to'),
    cluster: number('cluster'),
  }
}

function ExportButton({ filter, disabled }: { filter: Filter; disabled: boolean }) {
  const signedIn = useSignedIn()
  const location = useLocation()
  const download = useMutation({
    mutationFn: async () => {
      // parseAs changes the type of the body, which the generated types cannot know.
      const file: unknown = await unwrap(
        api.GET('/api/reports/export.csv', { params: { query: filter }, parseAs: 'blob' }),
      )
      if (!(file instanceof Blob)) throw new Error('The file could not be read.')
      const link = document.createElement('a')
      link.href = URL.createObjectURL(file)
      link.download = 'vaers-reports.csv'
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
    },
  })
  if (!signedIn) {
    return (
      <Link className="link" to="/login" state={{ from: location.pathname + location.search }}>
        Sign in to export
      </Link>
    )
  }
  return (
    <span className="flex items-center gap-3">
      {download.error && <ErrorNote error={download.error} />}
      <button
        className="button"
        disabled={disabled || download.isPending}
        onClick={() => download.mutate()}
      >
        <Download className="size-4" aria-hidden />
        {download.isPending ? 'Preparing…' : 'Export CSV'}
      </button>
    </span>
  )
}

export function Component() {
  const { params, set, clear } = useFilters()
  const filter = readFilter(params)
  const { data: groups } = useQuery({ ...clusters, enabled: filter.cluster !== undefined })
  const query = useInfiniteQuery({
    queryKey: ['reports', filter],
    queryFn: ({ pageParam, signal }) =>
      unwrap(
        api.GET('/api/reports', { params: { query: { ...filter, cursor: pageParam } }, signal }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    placeholderData: keepPreviousData,
  })
  // Typing replaces the history entry; choosing a filter adds one.
  const setText = useCallback((q: string) => set({ q }, true), [set])
  const value = (key: string) => params.get(key) ?? ''
  const cluster = groups?.find((c) => c.id === filter.cluster)

  return (
    <Page
      title="Search reports"
      intro="Find reports by the words people used, or by vaccine, symptom, age and outcome. Every filter you add narrows the list."
    >
      <search className="card mb-4 block">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <div className="col-span-2">
            <Field label="Words in the description">
              <DelayedInput
                type="search"
                value={value('q')}
                onSettle={setText}
                maxLength={200}
                placeholder="e.g. chest pain"
              />
            </Field>
          </div>
          <VaccineSelect value={value('vax_type')} onChange={(vax_type) => set({ vax_type })} />
          <SymptomInput value={value('symptom')} onChange={(symptom) => set({ symptom })} />
          <Field label="Seriousness">
            <select
              className="field"
              value={value('serious')}
              onChange={(e) => set({ serious: e.target.value })}
            >
              <option value="">All outcomes</option>
              <option value="true">Serious</option>
              <option value="false">Not serious</option>
            </select>
          </Field>
          <Field label="Sex">
            <select
              className="field"
              value={value('sex')}
              onChange={(e) => set({ sex: e.target.value })}
            >
              <option value="">Any</option>
              <option value="F">Female</option>
              <option value="M">Male</option>
            </select>
          </Field>
          <Field label="Age">
            <select
              className="field"
              value={`${value('age_min')}-${value('age_max')}`}
              onChange={(e) => {
                const [age_min = '', age_max = ''] = e.target.value.split('-')
                set({ age_min, age_max })
              }}
            >
              <option value="-">Any</option>
              <option value="0-1.99">Under 2</option>
              <option value="2-11.99">2 to 11</option>
              <option value="12-17.99">12 to 17</option>
              <option value="18-49.99">18 to 49</option>
              <option value="50-64.99">50 to 64</option>
              <option value="65-">65 and over</option>
            </select>
          </Field>
          <Field label="Received from">
            <input
              className="field"
              type="date"
              value={value('received_from')}
              onChange={(e) => set({ received_from: e.target.value })}
            />
          </Field>
        </div>
        <p className="text-muted mt-3 text-xs">
          Tip: put a phrase in quotes, as in "chest pain", and a minus before a word to leave it
          out, as in -covid. <GuideLink to="data">What counts as serious?</GuideLink>
        </p>
        {params.size > 0 && (
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs">
            {filter.cluster !== undefined && (
              <span className="text-muted">
                Report group: {cluster ? groupTitle(cluster.top_symptoms) : filter.cluster}
              </span>
            )}
            <button className="link" onClick={clear}>
              Clear filters
            </button>
          </p>
        )}
      </search>

      <Loaded query={query}>
        {(data) => {
          const reports = data.pages.flatMap((page) => page.items)
          const total = data.pages[0]?.total ?? 0
          return (
            <div className={query.isPlaceholderData ? 'opacity-50' : ''}>
              <div className="mb-3 flex min-h-9 items-center justify-between gap-4">
                <p role="status" className="text-muted">
                  {count(total)} {total === 1 ? 'report' : 'reports'}
                </p>
                <ExportButton filter={filter} disabled={total === 0} />
              </div>
              {total === 0 && <Empty>No reports match. Try fewer filters.</Empty>}
              <ul className="space-y-2">
                {reports.map((report) => (
                  <li key={report.vaers_id} className="card hover:border-line-strong relative p-4">
                    <div className="mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
                      <Link
                        to={`/reports/${report.vaers_id}`}
                        className="font-semibold after:absolute after:inset-0"
                      >
                        #{report.vaers_id}
                      </Link>
                      {report.is_serious && <SeriousBadge />}
                      <span className="text-muted text-xs">
                        {age(report.age_years)} · {sex(report.sex)} · {day(report.received_date)}
                      </span>
                    </div>
                    <p className="line-clamp-2 leading-relaxed break-words">
                      {report.excerpt
                        ? matches(report.excerpt).map((part, i) =>
                            part.match ? (
                              <mark
                                key={i}
                                className="bg-accent-wash text-ink rounded-sm font-medium"
                              >
                                {part.text}
                              </mark>
                            ) : (
                              part.text
                            ),
                          )
                        : 'No description'}
                    </p>
                    <p className="text-muted mt-1.5 truncate text-xs">
                      {report.vaccines.join(' · ')}
                    </p>
                  </li>
                ))}
              </ul>
              {query.hasNextPage && (
                <div className="mt-4 text-center">
                  <button
                    className="button"
                    disabled={query.isFetchingNextPage}
                    onClick={() => query.fetchNextPage()}
                  >
                    {query.isFetchingNextPage ? 'Loading…' : 'Load more'}
                  </button>
                </div>
              )}
            </div>
          )
        }}
      </Loaded>
    </Page>
  )
}
