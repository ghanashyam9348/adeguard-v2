import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router'

import { api, unwrap, type Schemas } from '../api/client'
import { count, percent } from '../format'
import { KINDS, type Kind } from '../groups'
import { groupTitle } from '../plain'
import { ClusterCanvas } from './ClusterCanvas'
import { Loaded } from './ui'

export function GroupMap({ groups }: { groups: Schemas['ClusterOut'][] }) {
  const [selected, setSelected] = useState<number | null>(null)
  const map = useQuery({
    queryKey: ['cluster-map'],
    queryFn: () => unwrap(api.GET('/api/clusters/map')),
    staleTime: Infinity,
  })
  const named = useMemo(
    () =>
      new Map(
        groups.map((g) => [
          g.id,
          { title: groupTitle(g.top_symptoms), kind: g.kind, size: g.size },
        ]),
      ),
    [groups],
  )
  const current = groups.find((g) => g.id === selected)
  return (
    <section className="card p-3">
      <div className="p-2">
        <p className="max-w-3xl leading-relaxed">
          Each dot is one report. Dots close together describe similar events. Only closeness
          matters: up, down, left and right mean nothing. Click a dot to see its group.
        </p>
        <ul className="text-muted mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs">
          {(['health', 'protection', 'handling'] as Kind[]).map((kind) => (
            <li key={kind} className="flex items-center gap-2">
              <span className="size-2.5 rounded-full" style={{ background: KINDS[kind].color }} />
              {KINDS[kind].label}
            </li>
          ))}
          <li className="flex items-center gap-2">
            <span className="bg-quiet size-2.5 rounded-full" /> Unclear, or in no group
          </li>
        </ul>
      </div>
      <div
        role="status"
        className="bg-sunken m-2 flex min-h-12 flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-2"
      >
        {current ? (
          <>
            <span>
              <strong className="font-semibold">{groupTitle(current.top_symptoms)}</strong>
              <span className="text-muted">
                {' '}
                · {count(current.size)} reports, {percent(current.serious_rate)} serious
              </span>
            </span>
            <Link className="link font-medium" to={`/groups/${current.id}`}>
              Open this group
            </Link>
          </>
        ) : (
          <span className="text-muted">No group chosen. The biggest groups are named below.</span>
        )}
      </div>
      <Loaded query={map}>
        {(data) => (
          <ClusterCanvas map={data} selected={selected} groups={named} onSelect={setSelected} />
        )}
      </Loaded>
    </section>
  )
}
