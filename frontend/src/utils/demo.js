// Static demo: answers come from a snapshot of the backend demo mode (synthetic data).
const key = (query) => String(query || '').toLowerCase().replace(/\s+/g, ' ').trim()

export function demoSearch(snapshot, query, region) {
  const found = snapshot.queries.find((q) => key(q) === key(query))
  if (!found) {
    throw new Error(
      `Это статичное демо: доступны только запросы ${snapshot.queries.map((q) => `«${q}»`).join(', ')}.`,
    )
  }
  const response = structuredClone(snapshot.responses[found])
  response.region = region
  const items = [...Object.values(response.groups).flatMap((g) => g.items), ...response.recommended]
  for (const item of items) {
    item.region = region
    item.geo = { ...item.geo, requestedRegion: region, city: region, deliveryRegion: region }
  }
  return response
}

export function demoSuggest(snapshot, query) {
  return snapshot.queries.filter((q) => key(q).includes(key(query)) && key(q) !== key(query))
}
