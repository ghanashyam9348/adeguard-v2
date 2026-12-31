import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { api, unwrap } from '../api/client'
import { ErrorNote, Loaded, Page, SeriousBadge } from '../components/ui'
import { percent, time } from '../format'

export function Component() {
  const { id = '' } = useParams()
  const client = useQueryClient()
  const query = useQuery({
    queryKey: ['batch', id],
    queryFn: () =>
      unwrap(api.GET('/api/batches/{batch_id}', { params: { path: { batch_id: id } } })),
  })
  // The server has no process of its own for this: it works for a few seconds each time we ask.
  const unfinished = query.data && query.data.done + query.data.failed < query.data.total
  const work = useQuery({
    queryKey: ['batch-work', id],
    enabled: unfinished === true,
    gcTime: 0,
    queryFn: async () => {
      await unwrap(api.POST('/api/batches/{batch_id}/work', { params: { path: { batch_id: id } } }))
      await client.invalidateQueries({ queryKey: ['batch', id] })
      return true
    },
    refetchInterval: ({ state }) => (state.error ? false : 500),
    refetchIntervalInBackground: true,
  })
  return (
    <Page
      title="Results, most likely serious first"
      intro={
        <>
          <Link className="link" to="/batches">
            All sets
          </Link>
          {query.data && ` · ${time(query.data.created_at)}`}
        </>
      }
    >
      <Loaded query={query}>
        {(batch) => {
          // Most likely serious first; anything without a score goes last.
          const items = [...batch.items].sort(
            (a, b) =>
              (b.serious_probability ?? -1) - (a.serious_probability ?? -1) ||
              a.position - b.position,
          )
          const finished = batch.done + batch.failed
          return (
            <>
              <div className="card mb-4">
                <p role="status" className="mb-2">
                  {finished} of {batch.total} processed
                  {batch.failed > 0 && `, ${batch.failed} failed`}
                </p>
                {finished < batch.total && !work.error && (
                  <p className="text-muted mb-2 text-xs">
                    Keep this page open. If you leave, the rest is processed when you come back.
                  </p>
                )}
                {work.error && (
                  <div className="mb-3 space-y-2">
                    <ErrorNote error={work.error} />
                    <button className="button" onClick={() => void work.refetch()}>
                      Continue
                    </button>
                  </div>
                )}
                <div className="bg-track h-2 overflow-hidden rounded-full" aria-hidden>
                  <div
                    className="bg-series-1 h-full rounded-full transition-[width]"
                    style={{ width: `${(100 * finished) / batch.total}%` }}
                  />
                </div>
              </div>
              <div className="card overflow-x-auto p-0">
                <table className="table">
                  <thead>
                    <tr>
                      <th className="num">No.</th>
                      <th>Report</th>
                      <th className="num">Probability of serious</th>
                      <th>Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) => (
                      <tr key={item.position}>
                        <td className="num text-muted">{item.position}</td>
                        <td className="min-w-64">
                          {item.analysis_id ? (
                            <Link className="link" to={`/analyses/${item.analysis_id}`}>
                              {item.excerpt}
                            </Link>
                          ) : (
                            item.excerpt
                          )}
                        </td>
                        <td className="num">
                          {item.serious_probability === null
                            ? '–'
                            : percent(item.serious_probability)}
                        </td>
                        <td className="whitespace-nowrap">
                          {item.status === 'pending' && <span className="text-muted">Waiting</span>}
                          {item.status === 'failed' && (
                            <span className="text-critical">Failed</span>
                          )}
                          {item.flagged === true && <SeriousBadge label="Flagged" />}
                          {item.flagged === false && 'Not flagged'}
                          {item.status === 'done' && item.flagged === null && (
                            <span className="text-muted">Deleted</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )
        }}
      </Loaded>
    </Page>
  )
}
