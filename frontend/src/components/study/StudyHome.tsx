import type { Profile } from '../../api/types'

/** Shown when no conversation is open. */
export function StudyHome({ profile, onStart, starting }: { profile: Profile; onStart: () => void; starting: boolean }) {
  return (
    <section className="study-home">
      <h2>What would you like to work on, {profile.username}?</h2>
      <dl className="examples">
        <div>
          <dt>Plan</dt>
          <dd>“Make me a study plan for this week.” “Move Tuesday’s session to the evening.”</dd>
        </div>
        <div>
          <dt>Understand</dt>
          <dd>“Explain LoRA.” “What’s the difference between a triglyceride and a phospholipid?”</dd>
        </div>
        <div>
          <dt>Improve</dt>
          <dd>“How do I stop procrastinating on long essays?”</dd>
        </div>
      </dl>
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
