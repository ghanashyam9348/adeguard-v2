import { expect, test } from 'vitest'

import { axisEnd } from './components/charts'
import { groupTitle } from './plain'
import { metric } from './pages/Models'
import { groupMatches } from './pages/Groups'
import { readFilter } from './pages/Reports'

test('chart axes hold the data and have whole-number steps', () => {
  for (let max = 0; max < 5000; max++) {
    expect(axisEnd(max)).toBeGreaterThanOrEqual(max)
    expect(axisEnd(max) % 4).toBe(0)
  }
  expect(axisEnd(3306)).toBe(4000)
  expect(axisEnd(10)).toBe(12)
})

test('filters from a hand-edited URL', () => {
  const filter = readFilter(new URLSearchParams('serious=false&age_min=abc&cluster=0&junk=1'))
  expect(filter.serious).toBe(false)
  expect(filter.age_min).toBeUndefined()
  expect(filter.cluster).toBe(0)
  expect(filter).not.toHaveProperty('junk')
})

test('missing metrics are NaN, never a wrong number', () => {
  expect(metric({ test: { recall: 0.8 } }, 'test.recall')).toBe(0.8)
  expect(metric({ test: {} }, 'test.recall.value')).toBeNaN()
})

test('group names are readable', () => {
  const title = (...terms: [string, number][]) =>
    groupTitle(terms.map(([term, share]) => ({ term, share })))
  expect(title(['Pallor', 0.24], ['Dizziness', 0.38], ['Syncope', 0.28], ['Fall', 0.05])).toBe(
    'Dizziness, fainting, paleness',
  )
  expect(title(['No adverse event', 0.9], ['Product storage error', 0.4])).toBe('Storage error')
  expect(title(['Vaccination failure', 0.9], ['Drug ineffective', 0.4])).toBe(
    'Vaccine did not protect',
  )
  expect(title(['Rash', 0.5], ['COVID-19', 0.4], ['SARS-CoV-2 test', 0.3])).toBe('Rash, COVID-19')
  expect(title(['No adverse event', 1])).toBe('No harm reported')
  expect(title()).toBe('')
})

test('groups are found by everyday words, medical terms and vaccines', () => {
  const group = {
    top_symptoms: [{ term: 'Syncope', share: 0.5 }],
    vaccines: [{ vax_type: 'HPV9', share: 0.4, usual_share: 0.1 }],
  } as Parameters<typeof groupMatches>[0]
  for (const text of ['faint', 'SYNCOPE ', 'hpv', '']) expect(groupMatches(group, text)).toBe(true)
  expect(groupMatches(group, 'rash')).toBe(false)
})
