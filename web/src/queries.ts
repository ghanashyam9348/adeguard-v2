import { keepPreviousData, queryOptions } from '@tanstack/react-query'

import { api, unwrap } from './api/client'

/* Queries that several pages share. VAERS data changes only when a new file is loaded. */
const HOUR = 3_600_000

export const overview = queryOptions({
  queryKey: ['overview'],
  queryFn: () => unwrap(api.GET('/api/overview')),
  staleTime: HOUR,
})
export const clusters = queryOptions({
  queryKey: ['clusters'],
  queryFn: () => unwrap(api.GET('/api/clusters')),
  staleTime: HOUR,
})
export const symptoms = (q: string) =>
  queryOptions({
    queryKey: ['symptoms', q],
    queryFn: ({ signal }) => unwrap(api.GET('/api/symptoms', { params: { query: { q } }, signal })),
    enabled: q.length >= 2,
    staleTime: HOUR,
    placeholderData: keepPreviousData,
  })
