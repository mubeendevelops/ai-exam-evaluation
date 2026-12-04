import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { components } from '../../api/schema'

export type SearchResults = components['schemas']['SearchOut']

export function useSearch(text: string) {
  const q = text.trim()
  return useQuery({
    queryKey: ['search', q],
    enabled: q.length >= 2 && q.length <= 80,
    queryFn: async () => {
      const { data } = await api.GET('/api/v1/search', { params: { query: { q } } })
      if (!data) throw new Error('search unavailable')
      return data
    },
    staleTime: 30_000,
    retry: false,
  })
}
