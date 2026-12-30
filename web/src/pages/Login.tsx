import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Navigate, useLocation } from 'react-router'

import { api, unwrap } from '../api/client'
import { setToken, useSignedIn } from '../api/session'
import { ErrorNote, Field, Page } from '../components/ui'

export function Component() {
  const [creating, setCreating] = useState(false)
  const signedIn = useSignedIn()
  const client = useQueryClient()
  const state = useLocation().state as { from?: string } | null

  const submit = useMutation({
    mutationFn: async (body: { email: string; password: string }) => {
      if (creating) await unwrap(api.POST('/api/auth/register', { body }))
      return unwrap(api.POST('/api/auth/login', { body }))
    },
    onSuccess: (token) => {
      client.removeQueries() // drop anything cached for a previous account
      setToken(token.access_token)
    },
  })

  if (signedIn) return <Navigate to={state?.from ?? '/analyze'} replace />
  return (
    <div className="mx-auto max-w-sm pt-8">
      <Page
        title={creating ? 'Create an account' : 'Sign in'}
        intro="You need an account to check your own reports and to export data. Everything else is open."
      >
        <form
          className="card space-y-4"
          onSubmit={(event) => {
            event.preventDefault()
            const form = new FormData(event.currentTarget)
            submit.mutate({
              email: form.get('email') as string,
              password: form.get('password') as string,
            })
          }}
        >
          <Field label="Email">
            <input className="field" name="email" type="email" autoComplete="username" required />
          </Field>
          <Field label={creating ? 'Password (at least 12 characters)' : 'Password'}>
            <input
              className="field"
              name="password"
              type="password"
              autoComplete={creating ? 'new-password' : 'current-password'}
              minLength={creating ? 12 : undefined}
              required
            />
          </Field>
          {submit.error && <ErrorNote error={submit.error} />}
          <button className="button button-primary w-full" disabled={submit.isPending}>
            {creating ? 'Create account' : 'Sign in'}
          </button>
          <button
            type="button"
            className="link w-full text-center"
            onClick={() => {
              setCreating(!creating)
              submit.reset()
            }}
          >
            {creating ? 'I already have an account' : 'Create an account'}
          </button>
        </form>
      </Page>
    </div>
  )
}
