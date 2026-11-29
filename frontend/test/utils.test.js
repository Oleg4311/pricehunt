// Run with `npm test` (the built-in Node test runner).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

import { inferCategory } from '../src/utils/category.js'
import { demoSearch, demoSuggest } from '../src/utils/demo.js'
import { safeUrl } from '../src/utils/url.js'

const snapshot = JSON.parse(readFileSync(new URL('../src/demo/responses.json', import.meta.url), 'utf8'))

test('only http links are allowed', () => {
  assert.equal(safeUrl(' https://example.com/a '), 'https://example.com/a')
  assert.equal(safeUrl('javascript:alert(1)'), '')
  assert.equal(safeUrl('data:text/html,x'), '')
  assert.equal(safeUrl(undefined), '')
})

test('category hint', () => {
  assert.equal(inferCategory('Шины 205/55'), 'tires')
  assert.equal(inferCategory('принтер canon'), 'office')
  assert.equal(inferCategory('куртка'), 'clothes')
})

test('static demo answers a known query in the chosen region without changing the snapshot', () => {
  const result = demoSearch(snapshot, '  НОУТБУК ', 'Казань')
  assert.equal(result.demoMode, true)
  assert.equal(result.region, 'Казань')
  assert.ok(result.recommended.length > 0)
  assert.ok(result.recommended.every((item) => item.geo.deliveryRegion === 'Казань'))
  assert.equal(snapshot.responses['ноутбук'].region, 'Москва')
})

test('static demo explains an unknown query', () => {
  assert.throws(() => demoSearch(snapshot, 'велосипед', 'Москва'), /статичное демо/)
})

test('static demo suggestions', () => {
  assert.deepEqual(demoSuggest(snapshot, 'прин'), ['лазерный принтер'])
})
