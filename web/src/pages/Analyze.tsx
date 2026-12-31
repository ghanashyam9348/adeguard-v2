import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { api, unwrap } from '../api/client'
import { Empty, ErrorNote, GuideLink, Loaded, Page, SeriousBadge } from '../components/ui'
import { count, percent, time } from '../format'

const MAX = 10_000
// About 512 tokens, where the seriousness model stops reading. The other models read it all.
const SCORED = 2_000
// Invented for this page; not taken from any report.
const EXAMPLES = {
  'Chest pain': `A 24-year-old man received his second COVID-19 vaccine dose. Two days later he woke with sharp chest pain and shortness of breath. He went to the emergency room, where his troponin was high. He was admitted to hospital for three days and diagnosed with myocarditis. He was treated with ibuprofen and has since recovered.`,
  'Sore arm': `The patient had a sore arm and mild fatigue the day after her flu shot. The injection site was red and slightly swollen. She took acetaminophen and felt normal again after two days.`,
}

export function Component() {
  const [text, setText] = useState('')
  const navigate = useNavigate()
  const client = useQueryClient()
  const history = useQuery({
    queryKey: ['analyses'],
    queryFn: () => unwrap(api.GET('/api/analyses')),
  })
  const analyze = useMutation({
    mutationFn: (narrative: string) => unwrap(api.POST('/api/analyses', { body: { narrative } })),
    onSuccess: (analysis) => {
      client.setQueryData(['analysis', analysis.id], analysis)
      void client.invalidateQueries({ queryKey: ['analyses'] })
      void navigate(`/analyses/${analysis.id}`)
    },
  })
  // The API counts code points, so an emoji is one character here too.
  const length = Array.from(text.trim()).length

  return (
    <Page
      title="Check a report"
      intro={
        <>
          Paste a description of what happened after a vaccine or medicine. You get an estimate of
          how serious it is, the reactions and drugs it mentions, and similar past reports.{' '}
          <GuideLink to="analysis" />
        </>
      }
    >
      <form
        className="card"
        onSubmit={(e) => {
          e.preventDefault()
          analyze.mutate(text)
        }}
      >
        <label htmlFor="narrative" className="font-medium">
          What happened?
        </label>
        <p className="text-muted mt-0.5 mb-2 text-xs">
          Leave out names, dates of birth and anything else that identifies a person. Write in
          English.
        </p>
        <textarea
          id="narrative"
          className="border-line-strong bg-surface min-h-48 w-full rounded-lg border p-3 leading-relaxed"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <p className="flex flex-wrap gap-x-4 text-xs">
            <span className="text-muted">Try an example:</span>
            {Object.entries(EXAMPLES).map(([name, example]) => (
              <button key={name} type="button" className="link" onClick={() => setText(example)}>
                {name}
              </button>
            ))}
          </p>
          <div className="flex items-center gap-4">
            <span
              className={`text-xs ${length > MAX ? 'text-critical font-medium' : 'text-muted'}`}
            >
              {count(length)} / {count(MAX)}
            </span>
            <button
              className="button button-primary"
              disabled={analyze.isPending || length < 10 || length > MAX}
            >
              {analyze.isPending ? 'Checking…' : 'Check this report'}
            </button>
          </div>
        </div>
        {length > SCORED && (
          <p className="text-muted mt-3 text-xs">
            The seriousness score reads only about the first {count(SCORED)} characters, so put the
            most important events first. Reactions, drugs and similar reports use the whole text.
          </p>
        )}
        {analyze.isPending && (
          <p role="status" className="text-muted mt-3 text-xs">
            This usually takes a second or two. Long texts, and the first check after a quiet
            period, can take up to a minute.
          </p>
        )}
        {analyze.error && (
          <div className="mt-3">
            <ErrorNote error={analyze.error} />
          </div>
        )}
      </form>

      <h2 className="mt-8 mb-3">Reports you have checked</h2>
      <Loaded query={history}>
        {(items) =>
          items.length === 0 ? (
            <Empty>Reports you check will appear here. Only you can see them.</Empty>
          ) : (
            <ul className="space-y-2">
              {items.map((a) => (
                <li key={a.id} className="card hover:border-line-strong relative p-4">
                  <Link
                    to={`/analyses/${a.id}`}
                    className="line-clamp-1 font-medium break-words after:absolute after:inset-0"
                  >
                    {a.excerpt}
                  </Link>
                  <p className="text-muted mt-1 flex items-center gap-3 text-xs">
                    {time(a.created_at)} · {percent(a.serious_probability)} probability
                    {a.flagged && <SeriousBadge label="Flagged" />}
                  </p>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </Page>
  )
}
