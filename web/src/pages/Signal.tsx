import { useQuery } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { api, unwrap } from '../api/client'
import { ChartCard, MonthColumns } from '../components/charts'
import { GuideLink, Loaded, Page } from '../components/ui'
import { count, month, vaccine } from '../format'
import { plain } from '../plain'

export function Component() {
  const { vaccine: vax_type = '', symptom = '' } = useParams()
  const symptom_id = Number(symptom)
  const query = useQuery({
    queryKey: ['signal', vax_type, symptom_id],
    queryFn: () =>
      unwrap(
        api.GET('/api/signals/{vax_type}/{symptom_id}', {
          params: { path: { vax_type, symptom_id } },
        }),
      ),
  })
  const signal = query.data?.signal
  return (
    <Page
      title={signal ? `${signal.symptom} with ${vaccine(vax_type)} vaccines` : 'Signal'}
      intro={
        <Link className="link" to="/signals">
          All signals
        </Link>
      }
    >
      <Loaded query={query}>
        {({ signal: s, months, ages }) => {
          const oldest = Math.max(...ages.map((a) => a.reports))
          const checks: [string, string, boolean][] = [
            ['At least 3 reports', count(s.reports), s.reports >= 3],
            [
              'Reported at least 2× as often as with other vaccines (PRR)',
              s.prr === null
                ? 'Never reported with others'
                : `${s.prr.toFixed(1)}× (95% CI ${s.prr_low?.toFixed(1) ?? '–'} to ${s.prr_high?.toFixed(1) ?? '–'})`,
              s.prr === null || s.prr >= 2,
            ],
            [
              'Unlikely to be chance (chi-square of 4 or more)',
              s.chi_square.toFixed(1),
              s.chi_square >= 4,
            ],
            [
              'Holds up when small counts are discounted (IC025 above 0)',
              s.ic025.toFixed(2),
              s.ic025 > 0,
            ],
            [
              'Still at least 2× after adjusting for age (ROR)',
              s.ror_age_adjusted === null ? 'Not available' : `${s.ror_age_adjusted.toFixed(1)}×`,
              s.ror_age_adjusted === null || s.ror_age_adjusted >= 2,
            ],
          ]
          return (
            <div className="space-y-4">
              <section className="card">
                <h2 className="max-w-3xl text-lg leading-snug">
                  {s.is_signal
                    ? `${plain(s.symptom)} is reported more often with ${vaccine(vax_type)} vaccines than with others.`
                    : `${plain(s.symptom)} does not stand out with ${vaccine(vax_type)} vaccines.`}
                </h2>
                <dl className="mt-4 max-w-2xl space-y-2.5">
                  {[
                    { label: 'Reported', value: s.reports, color: 'bg-series-1' },
                    { label: 'Expected', value: s.expected, color: 'bg-quiet' },
                  ].map(({ label, value, color }) => (
                    <div key={label} className="grid grid-cols-[5rem_1fr] items-center gap-3">
                      <dt>{label}</dt>
                      <dd className="flex items-center gap-2">
                        <span
                          className={`h-4 rounded-r ${color}`}
                          style={{
                            width: `${(85 * value) / Math.max(s.reports, s.expected)}%`,
                            minWidth: 2,
                          }}
                        />
                        <strong className="font-semibold">
                          {label === 'Reported' ? count(value) : value.toFixed(1)}
                        </strong>
                      </dd>
                    </div>
                  ))}
                </dl>
                <p className="text-muted mt-4 max-w-3xl leading-relaxed">
                  {count(s.serious_reports)} of the {count(s.reports)} reports are serious.
                  “Expected” is the number there would be if the symptom were as common with this
                  vaccine as across all reports.{' '}
                  <GuideLink to="signals">What do these numbers mean?</GuideLink>
                </p>
              </section>
              <section className="card">
                <h2 className="mb-3">
                  {s.is_signal ? 'The checks it passed' : 'Why it is not a signal'}
                </h2>
                <ul className="divide-line divide-y">
                  {checks.map(([label, value, passed]) => (
                    <li key={label} className="flex items-center gap-3 py-2.5">
                      {passed ? (
                        <Check className="text-good size-4 shrink-0" aria-label="Passed" />
                      ) : (
                        <X className="text-critical size-4 shrink-0" aria-label="Not passed" />
                      )}
                      <span className="flex-1">{label}</span>
                      <span className="text-right tabular-nums">{value}</span>
                    </li>
                  ))}
                </ul>
              </section>
              <div className="grid items-start gap-4 lg:grid-cols-2">
                <ChartCard
                  title="Reports by month"
                  first="Month"
                  legend
                  rows={months.map((m) => ({
                    ...m,
                    label: `${month(m.month)} ${m.month.slice(0, 4)}`,
                  }))}
                >
                  <MonthColumns months={months} />
                </ChartCard>
                <section className="card">
                  <h2 className="mb-4">Reports by age</h2>
                  <ul className="space-y-1">
                    {ages.map((a) => (
                      <li
                        key={a.age}
                        className="grid grid-cols-[4.5rem_1fr] items-center gap-3 py-1"
                      >
                        <span>{a.age.replace('-', '–')}</span>
                        <span className="flex items-center gap-2">
                          <span
                            className={`h-3 rounded-r ${a.age === 'Unknown' ? 'bg-quiet' : 'bg-series-1'}`}
                            style={{ width: `${(85 * a.reports) / oldest}%`, minWidth: 2 }}
                          />
                          <span className="text-muted text-xs tabular-nums">
                            {count(a.reports)}
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
              <p className="text-muted max-w-3xl leading-relaxed">
                VAERS does not record how many doses were given, and what gets reported depends on
                publicity and on reporting rules that differ between vaccines. So these numbers
                compare reports, not risk.
              </p>
              <Link
                className="button"
                to={`/reports?${new URLSearchParams({ vax_type, symptom: s.symptom }).toString()}`}
              >
                Read these {count(s.reports)} reports
              </Link>
            </div>
          )
        }}
      </Loaded>
    </Page>
  )
}
