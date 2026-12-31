import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { api, unwrap, type Schemas } from '../api/client'
import { Loaded, Page } from '../components/ui'
import { count, day, percent } from '../format'

/** Follow a dotted path into a metrics object. Returns NaN if a number is not there. */
export function metric(metrics: unknown, path: string): number {
  let value: unknown = metrics
  for (const key of path.split('.')) {
    value =
      typeof value === 'object' && value !== null
        ? (value as Record<string, unknown>)[key]
        : undefined
  }
  return typeof value === 'number' ? value : NaN
}

function Bars({
  rows,
}: {
  rows: { label: string; value: number; low?: number; high?: number; own?: boolean }[]
}) {
  return (
    <ul className="space-y-2">
      {rows.map(({ label, value, low, high, own }) => (
        <li
          key={label}
          className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)_5.5rem] items-center gap-3"
        >
          <span>{label}</span>
          <span className="bg-sunken relative h-3 rounded-r">
            <span
              className={`block h-3 rounded-r ${own ? 'bg-series-1' : 'bg-quiet'}`}
              style={{ width: percent(value, 1) }}
            />
            {low !== undefined && high !== undefined && (
              <span
                className="bg-ink absolute top-1/2 h-0.5 -translate-y-1/2"
                style={{ left: percent(low, 1), width: percent(high - low, 1) }}
                aria-hidden
              />
            )}
          </span>
          <span className="text-right tabular-nums">
            {value.toFixed(3)}
            {low !== undefined && high !== undefined && (
              <span className="text-muted block text-xs">
                {low.toFixed(3)}–{high.toFixed(3)}
              </span>
            )}
          </span>
        </li>
      ))}
    </ul>
  )
}

function Card({
  title,
  about,
  model,
  children,
}: {
  title: string
  about: string
  model: Schemas['ModelOut']
  children: ReactNode
}) {
  return (
    <section className="card">
      <h2>{title}</h2>
      <p className="text-muted mt-1 mb-5 max-w-3xl leading-relaxed">{about}</p>
      {children}
      <p className="text-muted border-line mt-5 border-t pt-3 text-xs">
        Version {model.version}, registered {day(model.created_at)}
      </p>
    </section>
  )
}

function Facts({ items }: { items: [string, string][] }) {
  return (
    <dl className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt className="text-muted text-xs">{label}</dt>
          <dd className="mt-0.5 text-lg font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

// Results of the alternatives, measured once on the same test sets. Source: ml/reports.
const BASELINE = { averagePrecision: 0.849, ade: 0.485, drug: 0.81 }

export function Component() {
  const query = useQuery({ queryKey: ['models'], queryFn: () => unwrap(api.GET('/api/models')) })
  return (
    <Page
      title="How accurate is it?"
      intro="Each part of the app was tested on data it had not seen, next to a simpler method. Longer bars are better. The thin line shows the 95% confidence interval."
    >
      <Loaded query={query}>
        {(models) => {
          const find = (task: string) => models.find((m) => m.task === task)
          const [serious, ner, search] = [find('seriousness'), find('ner'), find('embedding')]
          const row = (m: Schemas['ModelOut'], label: string, path: string, own = true) => ({
            label,
            own,
            value: metric(m.metrics, `${path}.value`),
            low: metric(m.metrics, `${path}.ci_low`),
            high: metric(m.metrics, `${path}.ci_high`),
          })
          return (
            <div className="space-y-4">
              {serious && (
                <Card
                  title="Spotting serious reports"
                  model={serious}
                  about="Finds about 5 in 6 serious reports, and about 3 in 4 of its flags are right. It estimates from the text alone whether a report is serious. Fine-tuned BioBERT, tested on 2,019 later reports. The score is average precision, where guessing would reach about 0.16."
                >
                  <Bars
                    rows={[
                      row(serious, 'This model', 'test.average_precision'),
                      { label: 'Word counts (TF-IDF)', value: BASELINE.averagePrecision },
                    ]}
                  />
                  <Facts
                    items={[
                      ['Serious reports it finds', percent(metric(serious.metrics, 'test.recall'))],
                      ['Flags that are right', percent(metric(serious.metrics, 'test.precision'))],
                      ['ROC-AUC', metric(serious.metrics, 'test.roc_auc.value').toFixed(3)],
                      ['Brier score', metric(serious.metrics, 'test.brier').toFixed(3)],
                    ]}
                  />
                  <p className="text-muted mt-4 max-w-3xl leading-relaxed">
                    The advantage is smaller on reports written by patients and clinicians: 0.819
                    against 0.811. Reports from drug companies often contain set phrases that give
                    the answer away. The score reads about the first 2,000 characters of a text.
                  </p>
                </Card>
              )}
              {ner && (
                <Card
                  title="Finding reactions and drugs in text"
                  model={ner}
                  about="Very good on published case reports, but not yet measured on hand-checked VAERS reports. It finds mentions of reactions and drugs in text. It was trained and tested on the public ADE Corpus of medical case reports. The score is F1, counting only exact matches. The dictionary looks for phrases seen in the training text."
                >
                  <Bars
                    rows={[
                      row(ner, 'Reactions, this model', 'ade_corpus_test.ADE.exact_f1'),
                      { label: 'Reactions, dictionary lookup', value: BASELINE.ade },
                      row(ner, 'Drugs, this model', 'ade_corpus_test.DRUG.exact_f1'),
                      { label: 'Drugs, dictionary lookup', value: BASELINE.drug },
                    ]}
                  />
                  <Facts
                    items={[
                      [
                        'Coded VAERS terms found',
                        percent(metric(ner.metrics, 'vaers_coded_terms.recall')),
                      ],
                      [
                        'Time per report (CPU)',
                        `${metric(ner.metrics, 'cpu_ms_per_report').toFixed(0)} ms`,
                      ],
                    ]}
                  />
                  <p className="text-muted mt-4 max-w-3xl leading-relaxed">
                    Case reports are more formal than VAERS text, so expect lower scores there. No
                    hand-labelled VAERS test set exists yet. As a rough check, it finds about 3 in 4
                    of the coded symptoms that a report quotes word for word. The dictionary finds
                    half.
                  </p>
                </Card>
              )}
              {search && (
                <Card
                  title="Finding similar reports and groups"
                  model={search}
                  about="Far better than chance, and about as good as matching words. It turns each report into a vector so that similar texts are close together. The score is how much the coded symptoms of the 5 nearest reports overlap with those of the report searched for."
                >
                  <Bars
                    rows={[
                      row(search, 'This model', 'search_symptom_overlap.embedding'),
                      row(search, 'Word counts (TF-IDF)', 'search_symptom_overlap.tfidf', false),
                      row(search, 'Random reports', 'search_symptom_overlap.random', false),
                    ]}
                  />
                  <Facts
                    items={[
                      ['Groups', count(metric(search.metrics, 'clusters.clusters'))],
                      [
                        'Reports in no cluster',
                        percent(metric(search.metrics, 'clusters.unclustered_share')),
                      ],
                    ]}
                  />
                  <p className="text-muted mt-4 max-w-3xl leading-relaxed">
                    On this measure the model does no better than matching words.
                  </p>
                </Card>
              )}
            </div>
          )
        }}
      </Loaded>
    </Page>
  )
}
