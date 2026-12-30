import { useQuery } from '@tanstack/react-query'
import { Activity, FileSearch, Layers, TextSearch } from 'lucide-react'
import { Link } from 'react-router'

import { ChartCard, MonthColumns, RankedBars } from '../components/charts'
import { Loaded, Page, Stat } from '../components/ui'
import { count, day, month, percent, vaccine } from '../format'
import { plain } from '../plain'
import { overview } from '../queries'

const TASKS = [
  {
    to: '/reports',
    icon: FileSearch,
    title: 'Look up a symptom',
    about: 'Find reports by symptom, vaccine, age or words in the text.',
  },
  {
    to: '/signals',
    icon: Activity,
    title: 'Look for safety signals',
    about: 'See which symptoms stand out for a vaccine, and how strong the evidence is.',
  },
  {
    to: '/groups',
    icon: Layers,
    title: 'See common patterns',
    about: 'Browse similar reports, grouped into areas such as fainting or skin reactions.',
  },
  {
    to: '/analyze',
    icon: TextSearch,
    title: 'Check a report',
    about: 'Paste a description to see how serious it looks and find similar cases.',
  },
]

function Tasks() {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {TASKS.map(({ to, icon: Icon, title, about }) => (
        <li key={to} className="card hover:border-accent relative">
          <Icon className="text-accent mb-3 size-5" aria-hidden />
          <Link to={to} className="block text-base font-semibold after:absolute after:inset-0">
            {title}
          </Link>
          <p className="text-muted mt-1 leading-relaxed">{about}</p>
        </li>
      ))}
    </ul>
  )
}

export function Component() {
  const query = useQuery(overview)
  return (
    <Page
      title="What are people reporting after vaccination?"
      intro={
        query.data &&
        `Explore ${count(query.data.reports)} reports sent to VAERS, the US vaccine safety reporting system, from ${day(query.data.first_received)} to ${day(query.data.last_received)}.`
      }
    >
      <Loaded query={query}>
        {(data) => {
          const vaccines = data.vaccines
            .filter((v) => v.name !== 'UNK')
            .slice(0, 12)
            .map((v) => ({ ...v, label: vaccine(v.name) }))
          const symptoms = data.symptoms.slice(0, 12).map((s) => ({ ...s, label: plain(s.name) }))
          return (
            <div className="space-y-4">
              <Tasks />
              <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Stat label="Reports" value={count(data.reports)} />
                <Stat
                  label="Serious"
                  value={count(data.serious)}
                  note={`${percent(data.serious / data.reports)} of reports: death, hospital stay, disability or threat to life`}
                />
                <Stat
                  label="Hospitalized"
                  value={count(data.hospitalized)}
                  note={`${count(data.deaths)} reports of death`}
                />
                <Stat
                  label="Safety signals"
                  value={count(data.signals)}
                  note="Symptoms reported unusually often with one vaccine"
                />
              </dl>
              <ChartCard
                title="Reports by month"
                note={`By the date VAERS first received the report. The data ends on ${day(data.last_received)}.`}
                first="Month"
                legend
                rows={data.months.map((m) => ({
                  ...m,
                  label: `${month(m.month)} ${m.month.slice(0, 4)}`,
                }))}
              >
                <MonthColumns months={data.months} />
              </ChartCard>
              <div className="grid gap-4 lg:grid-cols-2">
                <ChartCard
                  title="Most reported vaccines"
                  note="Counts follow how widely a vaccine is used. They are not a measure of risk."
                  first="Vaccine"
                  rows={vaccines}
                >
                  <RankedBars rows={vaccines}>
                    {(row) => (
                      <Link
                        className="link"
                        to={`/reports?vax_type=${encodeURIComponent(row.name)}`}
                      >
                        {row.label}
                      </Link>
                    )}
                  </RankedBars>
                </ChartCard>
                <ChartCard
                  title="Most reported symptoms"
                  note="Terms assigned by VAERS coders. One report can have several."
                  first="Symptom"
                  rows={symptoms}
                >
                  <RankedBars rows={symptoms}>
                    {(row) => (
                      <Link
                        className="link"
                        to={`/reports?symptom=${encodeURIComponent(row.name)}`}
                      >
                        {row.label}
                      </Link>
                    )}
                  </RankedBars>
                </ChartCard>
              </div>
            </div>
          )
        }}
      </Loaded>
    </Page>
  )
}
