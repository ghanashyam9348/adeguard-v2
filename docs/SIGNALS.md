# Safety signals

`adeguard-signals` compares how often each symptom is reported with one vaccine type and with all others.
The formulas are in [`signals.py`](../backend/src/adeguard/signals.py).

**A signal is a reason to look, not a finding.** VAERS does not record how many doses were given, reporting is
voluntary, and publicity changes what gets reported.

## Rule

A pair is flagged when all of these hold:

| Test | Purpose |
|---|---|
| At least 3 reports, PRR >= 2, chi-square >= 4 | The usual screening criteria (Evans et al., 2001) |
| IC025 > 0 | Shrinkage, so small counts need stronger evidence |
| Age-adjusted ROR >= 2 | Removes effects explained by who receives the vaccine |

Age matters: infant irritability after RotaTeq has a PRR of 32, but an age-adjusted ROR of 3.6.

Terms are sorted by keyword rules into clinical, investigation, product use (such as "expired product
administered") and target disease (such as herpes zoster after a shingles vaccine). The API shows clinical terms
by default. These rules replace the official MedDRA hierarchy, which needs a licence.

## Results

4,765 pairs have at least 3 reports. 711 clinical pairs are flagged.

## Check against known reactions

These are reactions I listed as recognised for each vaccine, chosen before looking at the results. All
matching vaccine types with at least 3 reports are shown.

| Vaccine | Reaction | Reports | PRR | Age-adjusted ROR | Flagged |
|---|---|---|---|---|---|
| COVID-19 | Myocarditis | 43 | 28.2 | 27.4 | Yes |
| COVID-19 | Pericarditis | 27 | 17.7 | 15.0 | Yes |
| Rotavirus (RV5) | Intussusception | 9 | 144.4 | 15.0 | Yes |
| Rotavirus (RV1) | Intussusception | 3 | 48.4 | 4.5 | Yes |
| MMR | Febrile convulsion | 14 | 9.8 | 3.8 | Yes |
| DTaP | Febrile convulsion | 6 | 8.1 | 2.1 | Yes |
| HPV | Syncope | 109 | 7.2 | 3.0 | Yes |
| RSV | Guillain-Barre syndrome | 13 | 3.1 | 2.4 | Yes |
| Influenza (FLU3) | Guillain-Barre syndrome | 14 | 2.5 | 3.2 | Yes |
| Varicella | Rash | 73 | 2.2 | 2.3 | Yes |
| DTaP-IPV-Hib | Febrile convulsion | 5 | 10.9 | 1.5 | No |
| DTaP-HepB-IPV | Febrile convulsion | 4 | 8.8 | 1.3 | No |
| MMRV | Febrile convulsion | 5 | 4.4 | 1.6 | No |
| DTaP-IPV | Febrile convulsion | 3 | 3.3 | 0.9 | No |
| Meningococcal B | Syncope | 31 | 3.2 | 0.9 | No |
| Pneumococcal (PNC20) | Injection site pain | 176 | 2.1 | 1.8 | No |
| Shingles | Guillain-Barre syndrome | 26 | 1.8 | 1.2 | No |
| Tdap | Injection site swelling | 83 | 1.3 | 1.2 | No |

10 of 18 are flagged. The misses show the method's limits: a reaction that is common to many vaccines, or to
an age group, does not stand out against the others.

## Limits

- Nothing corrects for testing thousands of pairs, so some flags are chance.
- Vaccines given at the same visit share symptoms. Age adjustment does not separate them.
- "Death" ranks high for COVID-19 vaccines. Reporting rules differ between vaccines and unrelated deaths are
  reported too, so this says nothing about cause.
- Reports copied from the same source are counted separately.
- One year of data, compared with itself.
