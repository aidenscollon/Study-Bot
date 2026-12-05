/**
 * Something could not be loaded: what, why (the server's message), and a way to try
 * again without reloading the page.
 */
export function LoadError({ what, message, onRetry }: { what: string; message: string; onRetry: () => void }) {
  return (
    <div className="load-error" role="alert">
      <p className="form-error">
        Could not load {what}. {message}
      </p>
      <button type="button" className="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}
