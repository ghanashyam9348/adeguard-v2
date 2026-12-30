import { useSyncExternalStore } from 'react'

/* The access token lives only in memory, where injected scripts cannot read it from storage. The
   refresh token is an HttpOnly cookie. Only a flag saying "this browser has signed in" is stored,
   which saves visitors who never sign in a failing request. */
const FLAG = 'has-session'
let token: string | null = null
let refreshing: Promise<boolean> | null = null
const listeners = new Set<() => void>()

export const getToken = () => token

export function setToken(next: string | null) {
  token = next
  if (next) localStorage.setItem(FLAG, '1')
  else localStorage.removeItem(FLAG)
  listeners.forEach((notify) => notify())
}

async function requestToken(): Promise<boolean> {
  const response = await fetch('/api/auth/refresh', { method: 'POST' })
  if (response.ok) {
    const body = (await response.json()) as { access_token: string }
    setToken(body.access_token)
    return true
  }
  // Only a refusal ends the session. A server error must not sign anyone out.
  if (response.status === 401) setToken(null)
  return false
}

/** Get a new access token. Callers that arrive together share one request. */
export function refreshToken(): Promise<boolean> {
  refreshing ??= requestToken()
    .catch(() => false)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

export const restoreSession = () =>
  localStorage.getItem(FLAG) ? refreshToken() : Promise.resolve(false)

export const useSignedIn = () =>
  useSyncExternalStore(
    (notify) => {
      listeners.add(notify)
      return () => listeners.delete(notify)
    },
    () => token !== null,
  )
