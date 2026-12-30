import { Navigate, Outlet, useLocation, useRouteError, type RouteObject } from 'react-router'

import { useSignedIn } from './api/session'
import { Layout } from './components/Layout'
import { Loading, Page } from './components/ui'

function RequireSignIn() {
  const location = useLocation()
  if (!useSignedIn()) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  return <Outlet />
}

function Crash() {
  console.error(useRouteError())
  return (
    <Page title="Something went wrong">
      <button className="button" onClick={() => window.location.reload()}>
        Reload the page
      </button>
    </Page>
  )
}

const NotFound = () => <Page title="Page not found">There is nothing at this address.</Page>

// Each page is its own download, fetched when first opened.
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    HydrateFallback: Loading,
    children: [
      {
        errorElement: <Crash />,
        children: [
          { index: true, lazy: () => import('./pages/Overview') },
          { path: 'reports', lazy: () => import('./pages/Reports') },
          { path: 'reports/:id', lazy: () => import('./pages/Report') },
          { path: 'signals', lazy: () => import('./pages/Signals') },
          { path: 'signals/:vaccine/:symptom', lazy: () => import('./pages/Signal') },
          { path: 'groups', lazy: () => import('./pages/Groups') },
          { path: 'groups/:id', lazy: () => import('./pages/Group') },
          { path: 'guide', lazy: () => import('./pages/Guide') },
          { path: 'models', lazy: () => import('./pages/Models') },
          { path: 'login', lazy: () => import('./pages/Login') },
          {
            element: <RequireSignIn />,
            children: [
              { path: 'analyze', lazy: () => import('./pages/Analyze') },
              { path: 'analyses/:id', lazy: () => import('./pages/Analysis') },
              { path: 'batches', lazy: () => import('./pages/Batches') },
              { path: 'batches/:id', lazy: () => import('./pages/Batch') },
              { path: 'admin', lazy: () => import('./pages/Admin') },
            ],
          },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
]
