import { useEffect, useRef, type FormEvent, type KeyboardEvent } from 'react'
import { estimateTokens, MAX_REQUEST_CHARS } from '../../lib/reply'

interface Props {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  busy: boolean
}

const MAX_HEIGHT_PX = 240 // about ten lines, then it scrolls

/**
 * The request box: multi-line, grows with its content, Enter to send and Shift+Enter
 * for a new line, with a live character count (against the backend's limit) and a
 * token estimate.
 */
export function Composer({ value, onChange, onSend, busy }: Props) {
  const box = useRef<HTMLTextAreaElement>(null)
  const chars = value.trim().length
  const over = chars > MAX_REQUEST_CHARS
  const canSend = chars > 0 && !over && !busy

  // Grow to fit the text, up to a limit.
  useEffect(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`
  }, [value])

  // Ready to type again once a reply arrives.
  useEffect(() => {
    if (!busy) box.current?.focus()
  }, [busy])

  function submit(e?: FormEvent) {
    e?.preventDefault()
    if (canSend) onSend()
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter is a new line. Ignore Enter while an IME is composing
    // (e.g. typing Chinese or Japanese), where Enter confirms the composed text.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <>
      <form className="composer" onSubmit={submit}>
        <label htmlFor="composer-input" className="visually-hidden">
          Your message
        </label>
        <textarea
          id="composer-input"
          ref={box}
          rows={2}
          placeholder="Ask for a study plan, a change to it, or a question about your courses"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          aria-describedby="composer-count composer-hint composer-privacy"
          aria-invalid={over || undefined}
        />
        <div className="composer-bar">
          <p id="composer-count" className={`composer-count${over ? ' danger' : ''}`} aria-live="polite">
            <span className="num">
              {chars.toLocaleString()} / {MAX_REQUEST_CHARS.toLocaleString()}
            </span>{' '}
            characters
            <span className="composer-sep" aria-hidden="true">
              ·
            </span>
            ≈ <span className="num">{estimateTokens(value).toLocaleString()}</span> tokens
            {over && <span> · too long, please shorten it</span>}
          </p>
          <p id="composer-hint" className="composer-hint muted">
            Enter to send · Shift+Enter for a new line
          </p>
          <button className="button button-primary" type="submit" disabled={!canSend}>
            {busy ? 'Sending…' : 'Send'}
          </button>
        </div>
      </form>
      <p id="composer-privacy" className="composer-privacy muted">
        Messages are saved to your account and sent to Google’s Gemini API to generate replies, so
        don’t include personal details such as your full name, student ID, contact details or
        health information.
      </p>
    </>
  )
}
