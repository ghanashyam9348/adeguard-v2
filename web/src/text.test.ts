import { expect, test } from 'vitest'

import { matches, segments, splitNarratives } from './text'

const join = (pieces: { text: string }[]) => pieces.map((p) => p.text).join('')

test('spans count code points, as the API does', () => {
  // In Python, "\u{1F600} rash"[2:6] is "rash". In UTF-16 the emoji takes two units.
  const pieces = segments('\u{1F600} rash now', [{ start: 2, end: 6 }])
  expect(pieces.map((p) => p.text)).toEqual(['\u{1F600} ', 'rash', ' now'])
  expect(pieces[1]?.span).toBeDefined()
})

test('no text is lost, whatever the spans', () => {
  const text = 'fever and rash'
  const spans = [
    { start: 10, end: 14 },
    { start: 0, end: 5 },
    { start: 3, end: 9 }, // overlaps
    { start: 6, end: 6 }, // empty
    { start: 12, end: 99 }, // past the end
  ]
  expect(join(segments(text, spans))).toBe(text)
  expect(segments('', [])).toEqual([])
})

test('search matches', () => {
  expect(matches('a \u27e6rash\u27e7 on')).toEqual([
    { text: 'a ', match: false },
    { text: 'rash', match: true },
    { text: ' on', match: false },
  ])
})

test('narratives are separated by blank lines', () => {
  expect(splitNarratives('one\nstill one\r\n \r\n\n two \n\n')).toEqual(['one\nstill one', 'two'])
})
