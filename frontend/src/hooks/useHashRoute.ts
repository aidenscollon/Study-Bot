import { useEffect, useState } from 'react'

export type View = 'study' | 'profile'

function readView(): View {
  return window.location.hash === '#/profile' ? 'profile' : 'study'
}

/**
 * Which page is showing, kept in the URL hash (#/profile) so a refresh or the browser's
 * back button behaves as expected. Two pages don't need a routing library.
 */
export function useHashRoute(): View {
  const [view, setView] = useState<View>(readView)
  useEffect(() => {
    const onChange = () => setView(readView())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return view
}
