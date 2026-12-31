import { useEffect, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router'

import { Page } from '../components/ui'

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="card scroll-mt-6 space-y-3 leading-relaxed">
      <h2 className="text-lg">{title}</h2>
      {children}
    </section>
  )
}

function Terms({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="space-y-3">
      {items.map(([term, meaning]) => (
        <div key={term} className="sm:grid sm:grid-cols-[13rem_1fr] sm:gap-4">
          <dt className="font-medium">{term}</dt>
          <dd className="text-muted">{meaning}</dd>
        </div>
      ))}
    </dl>
  )
}

const CONTENTS = [
  ['start', 'Where to start'],
  ['data', 'What the data can and cannot tell you'],
  ['signals', 'Reading safety signals'],
  ['groups', 'Reading report groups'],
  ['analysis', 'Reading an analysis'],
]

export function Component() {
  // The page loads on demand, so its sections do not exist yet when the browser looks for them.
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])
  return (
    <Page title="Guide" intro="What each page is for, and what the numbers mean.">
      <nav aria-label="On this page" className="mb-6">
        <ul className="flex flex-wrap gap-x-5 gap-y-2">
          {CONTENTS.map(([id, title]) => (
            <li key={id}>
              <a className="link" href={`#${id}`}>
                {title}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <div className="max-w-4xl space-y-4">
        <Section id="start" title="Where to start">
          <h3 className="font-semibold">If you care for patients</h3>
          <ol className="list-decimal space-y-1 pl-5">
            <li>
              <Link className="link" to="/reports">
                Search reports
              </Link>{' '}
              for the symptom you are seeing, and filter by vaccine and age.
            </li>
            <li>
              Look the pair up in{' '}
              <Link className="link" to="/signals">
                Safety signals
              </Link>{' '}
              to see if it is reported more often than expected.
            </li>
            <li>
              Use{' '}
              <Link className="link" to="/analyze">
                Check a report
              </Link>{' '}
              to compare a description with similar past reports.
            </li>
          </ol>
          <h3 className="pt-2 font-semibold">If you review drug safety</h3>
          <ol className="list-decimal space-y-1 pl-5">
            <li>
              Start with{' '}
              <Link className="link" to="/signals">
                Safety signals
              </Link>{' '}
              for your product. Open a pair to see which checks it passed.
            </li>
            <li>
              Browse{' '}
              <Link className="link" to="/groups">
                Report groups
              </Link>{' '}
              for patterns that no single coded term shows, including handling errors.
            </li>
            <li>
              Use{' '}
              <Link className="link" to="/batches">
                Check many reports
              </Link>{' '}
              to put a pile of narratives in order, most likely serious first.
            </li>
          </ol>
        </Section>

        <Section id="data" title="What the data can and cannot tell you">
          <p>
            VAERS collects reports of health problems after vaccination in the United States. Anyone
            can send one, and nobody checks that the vaccine was the cause.
          </p>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              <strong className="font-semibold">It cannot give a risk.</strong> It does not record
              how many people were vaccinated.
            </li>
            <li>
              <strong className="font-semibold">It misses events and repeats others.</strong> Many
              problems are never reported, and news coverage leads to more reports.
            </li>
            <li>
              <strong className="font-semibold">It can point to something worth studying.</strong>{' '}
              That is its purpose.
            </li>
          </ul>
          <Terms
            items={[
              [
                'Serious',
                'The report says the person died, had a life-threatening event, was hospitalized or kept in hospital longer, was disabled, or that there was a birth defect. A painful but short reaction is not “serious” in this sense.',
              ],
              [
                'Coded symptom',
                'A standard medical term (MedDRA) that VAERS staff assign to each report. This app shows an everyday word next to many of them.',
              ],
              ['Description', 'What the person who sent the report wrote.'],
            ]}
          />
        </Section>

        <Section id="signals" title="Reading safety signals">
          <p>
            A signal means one symptom is named more often in reports about one vaccine than in
            reports about the others. Suppose 2 in 100 reports for vaccine A mention fainting,
            against 1 in 200 for the rest. Fainting is then reported 4 times more often with A.
          </p>
          <p>
            That can happen because of the vaccine, because of who receives it, or because of how it
            is reported. Teenagers faint more after any injection, for example, and some vaccines
            are given mostly to teenagers.
          </p>
          <Terms
            items={[
              ['Reported', 'How many reports name both this vaccine and this symptom.'],
              [
                'Expected',
                'How many there would be if the symptom were as common with this vaccine as it is across all reports.',
              ],
              [
                'Times more often (PRR)',
                'Proportional reporting ratio: the symptom’s share of this vaccine’s reports, divided by its share of all other reports. “Only here” means no other vaccine has it.',
              ],
              [
                'After adjusting for age',
                'A similar ratio (Mantel-Haenszel reporting odds ratio) that compares people of similar ages. If it drops close to 1, age explains the difference.',
              ],
              [
                'IC025',
                'The cautious end of an estimate that shrinks small counts. Above 0 means the excess holds up even then.',
              ],
              [
                'Chi-square',
                'A test of whether the difference could be chance. Thousands of pairs are tested, so some will pass by luck.',
              ],
            ]}
          />
        </Section>

        <Section id="groups" title="Reading report groups">
          <p>
            The computer compares the wording of all descriptions and gathers those that describe
            similar events. Nobody tells it what to look for, so it can bring out patterns you would
            not have searched for.
          </p>
          <p>
            Groups are then sorted into areas by simple keyword rules. The names come from the most
            common coded symptoms. Always read a few typical reports before drawing a conclusion.
          </p>
          <Terms
            items={[
              ['Health effects', 'Symptoms and conditions.'],
              ['Illness despite vaccination', 'The person caught what the vaccine should prevent.'],
              [
                'Handling and dosing errors',
                'Storage, preparation, timing, or the wrong dose, product or person. Usually no harm.',
              ],
              [
                'Needs a closer look',
                'Unclear groups, and error groups where 10% or more of the reports are serious.',
              ],
            ]}
          />
        </Section>

        <Section id="analysis" title="Reading an analysis">
          <Terms
            items={[
              [
                'Probability of serious',
                'How likely it is that VAERS would class such a text as serious. It judges the text only, and only about the first 2,000 characters. It does not know the patient.',
              ],
              [
                'Flagged',
                'The probability is above the cut-off. The cut-off is low on purpose, so expect false alarms: about 1 flag in 4.',
              ],
              [
                'Not flagged',
                'This does not mean the event is harmless. In testing the model missed about 1 serious report in 6.',
              ],
              ['What raised the score', 'The passages whose removal lowers the probability most.'],
            ]}
          />
          <p>
            Do not use the result to diagnose, treat or decide whether to file a report. To report
            an event, go to{' '}
            <a className="link" href="https://vaers.hhs.gov" target="_blank" rel="noreferrer">
              vaers.hhs.gov
            </a>
            .
          </p>
        </Section>
      </div>
    </Page>
  )
}
