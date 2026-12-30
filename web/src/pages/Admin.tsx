import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, unwrap, type Schemas } from '../api/client'
import { useMe } from '../components/Layout'
import { ErrorNote, Loaded, Page } from '../components/ui'
import { day, time } from '../format'

export function Component() {
  const me = useMe()
  const client = useQueryClient()
  const users = useQuery({
    queryKey: ['users'],
    queryFn: () => unwrap(api.GET('/api/admin/users')),
  })
  const audit = useQuery({
    queryKey: ['audit'],
    queryFn: () => unwrap(api.GET('/api/admin/audit')),
  })
  const change = useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Schemas['UserChange']) =>
      unwrap(api.PATCH('/api/admin/users/{user_id}', { params: { path: { user_id: id } }, body })),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['users'] }),
        client.invalidateQueries({ queryKey: ['audit'] }),
      ]),
  })
  return (
    <Page title="Admin" intro="Accounts and recent activity.">
      {change.error && (
        <div className="mb-4">
          <ErrorNote error={change.error} />
        </div>
      )}
      <h2 className="mb-3">Accounts</h2>
      <Loaded query={users}>
        {(items) => (
          <div className="card mb-8 overflow-x-auto p-0">
            <table className="table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Joined</th>
                  <th>Role</th>
                  <th>Access</th>
                </tr>
              </thead>
              <tbody>
                {items.map((user) => {
                  const own = user.id === me.data?.id
                  return (
                    <tr key={user.id}>
                      <td>
                        {user.email} {own && <span className="text-muted">(you)</span>}
                      </td>
                      <td className="whitespace-nowrap">{day(user.created_at)}</td>
                      <td>
                        <select
                          aria-label={`Role of ${user.email}`}
                          className="field w-28"
                          value={user.role}
                          disabled={own || change.isPending}
                          onChange={(e) =>
                            change.mutate({
                              id: user.id,
                              role: e.target.value as 'analyst' | 'admin',
                            })
                          }
                        >
                          <option value="analyst">Analyst</option>
                          <option value="admin">Admin</option>
                        </select>
                      </td>
                      <td>
                        <button
                          className="button"
                          aria-label={`${user.is_active ? 'Disable' : 'Enable'} ${user.email}`}
                          disabled={own || change.isPending}
                          onClick={() => change.mutate({ id: user.id, is_active: !user.is_active })}
                        >
                          {user.is_active ? 'Disable' : 'Enable'}
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Loaded>
      <h2 className="mb-3">Activity</h2>
      <Loaded query={audit}>
        {(items) => (
          <div className="card overflow-x-auto p-0">
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Account</th>
                  <th>Action</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody>
                {items.map((entry) => (
                  <tr key={entry.id}>
                    <td className="whitespace-nowrap">{time(entry.created_at)}</td>
                    <td>{entry.email ?? 'Unknown'}</td>
                    <td>{entry.action.replaceAll('_', ' ')}</td>
                    <td className="text-muted text-xs break-all">
                      {Object.entries(entry.detail)
                        .map(([key, value]) => `${key}: ${String(value)}`)
                        .join(', ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Loaded>
    </Page>
  )
}
