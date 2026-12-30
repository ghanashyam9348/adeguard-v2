import createClient from 'openapi-fetch'

import type { components, paths } from './schema'
import { getToken, refreshToken } from './session'

export type Schemas = components['schemas']

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

/** Add the access token, and if it has expired get a new one and try once more. */
export async function authorizedFetch(request: Request): Promise<Response> {
  const token = getToken()
  if (!token) return fetch(request)
  const retry = request.clone()
  request.headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(request)
  if (response.status !== 401 || !(await refreshToken())) return response
  retry.headers.set('Authorization', `Bearer ${getToken() ?? ''}`)
  return fetch(retry)
}

export const api = createClient<paths>({ baseUrl: window.location.origin, fetch: authorizedFetch })

export function errorMessage(status: number, body: unknown): string {
  const detail =
    typeof body === 'object' && body !== null && 'detail' in body ? body.detail : undefined
  if (status === 429) return 'You have reached the limit for now. Please try again later.'
  if (status >= 500) return 'The server had a problem. Please try again.'
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail.map((d: { msg?: string }) => d.msg).filter(Boolean)
    if (messages.length) return messages.join('. ')
  }
  return 'Something went wrong. Please try again.'
}

/** Turn an openapi-fetch result into data, or throw an error with a message fit to show. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result
  try {
    result = await call
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    throw new ApiError(0, 'Could not reach the server. Check your connection and try again.')
  }
  if (!result.response.ok) {
    throw new ApiError(result.response.status, errorMessage(result.response.status, result.error))
  }
  return result.data as T
}
