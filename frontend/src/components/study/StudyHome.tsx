import type { Profile } from '../../api/types'

/**
 * Example requests for the empty Study page. They illustrate the three kinds of
 * request the assistant handles (schedule, course question, study advice); they are
 * not saved conversations, and the UI says so.
 */
const EXAMPLES: { category: string; requests: string[] }[] = [
  {
    category: 'Plan your week',
    requests: ['Make me a study plan for this week.', 'Move Tuesday’s session to the evening.'],
  },
  {
    category: 'Understand your courses',
    requests: ['Explain LoRA.', 'What’s the difference between a triglyceride and a phospholipid?'],
  },
  {
    category: 'Study more effectively',
    requests: ['How do I stop procrastinating on long essays?'],
  },
]

/** Shown when no conversation is open. */
export function StudyHome({ profile, onStart, starting }: { profile: Profile; onStart: () => void; starting: boolean }) {
  return (
    <section className="study-home">
      <h2>What would you like to work on, {profile.username}?</h2>
      <p className="study-home-intro">
        Start a new conversation and ask in your own words: about your schedule, your course
        material, or how to study.
      </p>

      <figure className="examples" aria-labelledby="examples-caption">
        <figcaption id="examples-caption" className="examples-caption">
          <span className="examples-label">Examples</span>
          <span className="muted">For illustration only. These aren’t saved conversations.</span>
        </figcaption>
        <dl className="examples-list">
          {EXAMPLES.map(({ category, requests }) => (
            <div key={category}>
              <dt>{category}</dt>
              {requests.map((r) => (
                <dd key={r}>
                  <span className="eg" aria-hidden="true">
                    e.g.
                  </span>
                  <q>{r}</q>
                </dd>
              ))}
            </div>
          ))}
        </dl>
      </figure>

      <div className="study-home-actions">
        <button className="button button-primary" onClick={onStart} disabled={starting}>
          {starting ? 'Starting…' : 'New conversation'}
        </button>
        <p className="muted">
          Schedules are built around your <a href="#/profile">profile and classes</a>.
        </p>
      </div>
    </section>
  )
}
