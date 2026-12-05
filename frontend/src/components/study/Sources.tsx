import type { Grounding, Source } from '../../api/types'
import { snippetText } from '../../lib/reply'

/**
 * Shown above a course answer when the backend's grounding check has a concern
 * (backend/grounding.py), so the student reads the caveat before the answer.
 */
export function GroundingNote({ grounding }: { grounding: Grounding }) {
  if (grounding.status === 'grounded') return null
  const tone = grounding.status === 'invalid_citations' ? 'danger' : 'warning'
  return (
    <p className={`grounding-note grounding-${tone}`} role="note">
      {grounding.note}
    </p>
  )
}

interface SourcesProps {
  sources: Source[]
  grounding: Grounding | null
  highlighted: number | null
}

/**
 * The course-material excerpts the answer could cite, numbered as in [Source N]. Open
 * when the answer cites them; collapsed (one line) when it cites none, where the list
 * would only be noise.
 */
export function SourcesList({ sources, grounding, highlighted }: SourcesProps) {
  const cited = new Set(grounding?.cited ?? [])
  const anyCited = sources.some((s) => cited.has(s.n))
  const summary = anyCited
    ? grounding?.status === 'grounded'
      ? 'Based on your course materials'
      : 'Excerpts from your course materials that were given to the assistant'
    : `${sources.length} ${sources.length === 1 ? 'excerpt was' : 'excerpts were'} given to the assistant; none were cited`
  return (
    <details className="sources" aria-label="Sources" open={anyCited}>
      <summary className="sources-head">
        <span className="sources-title">Sources</span>
        <span className="muted">{summary}</span>
      </summary>
      <ol className="sources-list">
        {sources.map((s) => (
          <li
            key={s.n}
            data-source={s.n}
            className={`source${highlighted === s.n ? ' source-flash' : ''}${cited.has(s.n) ? '' : ' source-uncited'}`}
          >
            <span className="source-n num">{s.n}</span>
            <div className="source-body">
              <div className="source-meta">
                <span className="source-file">{s.filename}</span>
                {s.page !== null && <span>p. {s.page}</span>}
                {s.course_code && <span>{s.course_code}</span>}
                {s.relevance !== null && (
                  <span className="num" title="How closely this excerpt matched the question (1.00 = same meaning)">
                    relevance {s.relevance.toFixed(2)}
                  </span>
                )}
                {!cited.has(s.n) && <span>not cited</span>}
              </div>
              <p className="source-snippet">{snippetText(s.snippet)}</p>
            </div>
          </li>
        ))}
      </ol>
    </details>
  )
}
