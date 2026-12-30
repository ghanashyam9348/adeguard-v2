import type { Schemas } from '../api/client'
import { segments } from '../text'

const KINDS = {
  ADE: { label: 'Reaction', className: 'bg-ade-wash' },
  DRUG: { label: 'Drug or vaccine', className: 'bg-drug-wash' },
}

/** The narrative with the found reactions and drugs marked. */
export function EntityText({ text, entities }: { text: string; entities: Schemas['EntityOut'][] }) {
  return (
    <>
      <p className="leading-loose break-words whitespace-pre-wrap">
        {segments(text, entities).map((piece, i) => {
          if (!piece.span) return piece.text
          const kind = KINDS[piece.span.label]
          return (
            <mark
              key={i}
              className={`text-ink rounded px-1 py-0.5 ${kind.className}`}
              title={`${kind.label}, ${Math.round(100 * piece.span.score)}% confidence`}
            >
              {piece.text}
              <span className="ml-1 align-super text-[0.625rem] font-semibold" aria-hidden>
                {piece.span.label === 'ADE' ? 'R' : 'D'}
              </span>
              <span className="sr-only"> ({kind.label})</span>
            </mark>
          )
        })}
      </p>
      <p className="text-muted mt-4 flex flex-wrap gap-4 text-xs">
        {Object.values(KINDS).map((kind) => (
          <span key={kind.label} className="flex items-center gap-1.5">
            <span className={`text-ink rounded px-1.5 font-semibold ${kind.className}`}>
              {kind.label[0]}
            </span>
            {kind.label}
          </span>
        ))}
        {entities.length === 0 && <span>Nothing was found in this text.</span>}
      </p>
    </>
  )
}

/** The narrative with each passage shaded by how much it raised the score. */
export function EvidenceText({
  text,
  evidence,
}: {
  text: string
  evidence: Schemas['EvidenceOut'][]
}) {
  if (evidence.length === 0) {
    return (
      <>
        <p className="leading-loose break-words whitespace-pre-wrap">{text}</p>
        <p className="text-muted mt-4 text-xs">The text is too short to compare its parts.</p>
      </>
    )
  }
  const strongest = Math.max(...evidence.map((e) => e.effect), 0.05)
  return (
    <>
      <p className="leading-loose break-words whitespace-pre-wrap">
        {segments(text, evidence).map((piece, i) => {
          const effect = piece.span?.effect ?? 0
          const points = Math.round(100 * effect)
          if (points < 1) return piece.text
          return (
            <mark
              key={i}
              className="text-ink rounded px-0.5"
              style={{
                background: `color-mix(in srgb, var(--series-1) ${Math.round((40 * effect) / strongest)}%, transparent)`,
              }}
            >
              {piece.text}
              <span className="text-xs font-semibold"> +{points}</span>
            </mark>
          )
        })}
      </p>
      <p className="text-muted mt-4 text-xs">
        Each number is how many points the probability falls when that passage is removed. This
        explains the model, not the medical cause.
      </p>
    </>
  )
}
