import { inferCategory } from './category.js'
import { demoSearch, demoSuggest } from './demo.js'

const BASE = import.meta.env.VITE_API_URL || '/api'

// `vite build --mode demo` produces a site that works without a backend.
export const STATIC_DEMO = import.meta.env.MODE === 'demo'

async function loadSnapshot() {
  return (await import('../demo/responses.json')).default
}

export async function searchProducts(query, region = 'Москва', limit = 10) {
  if (STATIC_DEMO) return demoSearch(await loadSnapshot(), query, region)

  const resp = await fetch(`${BASE}/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, category: inferCategory(query), region, limit }),
  })
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}))
    throw new Error(typeof err.detail === 'string' ? err.detail : `Ошибка сервера: ${resp.status}`)
  }
  return resp.json()
}

export async function fetchDemoMode() {
  if (STATIC_DEMO) return true
  const resp = await fetch(`${BASE}/health`)
  if (!resp.ok) return false
  return Boolean((await resp.json()).demoMode)
}

export async function fetchSuggest(q) {
  if (STATIC_DEMO) return { suggestions: demoSuggest(await loadSnapshot(), q), correctedQuery: '' }

  const params = new URLSearchParams({ q })
  const resp = await fetch(`${BASE}/search/suggest?${params}`)
  if (!resp.ok) return { suggestions: [] }
  const data = await resp.json()
  return {
    suggestions: data.suggestions || [],
    correctedQuery: data.correctedQuery || '',
    normalizedQuery: data.normalizedQuery || '',
    source: data.source || '',
    sourcePolicy: data.sourcePolicy || '',
  }
}
