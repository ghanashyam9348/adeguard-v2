export const count = (n: number) => n.toLocaleString('en-US')
export const percent = (n: number, digits = 0) => `${(100 * n).toFixed(digits)}%`

/** API dates have no time or zone, so format them as UTC to keep the day from shifting. */
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
export const month = (iso: string) =>
  new Date(iso).toLocaleDateString('en-GB', { month: 'short', timeZone: 'UTC' })
export const time = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

export const age = (years: number | null | undefined) =>
  years == null ? 'Age unknown' : years < 1 ? 'Under 1 year' : `${Math.floor(years)} years`
export const sex = (code: string | null | undefined) =>
  code === 'F' ? 'Female' : code === 'M' ? 'Male' : 'Sex unknown'

/** VAERS vaccine codes. Codes not listed here are shown as they are. */
const VACCINES: Record<string, string> = {
  COVID19: 'COVID-19',
  'COVID19-2': 'COVID-19 (bivalent)',
  VARZOS: 'Shingles',
  VARCEL: 'Chickenpox',
  FLU3: 'Influenza (FLU3)',
  FLU4: 'Influenza (FLU4)',
  FLUX: 'Influenza (unknown type)',
  FLUA3: 'Influenza, adjuvanted (FLUA3)',
  FLUC3: 'Influenza, cell-based (FLUC3)',
  FLUR3: 'Influenza, recombinant (FLUR3)',
  PNC20: 'Pneumococcal (PNC20)',
  PNC21: 'Pneumococcal (PNC21)',
  PNC13: 'Pneumococcal (PNC13)',
  PNC15: 'Pneumococcal (PNC15)',
  PPV: 'Pneumococcal (PPV23)',
  TDAP: 'Tdap',
  DTAP: 'DTaP',
  HPV9: 'HPV (9-valent)',
  HEP: 'Hepatitis B',
  HEPA: 'Hepatitis A',
  RV1: 'Rotavirus (RV1)',
  RV5: 'Rotavirus (RV5)',
  MENB: 'Meningococcal B',
  MNQ: 'Meningococcal ACWY',
  UNK: 'Unknown',
}
export const vaccine = (code: string) => VACCINES[code] ?? code
