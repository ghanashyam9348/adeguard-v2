import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { api, unwrap } from '../api/client'
import { Loaded, Page, SeriousBadge, Stat } from '../components/ui'
import { age, count, percent, sex, vaccine } from '../format'
import { ages, KINDS } from '../groups'
import { groupTitle, plain } from '../plain'
import { overview } from '../queries'

/** One labelled bar, with an optional mark for comparison. */
function ShareBar({ share, usual }: { share: number; usual?: number }) {
  return (
    <span className="bg-sunken relative block h-2.5 rounded-r">
      <span
        className="bg-series-1 block h-full rounded-r"
        style={{ width: percent(share, 1), minWidth: 2 }}
      />
      {usual !== undefined && (
        <span className="bg-ink absolute -inset-y-1 w-0.5" style={{ left: percent(usual, 1) }} />
      )}
    </span>
  )
}

export function Component() {
  const cluster_id = Number(useParams().id)
  const query = useQuery({
    queryKey: ['cluster', cluster_id],
    queryFn: () =>
      unwrap(api.GET('/api/clusters/{cluster_id}', { params: { path: { cluster_id } } })),
  })
  const { data: totals } = useQuery(overview)
  const group = query.data
  const usual = totals && totals.serious / totals.reports
  return (
    <Page
      title={group ? groupTitle(group.top_symptoms) : 'Report group'}
      intro={
        <>
          <Link className="link" to={`/groups?view=${group?.kind ?? 'health'}`}>
            {group ? KINDS[group.kind].label : 'All groups'}
          </Link>
          {group && group.area !== KINDS[group.kind].label && ` · ${group.area}`}
        </>
      }
      actions={
        <Link className="button button-primary" to={`/reports?cluster=${cluster_id}`}>
          Read all {group ? count(group.size) : ''} reports
        </Link>
      }
    >
      <Loaded query={query}>
        {(g) => (
          <div className="space-y-4">
            <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <Stat label="Reports" value={count(g.size)} />
              <Stat
                label="Serious"
                value={percent(g.serious_rate)}
                note={usual === undefined ? undefined : `${percent(usual)} across all reports`}
              />
              <Stat
                label="Hospitalized"
                value={count(g.hospitalized)}
                note={`${count(g.deaths)} died, ${count(g.life_threatening)} life-threatening`}
              />
              <Stat
                label="Median age"
                value={g.age_median === null ? 'Unknown' : String(Math.floor(g.age_median))}
                note={[ages(g), g.female_share !== null && `${percent(g.female_share)} female`]
                  .filter(Boolean)
                  .join(', ')}
              />
            </dl>
            <div className="grid items-start gap-4 lg:grid-cols-2">
              <section className="card">
                <h2>What was reported</h2>
                <p className="text-muted mt-0.5 mb-4 text-xs">
                  Share of these reports with each coded symptom. One report can have several.
                </p>
                <ul className="space-y-3">
                  {g.top_symptoms.map((s) => (
                    <li key={s.term}>
                      <span className="mb-1 flex justify-between gap-3">
                        <span>
                          {plain(s.term)}
                          {plain(s.term) !== s.term && (
                            <span className="text-muted text-xs"> {s.term}</span>
                          )}
                        </span>
                        <span className="tabular-nums">{percent(s.share)}</span>
                      </span>
                      <ShareBar share={s.share} />
                    </li>
                  ))}
                </ul>
              </section>
              <section className="card">
                <h2>Vaccines given</h2>
                <p className="text-muted mt-0.5 mb-4 text-xs">
                  The upright mark is that vaccine’s share of all reports. A bar well past its mark
                  means the vaccine is unusually common in this group. That is not proof of a cause.
                </p>
                <ul className="space-y-3">
                  {g.vaccines.slice(0, 6).map((v) => (
                    <li key={v.vax_type}>
                      <span className="mb-1 flex justify-between gap-3">
                        <span>{vaccine(v.vax_type)}</span>
                        <span className="tabular-nums">
                          {percent(v.share)}
                          <span className="text-muted text-xs">
                            {' '}
                            (usually {percent(v.usual_share, v.usual_share < 0.01 ? 1 : 0)})
                          </span>
                        </span>
                      </span>
                      <ShareBar share={v.share} usual={v.usual_share} />
                    </li>
                  ))}
                </ul>
              </section>
            </div>
            <section className="card">
              <h2>Typical reports</h2>
              <p className="text-muted mt-0.5 mb-2 text-xs">
                The reports closest to the middle of the group. Read these to judge what the group
                is really about.
              </p>
              <ul className="divide-line divide-y">
                {g.typical.map((r) => (
                  <li key={r.vaers_id} className="py-3 last:pb-0">
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <Link className="link font-medium" to={`/reports/${r.vaers_id}`}>
                        #{r.vaers_id}
                      </Link>
                      <span className="text-muted text-xs">
                        {age(r.age_years)} · {sex(r.sex)}
                      </span>
                      {r.is_serious && <SeriousBadge />}
                    </p>
                    <p className="mt-1 line-clamp-3 max-w-4xl leading-relaxed break-words">
                      {r.excerpt}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </Loaded>
    </Page>
  )
}
