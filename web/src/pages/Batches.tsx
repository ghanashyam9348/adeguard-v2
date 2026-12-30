import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { api, unwrap } from '../api/client'
import { Empty, ErrorNote, Loaded, Page } from '../components/ui'
import { time } from '../format'
import { splitNarratives } from '../text'

const MAX = 100

export function Component() {
  const [text, setText] = useState('')
  const navigate = useNavigate()
  const client = useQueryClient()
  const query = useQuery({
    queryKey: ['batches'],
    queryFn: () => unwrap(api.GET('/api/batches')),
    refetchInterval: ({ state }) =>
      state.data?.some((b) => b.done + b.failed < b.total) ? 2000 : false,
  })
  const create = useMutation({
    mutationFn: (narratives: string[]) =>
      unwrap(api.POST('/api/batches', { body: { narratives } })),
    onSuccess: (batch) => {
      void client.invalidateQueries({ queryKey: ['batches'] })
      void navigate(`/batches/${batch.id}`)
    },
  })
  const narratives = splitNarratives(text)
  const bad = narratives.findIndex((n) => {
    const length = Array.from(n).length
    return length < 10 || length > 10_000
  })
  const problem =
    narratives.length > MAX
      ? `A set can hold up to ${MAX} reports. This has ${narratives.length}.`
      : bad >= 0
        ? `Report ${bad + 1} must have between 10 and 10,000 characters.`
        : null

  return (
    <Page
      title="Check many reports"
      intro="Check up to 100 reports at once and get them back in order, most likely serious first. The work runs in the background, so you can leave this page."
    >
      <form
        className="card"
        onSubmit={(e) => {
          e.preventDefault()
          create.mutate(narratives)
        }}
      >
        <label htmlFor="reports" className="font-medium">
          Reports
        </label>
        <p className="text-muted mt-0.5 mb-2 text-xs">
          Put an empty line between reports, or open a text file laid out the same way.
        </p>
        <textarea
          id="reports"
          className="border-line-strong bg-surface min-h-40 w-full rounded-lg border p-3 leading-relaxed"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <input
            type="file"
            accept=".txt,text/plain"
            aria-label="Open a text file"
            className="text-muted text-xs"
            onChange={async (e) => {
              const file = e.target.files?.[0]
              if (file) setText(await file.text())
            }}
          />
          <button
            className="button button-primary"
            disabled={create.isPending || narratives.length === 0 || problem !== null}
          >
            Check {narratives.length || ''} {narratives.length === 1 ? 'report' : 'reports'}
          </button>
        </div>
        {problem && (
          <p role="alert" className="text-critical mt-3 text-xs">
            {problem}
          </p>
        )}
        {create.error && (
          <div className="mt-3">
            <ErrorNote error={create.error} />
          </div>
        )}
      </form>
      <h2 className="mt-8 mb-3">Earlier sets</h2>
      <Loaded query={query}>
        {(batches) =>
          batches.length === 0 ? (
            <Empty>Nothing here yet.</Empty>
          ) : (
            <ul className="space-y-2">
              {batches.map((b) => (
                <li
                  key={b.id}
                  className="card hover:border-line-strong relative flex justify-between gap-4 p-4"
                >
                  <Link
                    to={`/batches/${b.id}`}
                    className="font-medium after:absolute after:inset-0"
                  >
                    {time(b.created_at)}
                  </Link>
                  <span className="text-muted">
                    {b.done} of {b.total} done{b.failed > 0 && `, ${b.failed} failed`}
                  </span>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </Page>
  )
}
