import { Link } from 'react-router'

import type { Schemas } from '../api/client'
import { percent } from '../format'
import { SeriousBadge } from './ui'

export function SimilarReports({ reports }: { reports: Schemas['SimilarReport'][] }) {
  return (
    <section className="card">
      <h2>Similar reports</h2>
      <p className="text-muted mt-0.5 mb-3 text-xs">Stored VAERS reports closest in meaning.</p>
      <ul className="divide-line divide-y">
        {reports.map((report) => (
          <li key={report.vaers_id} className="py-3 last:pb-0">
            <p className="flex flex-wrap items-center gap-2">
              <Link className="link font-medium" to={`/reports/${report.vaers_id}`}>
                #{report.vaers_id}
              </Link>
              <span className="text-muted text-xs">{percent(report.similarity)} similar</span>
              {report.is_serious && <SeriousBadge />}
            </p>
            <p className="mt-1 line-clamp-2 break-words">{report.excerpt}</p>
            <p className="text-muted mt-1 line-clamp-1 text-xs">{report.symptoms.join(', ')}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}
