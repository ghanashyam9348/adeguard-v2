import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'

import { api, unwrap } from '../api/client'
import { Loaded, Page, SeriousBadge } from '../components/ui'
import { percent, time } from '../format'

export function Component() {
  const { id = '' } = useParams()
  const query = useQuery({
    queryKey: ['batch', id],
    queryFn: () =>
      unwrap(api.GET('/api/batches/{batch_id}', { params: { path: { batch_id: id } } })),
    refetchInterval: ({ state }) =>
      state.data && state.data.done + state.data.failed < state.data.total ? 1000 : false,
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
