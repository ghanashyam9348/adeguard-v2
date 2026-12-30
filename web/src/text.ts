export interface Span {
  start: number
  end: number
}

/**
 * Split text into pieces, each with the span that covers it, if any.
 *
 * The API counts characters as Python does, in code points. JavaScript counts UTF-16 units, so one
 * emoji would shift every later highlight. Splitting into code points first avoids that. If spans
 * overlap, the first one wins.
 */
export function segments<T extends Span>(text: string, spans: T[]): { text: string; span?: T }[] {
  const points = Array.from(text)
  const pieces: { text: string; span?: T }[] = []
  let at = 0
  for (const span of [...spans].sort((a, b) => a.start - b.start)) {
    if (span.start < at || span.end <= span.start) continue
    if (span.start > at) pieces.push({ text: points.slice(at, span.start).join('') })
    pieces.push({ text: points.slice(span.start, span.end).join(''), span })
    at = span.end
  }
  if (at < points.length) pieces.push({ text: points.slice(at).join('') })
  return pieces
}

/** Search matches arrive wrapped in U+27E6 and U+27E7. Rendered as text, so markup stays inert. */
export const matches = (excerpt: string) =>
  excerpt
    .split(/(\u27e6[^\u27e7]*\u27e7)/)
    .filter(Boolean)
    .map((part) =>
      part.startsWith('\u27e6')
        ? { text: part.slice(1, -1), match: true }
        : { text: part, match: false },
    )

/** Read narratives from pasted text or a file: a blank line separates one report from the next. */
export const splitNarratives = (text: string) =>
  text
    .split(/\r?\n\s*\r?\n/)
    .map((part) => part.trim())
    .filter(Boolean)
