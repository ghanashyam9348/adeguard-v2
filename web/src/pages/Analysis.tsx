import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { api, unwrap, type Schemas } from '../api/client'
import { EntityText, EvidenceText } from '../components/AnnotatedText'
import { SimilarReports } from '../components/SimilarReports'
import { ErrorNote, GuideLink, Loaded, Page, ScoreMeter } from '../components/ui'
import { percent, time } from '../format'

/** The findings as two short lists, repeats merged, ready to compare with a case file. */
function Findings({ entities }: { entities: Schemas['EntityOut'][] }) {
  const list = (label: 'ADE' | 'DRUG') => [
    ...new Map(
      entities.filter((e) => e.label === label).map((e) => [e.text.toLowerCase(), e.text]),
    ).values(),
  ]
  const lists = [
    { title: 'Possible reactions', items: list('ADE') },
    { title: 'Drugs and vaccines', items: list('DRUG') },
  ]
  return (
    <section className="card">
      <h2>Mentioned in the text</h2>
      <p className="text-muted mt-0.5 mb-4 text-xs">
        Found automatically, so check for mistakes. A mention does not mean the drug caused the
        reaction, and a symptom the text rules out, as in “denies chest pain”, may still be listed.
      </p>
      <div className="grid gap-5 sm:grid-cols-2">
        {lists.map(({ title, items }) => (
          <div key={title}>
            <h3 className="mb-1.5 font-medium">{title}</h3>
            {items.length === 0 ? (
              <p className="text-muted">None found</p>
            ) : (
              <ul className="list-disc space-y-1 pl-5">
                {items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

const VIEWS = { entities: 'Reactions and drugs found', evidence: 'What raised the score' }

export function Component() {
  const { id = '' } = useParams()
  const [view, setView] = useState<keyof typeof VIEWS>('entities')
  const navigate = useNavigate()
  const client = useQueryClient()
  const params = { params: { path: { analysis_id: id } } }
  const query = useQuery({
    queryKey: ['analysis', id],
    queryFn: () => unwrap(api.GET('/api/analyses/{analysis_id}', params)),
    staleTime: Infinity,
  })
  const remove = useMutation({
    mutationFn: () => unwrap(api.DELETE('/api/analyses/{analysis_id}', params)),
    onSuccess: async () => {
      await navigate('/analyze')
      client.removeQueries({ queryKey: ['analysis', id] })
      void client.invalidateQueries({ queryKey: ['analyses'] })
    },
  })
  return (
    <Page
      title="Result"
      intro={
        <>
          <Link className="link" to="/analyze">
            Check another report
          </Link>
          {query.data && ` · ${time(query.data.created_at)}`}
        </>
      }
      actions={
        <button
          className="button"
          disabled={remove.isPending || !query.data}
          onClick={() => {
            if (window.confirm('Delete this analysis and its text? This cannot be undone.'))
              remove.mutate()
          }}
        >
          <Trash2 className="size-4" aria-hidden /> Delete
        </button>
      }
    >
      {remove.error && <ErrorNote error={remove.error} />}
      <Loaded query={query}>
        {({ narrative, serious_probability: score, result }) => (
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div className="space-y-4">
              <section className="card">
                <div role="group" aria-label="Highlight" className="mb-4 flex flex-wrap gap-2">
                  {Object.entries(VIEWS).map(([key, label]) => (
                    <button
                      key={key}
                      className={`rounded-lg px-3 py-1.5 font-medium ${
                        view === key ? 'bg-accent-wash text-accent' : 'text-muted hover:bg-sunken'
                      }`}
                      aria-pressed={view === key}
                      onClick={() => setView(key as keyof typeof VIEWS)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {view === 'entities' ? (
                  <EntityText text={narrative} entities={result.entities} />
                ) : (
                  <EvidenceText text={narrative} evidence={result.evidence} />
                )}
              </section>
              <Findings entities={result.entities} />
            </div>
            <div className="space-y-4">
              <section className="card">
                <h2 className="text-lg">
                  {result.flagged ? 'This may be a serious event' : 'Not flagged as serious'}
                </h2>
                <p className="mt-1 mb-3 leading-relaxed">
                  {result.flagged
                    ? 'Have a person review it first.'
                    : 'Still read it yourself. The model misses about 1 serious report in 6.'}
                </p>
                <p className="mb-2">
                  <strong className="text-3xl font-semibold tracking-tight">
                    {percent(score)}
                  </strong>{' '}
                  <span className="text-muted">probability of serious</span>
                </p>
                <ScoreMeter score={score} threshold={result.threshold} />
                <p className="text-muted mt-3 text-xs leading-relaxed">
                  “Serious” means death, a threat to life, a hospital stay, disability or a birth
                  defect. The score judges the text only, not the patient.{' '}
                  <GuideLink to="analysis">What does this mean?</GuideLink>
                </p>
              </section>
              <SimilarReports reports={result.similar} />
            </div>
          </div>
        )}
      </Loaded>
    </Page>
  )
}
