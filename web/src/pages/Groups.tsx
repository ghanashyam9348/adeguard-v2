import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'

import type { Schemas } from '../api/client'
import { useFilters } from '../components/filters'
import { GroupMap } from '../components/GroupMap'
import { Empty, Field, GuideLink, Loaded, Page, SeriousBadge } from '../components/ui'
import { count, percent, vaccine } from '../format'
import { ages, KINDS, type Kind } from '../groups'
import { groupTitle } from '../plain'
import { clusters } from '../queries'

type Group = Schemas['ClusterOut']

const FIRST = 4 // groups shown in each area before "Show all"
const SORTS = {
  size: { label: 'Most reports', by: (g: Group) => g.size },
  serious: { label: 'Highest share serious', by: (g: Group) => g.serious_rate },
}

function GroupRow({ group }: { group: Group }) {
  const top = group.vaccines[0]
  return (
    <li className="hover:bg-sunken relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-4 px-5 py-3">
      <div className="min-w-0">
        <Link to={`/groups/${group.id}`} className="link font-medium after:absolute after:inset-0">
          {groupTitle(group.top_symptoms)}
        </Link>
        <p className="text-muted mt-0.5 text-xs">
          {[top && `${vaccine(top.vax_type)} vaccine in ${percent(top.share)}`, ages(group)]
            .filter(Boolean)
            .join(' · ')}
        </p>
      </div>
      <div className="flex flex-col items-end gap-1 text-right text-xs">
        <span className="tabular-nums">{count(group.size)} reports</span>
        {group.serious_rate >= 0.2 ? (
          <SeriousBadge label={`${percent(group.serious_rate)} serious`} />
        ) : (
          <span className="text-muted tabular-nums">{percent(group.serious_rate)} serious</span>
        )}
      </div>
    </li>
  )
}

function Area({ name, groups, open }: { name: string; groups: Group[]; open: boolean }) {
  const [all, setAll] = useState(false)
  const shown = all || open ? groups : groups.slice(0, FIRST)
  return (
    <section className="card p-0" aria-label={name}>
      <div className="border-line border-b px-5 py-4">
        <h2>{name}</h2>
        <p className="text-muted mt-0.5 text-xs">
          {count(groups.reduce((sum, g) => sum + g.size, 0))} reports in {groups.length}{' '}
          {groups.length === 1 ? 'group' : 'groups'}
        </p>
      </div>
      <ul className="divide-line divide-y">
        {shown.map((group) => (
          <GroupRow key={group.id} group={group} />
        ))}
      </ul>
      {groups.length > shown.length && (
        <button
          className="link border-line w-full border-t px-5 py-3 text-left text-xs"
          onClick={() => setAll(true)}
        >
          Show all {groups.length} groups
        </button>
      )}
    </section>
  )
}

/** Match both the everyday word and the coded term: "fever" and "pyrexia" find the same groups. */
export function groupMatches(group: Group, text: string): boolean {
  const words = [
    groupTitle(group.top_symptoms),
    ...group.top_symptoms.filter((s) => s.share >= 0.05).map((s) => s.term),
    ...group.vaccines.slice(0, 1).map((v) => vaccine(v.vax_type)),
  ]
  return words.join('\n').toLowerCase().includes(text.trim().toLowerCase())
}

export function Component() {
  const { params, set } = useFilters()
  const [text, setText] = useState('')
  const query = useQuery(clusters)
  const requested = params.get('view') ?? 'health'
  const view =
    requested === 'map' || Object.hasOwn(KINDS, requested) ? (requested as Kind | 'map') : 'health'
  const sort = params.get('sort') === 'serious' ? 'serious' : 'size'
  const tabs = [...(Object.keys(KINDS) as Kind[]), 'map' as const]

  return (
    <Page
      title="Report groups"
      intro={
        <>
          The computer reads every report and puts those that describe the same kind of event
          together. Use this to see what people report without knowing what to search for.{' '}
          <GuideLink to="groups" />
        </>
      }
    >
      <Loaded query={query}>
        {(groups) => {
          const found = groups
            .filter((g) => g.kind === view && groupMatches(g, text))
            .sort((a, b) => SORTS[sort].by(b) - SORTS[sort].by(a))
          // The groups are sorted, so areas appear in the order of their first group.
          const areas = [...new Set(found.map((g) => g.area))].map((name) => ({
            name,
            members: found.filter((g) => g.area === name),
          }))
          return (
            <>
              <nav aria-label="Kind of group" className="mb-4 flex flex-wrap gap-2">
                {tabs.map((tab) => (
                  <button
                    key={tab}
                    aria-pressed={view === tab}
                    onClick={() => set({ view: tab })}
                    className={`rounded-lg border px-3.5 py-2 font-medium ${
                      view === tab
                        ? 'border-accent bg-accent-wash text-accent'
                        : 'border-line bg-surface hover:bg-sunken'
                    }`}
                  >
                    {tab === 'map' ? 'Map' : KINDS[tab].label}
                    {tab !== 'map' && (
                      <span className="ml-2 text-xs font-normal tabular-nums">
                        {groups.filter((g) => g.kind === tab).length}
                      </span>
                    )}
                  </button>
                ))}
              </nav>
              {view === 'map' ? (
                <GroupMap groups={groups} />
              ) : (
                <>
                  <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
                    <p className="text-muted max-w-xl leading-relaxed">{KINDS[view].about}</p>
                    <div className="grid grid-cols-2 gap-3">
                      <Field label="Find a symptom or vaccine">
                        <input
                          className="field"
                          type="search"
                          value={text}
                          placeholder="e.g. fainting"
                          onChange={(e) => setText(e.target.value)}
                        />
                      </Field>
                      <Field label="Order by">
                        <select
                          className="field"
                          value={sort}
                          onChange={(e) => set({ sort: e.target.value })}
                        >
                          {Object.entries(SORTS).map(([key, { label }]) => (
                            <option key={key} value={key}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </Field>
                    </div>
                  </div>
                  {areas.length === 0 && (
                    <Empty>No groups here match. Try another word or another tab.</Empty>
                  )}
                  <div className="columns-1 gap-4 *:mb-4 *:break-inside-avoid lg:columns-2">
                    {areas.map(({ name, members }) => (
                      <Area key={name} name={name} groups={members} open={text.trim() !== ''} />
                    ))}
                  </div>
                </>
              )}
              <p className="text-muted mt-2 text-xs">
                {count(groups.reduce((sum, g) => sum + g.size, 0))} reports are in a group. The rest
                were too different from the others.
              </p>
            </>
          )
        }}
      </Loaded>
    </Page>
  )
}
