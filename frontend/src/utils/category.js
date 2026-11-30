// A hint for the backend, which overrides it when the query has a clear category signal.
export function inferCategory(query) {
  const q = query.toLowerCase()
  if (/шины|резина|покрыш|колеса|\d{3}[ /-]?\d{2}/.test(q)) return 'tires'
  if (/принтер|мфу|сканер|canon|hp|xerox|epson|оргтех/.test(q)) return 'office'
  return 'clothes'
}
