// Product links come from third-party pages: only http(s) may reach href or window.open.
export function safeUrl(value) {
  if (typeof value !== 'string') return ''
  const url = value.trim()
  return /^https?:\/\//i.test(url) ? url : ''
}
