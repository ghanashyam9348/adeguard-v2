import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { ApiError } from './api/client'
import { restoreSession } from './api/session'
import { Loading } from './components/ui'
import './index.css'
import { routes } from './routes'

const queries = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      refetchOnWindowFocus: false,
      // A refused request will be refused again. Retry only network and server faults.
      retry: (failures, error) =>
        failures < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
})

const root = createRoot(document.getElementById('root') ?? document.body)
root.render(<Loading />)

// Restore the session before the first page, so signed-in visitors never see a login flash.
void restoreSession().then(() => {
  root.render(
    <StrictMode>
      <QueryClientProvider client={queries}>
        <RouterProvider router={createBrowserRouter(routes)} />
      </QueryClientProvider>
    </StrictMode>,
  )
})
