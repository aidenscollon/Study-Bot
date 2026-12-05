import { useEffect, useState } from 'react'

// The Markdown renderer (react-markdown, KaTeX) is about 440 kB, so it is a separate
// file, loaded on demand instead of with the rest of the app.
type MarkdownModule = typeof import('./Markdown')

let loaded: MarkdownModule | null = null
let loading: Promise<MarkdownModule> | null = null

function load(): Promise<MarkdownModule> {
  loading ??= import('./Markdown').then(
    (m) => (loaded = m),
    (err: unknown) => {
      loading = null // let a later render try again
      throw err
    },
  )
  return loading
}

/**
 * Start fetching the renderer before any reply is shown (called when the Study page
 * opens), so replies render straight away instead of flashing as raw Markdown.
 */
export function preloadMarkdown(): void {
  void load().catch(() => undefined)
}

/**
 * The renderer module, or null while it loads. Unlike React.lazy, this returns it
 * synchronously once loaded, so a preloaded renderer never shows a fallback.
 */
export function useMarkdownModule(): MarkdownModule | null {
  const [module, setModule] = useState(loaded)
  useEffect(() => {
    if (module) return
    let cancelled = false
    load()
      .then((m) => !cancelled && setModule(m))
      .catch(() => undefined) // stays as plain text
    return () => {
      cancelled = true
    }
  }, [module])
  return module
}
