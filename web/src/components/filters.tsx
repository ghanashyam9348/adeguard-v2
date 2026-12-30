import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'
import { useSearchParams } from 'react-router'

import { count, vaccine } from '../format'
import { overview, symptoms } from '../queries'
import { Field } from './ui'

/** Filters live in the URL, so a filtered view can be bookmarked, shared and stepped back through. */
export function useFilters() {
  const [params, setParams] = useSearchParams()
  const set = (changes: Record<string, string>, replace = false) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        return next
      },
      { replace, preventScrollReset: true },
    )
  return { params, set, clear: () => setParams({}, { preventScrollReset: true }) }
}

/** A text box that reports its value once the visitor stops typing. */
export function DelayedInput({
  value,
  onSettle,
  ...props
}: { value: string; onSettle: (value: string) => void } & Omit<
  React.ComponentProps<'input'>,
  'value' | 'onChange'
>) {
  const [draft, setDraft] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    // Changed from outside: the back button or "Clear filters".
    setSeen(value)
    if (value !== draft.trim()) setDraft(value)
  }
  useEffect(() => {
    if (draft.trim() === value) return
    const timer = setTimeout(() => onSettle(draft.trim()), 350)
    return () => clearTimeout(timer)
  }, [draft, value, onSettle])
  return (
    <input className="field" {...props} value={draft} onChange={(e) => setDraft(e.target.value)} />
  )
}

export function VaccineSelect({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const { data } = useQuery(overview)
  return (
    <Field label="Vaccine">
      <select className="field" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All vaccines</option>
        {!data && value && <option value={value}>{vaccine(value)}</option>}
        {data?.vaccines.map((v) => (
          <option key={v.name} value={v.name}>
            {vaccine(v.name)} · {count(v.reports)}
          </option>
        ))}
      </select>
    </Field>
  )
}

/** Suggests real MedDRA terms, because the filter needs an exact one. */
export function SymptomInput({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const id = useId()
  const [text, setText] = useState(value)
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    setText(value)
  }
  const { data = [] } = useQuery(symptoms(text.trim()))
  const settle = (next: string) => {
    const term = data.find((t) => t.toLowerCase() === next.trim().toLowerCase())
    if (term && term !== value) onChange(term)
    if (!next.trim() && value) onChange('')
  }
  return (
    <Field label="Symptom (medical term)">
      <input
        className="field"
        list={id}
        value={text}
        placeholder="e.g. Myocarditis"
        onChange={(e) => {
          setText(e.target.value)
          settle(e.target.value)
        }}
        onBlur={() => setText(value)}
      />
      <datalist id={id}>
        {data.map((term) => (
          <option key={term} value={term} />
        ))}
      </datalist>
    </Field>
  )
}
