/** Everyday words for common MedDRA terms. Terms not listed are already clear, or stay as coded. */
const PLAIN: Record<string, string> = {
  Pyrexia: 'Fever',
  Syncope: 'Fainting',
  Pallor: 'Paleness',
  Erythema: 'Redness',
  Pruritus: 'Itching',
  Urticaria: 'Hives',
  'Injection site erythema': 'Redness at the injection site',
  'Injection site pruritus': 'Itching at the injection site',
  'Injection site induration': 'Hardness at the injection site',
  'Injection site urticaria': 'Hives at the injection site',
  'Injection site mass': 'Lump at the injection site',
  'Vaccination site erythema': 'Redness at the vaccination site',
  'Rash erythematous': 'Red rash',
  'Rash pruritic': 'Itchy rash',
  'Rash vesicular': 'Blistering rash',
  'Rash papular': 'Bumpy rash',
  'Herpes zoster': 'Shingles',
  'Ophthalmic herpes zoster': 'Shingles of the eye',
  'Herpes zoster oticus': 'Shingles of the ear',
  Varicella: 'Chickenpox',
  'Febrile convulsion': 'Seizure with fever',
  'Pain in extremity': 'Pain in an arm or leg',
  'Peripheral swelling': 'Swelling of an arm or leg',
  'Injected limb mobility decreased': 'Hard to move the injected arm',
  Arthralgia: 'Joint pain',
  Myalgia: 'Muscle pain',
  Dyspnoea: 'Shortness of breath',
  Alopecia: 'Hair loss',
  Hyperhidrosis: 'Heavy sweating',
  Paraesthesia: 'Tingling or numbness',
  Hypoaesthesia: 'Reduced feeling',
  Hypotonia: 'Floppiness',
  Haematochezia: 'Blood in stool',
  Rhinorrhoea: 'Runny nose',
  Cyanosis: 'Blue skin or lips',
  Tinnitus: 'Ringing in the ears',
  Hypoacusis: 'Hearing loss',
  'Deafness unilateral': 'Deafness in one ear',
  'Unresponsive to stimuli': 'Unresponsive',
  Intussusception: 'Bowel blockage (intussusception)',
  'Cerebrovascular accident': 'Stroke',
  'Myocardial infarction': 'Heart attack',
  Myocarditis: 'Heart muscle inflammation (myocarditis)',
  Pericarditis: 'Heart lining inflammation (pericarditis)',
  Thrombosis: 'Blood clot',
  Lymphadenopathy: 'Swollen lymph nodes',
  'Vaccination failure': 'Vaccine did not protect',
  'Drug ineffective': 'Vaccine did not protect',
  'Respiratory syncytial virus infection': 'RSV infection',
  'Respiratory syncytial virus test positive': 'Positive RSV test',
  'SARS-CoV-2 test positive': 'Positive COVID-19 test',
  'SARS-CoV-2 test': 'COVID-19 test',
  'Expired product administered': 'Expired vaccine given',
  'Wrong product administered': 'Wrong vaccine given',
  'Product storage error': 'Storage error',
  'Product preparation error': 'Preparation error',
  'Product preparation issue': 'Preparation problem',
  'Product administered to patient of inappropriate age': 'Wrong age for the vaccine',
  'Product administered at inappropriate site': 'Given at the wrong site',
  'Incorrect route of product administration': 'Given by the wrong route',
  'Incorrect dose administered': 'Wrong dose given',
  Underdose: 'Dose too small',
  'Extra dose administered': 'Extra dose given',
  'Inappropriate schedule of product administration': 'Given at the wrong time',
  'Incomplete course of vaccination': 'Doses missing from the course',
  'Interchange of vaccine products': 'Different brands mixed',
  'No adverse event': 'No harm reported',
  'Unevaluable event': 'Too little information',
}

export const plain = (term: string) => PLAIN[term] ?? term

/** Lower the first letter for use inside a sentence, but leave names and abbreviations alone. */
const inline = (text: string) =>
  /^(.[A-Z]|Guillain|Rheumatoid)/.test(text) ? text : text.charAt(0).toLowerCase() + text.slice(1)

// Tests and treatments say what was done, not what happened. A positive test does say that.
const PROCEDURE =
  /test(?! positive)|echocardiogram|electroencephalogram|audiogram|therapy|puncture|x-ray|autopsy/i

/** A readable name for a group, from the symptoms at least one report in ten has. */
export function groupTitle(symptoms: { term: string; share: number }[]): string {
  const sorted = [...symptoms].sort((a, b) => b.share - a.share)
  const telling = sorted.filter((s) => s.term !== 'No adverse event' && !PROCEDURE.test(s.term))
  const common = telling.filter((s) => s.share >= 0.1)
  const chosen = common.length ? common : telling.slice(0, 1)
  const names = [...new Set((chosen.length ? chosen : sorted).map((s) => plain(s.term)))]
  return names
    .slice(0, 3)
    .map((name, i) => (i === 0 ? name : inline(name)))
    .join(', ')
}
