import { beforeEach, expect, test, vi } from 'vitest'

import { authorizedFetch, errorMessage } from './client'
import { getToken, refreshToken, setToken } from './session'

const json = (status: number, body: unknown = {}) => new Response(JSON.stringify(body), { status })
const post = () => new Request('http://localhost/api/x', { method: 'POST', body: 'text' })

/** A server that accepts only the token "new", and hands it out on refresh. */
function server(refresh: () => Response) {
  const calls: string[] = []
  vi.stubGlobal('fetch', async (input: string | Request) => {
    if (typeof input === 'string') {
      calls.push('refresh')
      await Promise.resolve()
      return refresh()
    }
    const token = input.headers.get('Authorization')
    calls.push(`${token ?? 'none'} ${await input.text()}`)
    return json(token === 'Bearer new' ? 200 : 401)
  })
  return calls
}

beforeEach(() => setToken('old'))

test('an expired token is replaced once and the request repeated with its body', async () => {
  const calls = server(() => json(200, { access_token: 'new' }))
  expect((await authorizedFetch(post())).status).toBe(200)
  expect(calls).toEqual(['Bearer old text', 'refresh', 'Bearer new text'])
})

test('requests that fail together share one refresh', async () => {
  const calls = server(() => json(200, { access_token: 'new' }))
  await Promise.all([authorizedFetch(post()), authorizedFetch(post()), authorizedFetch(post())])
  expect(calls.filter((c) => c === 'refresh')).toHaveLength(1)
})

test('a refused refresh signs out without looping', async () => {
  const calls = server(() => json(401))
  expect((await authorizedFetch(post())).status).toBe(401)
  expect(calls).toHaveLength(2)
  expect(getToken()).toBeNull()
})

test('a server error during refresh does not sign out', async () => {
  server(() => json(503))
  expect(await refreshToken()).toBe(false)
  expect(getToken()).toBe('old')
})

test('error messages', () => {
  expect(errorMessage(409, { detail: 'Already registered' })).toBe('Already registered')
  expect(errorMessage(422, { detail: [{ msg: 'Too short' }] })).toBe('Too short')
  expect(errorMessage(500, { detail: 'stack trace' })).not.toContain('stack')
  expect(errorMessage(400, undefined)).toBeTruthy()
})
