import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { api, unwrap } from '../api/client'
import { SimilarReports } from '../components/SimilarReports'
import { Loaded, Page, SeriousBadge, Tag } from '../components/ui'
import { age, day, sex } from '../format'
import { plain } from '../plain'

const OUTCOMES = {
  died: 'Died',
  life_threatening: 'Life-threatening',
  hospitalized: 'Hospitalized',
  prolonged_hospitalization: 'Longer hospital stay',
  disabled: 'Disability',
  birth_defect: 'Birth defect',
} as const

export function Component() {
  const vaers_id = Number(useParams().id)
  const params = { params: { path: { vaers_id } } }
  const report = useQuery({
    queryKey: ['report', vaers_id],
    queryFn: () => unwrap(api.GET('/api/reports/{vaers_id}', params)),
  })
  const similar = useQuery({
    queryKey: ['similar', vaers_id],
    queryFn: () => unwrap(api.GET('/api/reports/{vaers_id}/similar', params)),
  })
  return (
    <Page
      title={`Report #${vaers_id}`}
      intro={
        <Link className="link" to="/reports">
          All reports
        </Link>
      }
    >
      <Loaded query={report}>
        {(r) => {
          const outcomes = Object.entries(OUTCOMES).filter(
            ([key]) => r[key as keyof typeof OUTCOMES],
          )
          const facts = [
            ['Person', `${age(r.age_years)}, ${sex(r.sex).toLowerCase()}`],
            ['State', r.state],
            ['Vaccinated', r.vaccinated_date && day(r.vaccinated_date)],
            ['Symptoms began', r.onset_date && day(r.onset_date)],
            ['Days to onset', r.onset_days?.toString()],
            ['Hospital days', r.hospital_days?.toString()],
            ['Recovered', { Y: 'Yes', N: 'No', U: 'Unknown' }[r.recovered ?? '']],
            ['Received', day(r.received_date)],
            ['First received', r.revision > 1 && day(r.first_received_date)],
          ].filter(([, value]) => value)
          const background = [
            ['Medical history', r.medical_history],
            ['Current illness', r.current_illness],
            ['Other medications', r.other_medications],
            ['Allergies', r.allergies],
            ['Lab data', r.lab_data],
          ].filter(([, value]) => value)
          return (
            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <div className="space-y-4">
                <section className="card">
                  {outcomes.length > 0 && (
                    <div className="mb-3 flex flex-wrap gap-2">
                      {outcomes.map(([key, label]) => (
                        <SeriousBadge key={key} label={label} />
                      ))}
                    </div>
                  )}
                  <h2>What was reported</h2>
                  <p className="mt-2 leading-relaxed break-words whitespace-pre-wrap">
                    {r.narrative ?? 'No description.'}
                  </p>
                </section>
                {background.length > 0 && (
                  <section className="card">
                    <h2 className="mb-3">Background</h2>
                    <dl className="space-y-3">
                      {background.map(([label, value]) => (
                        <div key={label as string}>
                          <dt className="text-muted text-xs">{label}</dt>
                          <dd className="break-words whitespace-pre-wrap">{value}</dd>
                        </div>
                      ))}
                    </dl>
                  </section>
                )}
              </div>
              <div className="space-y-4">
                <section className="card">
                  <h2 className="mb-3">Details</h2>
                  <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
                    {facts.map(([label, value]) => (
                      <div key={label as string} className="contents">
                        <dt className="text-muted">{label}</dt>
                        <dd className="text-right">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </section>
                <section className="card">
                  <h2 className="mb-3">Vaccines</h2>
                  <ul className="space-y-2">
                    {r.doses.map((dose, i) => (
                      <li key={i}>
                        {dose.name}
                        <span className="text-muted block text-xs">
                          {[
                            dose.manufacturer,
                            dose.lot && `Lot ${dose.lot}`,
                            dose.dose_series &&
                              dose.dose_series !== 'UNK' &&
                              `Dose ${dose.dose_series}`,
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
                <section className="card">
                  <h2 className="mb-3">Coded symptoms</h2>
                  <ul className="flex flex-wrap gap-1.5">
                    {r.symptom_terms.map((term) => (
                      <li key={term}>
                        <Link
                          to={`/reports?symptom=${encodeURIComponent(term)}`}
                          className="hover:underline"
                        >
                          <Tag>
                            {term}
                            {plain(term) !== term && (
                              <span className="text-muted"> · {plain(term)}</span>
                            )}
                          </Tag>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
                <Loaded query={similar}>{(found) => <SimilarReports reports={found} />}</Loaded>
              </div>
            </div>
          )
        }}
      </Loaded>
    </Page>
  )
}
