import type { Schemas } from './api/client'

export type Kind = Schemas['ClusterOut']['kind']

/** Color follows the kind everywhere: tabs, map and legend. */
export const KINDS: Record<Kind, { label: string; about: string; color: string }> = {
  health: {
    label: 'Health effects',
    about: 'Symptoms and conditions people reported after a vaccine.',
    color: 'var(--series-1)',
  },
  protection: {
    label: 'Illness despite vaccination',
    about: 'People who caught the illness the vaccine is meant to prevent.',
    color: 'var(--series-3)',
  },
  handling: {
    label: 'Handling and dosing errors',
    about:
      'Mistakes in storing, preparing or giving a vaccine. Most of these reports describe no harm.',
    color: 'var(--series-2)',
  },
  mixed: {
    label: 'Needs a closer look',
    about:
      'The computer could not sort these. Some look like dosing errors but include an unusual number of serious reports, so a person should read them.',
    color: 'var(--quiet)',
  },
}

export const ages = (group: { age_low: number | null; age_high: number | null }) => {
  if (group.age_low === null || group.age_high === null) return null
  const [low, high] = [Math.floor(group.age_low), Math.floor(group.age_high)]
  return low === high ? `about age ${low}` : `mostly ages ${low}–${high}`
}
