import { useEffect, useState } from 'react'

/**
 * Which page is showing, kept in the URL hash so a refresh or the browser's back
 * button behaves as expected. Three kinds of page don't need a routing library:
 *   #/            Study, no conversation open
 *   #/c/12        Study, conversation 12 open
 *   #/profile     Profile
 */
export type Route =
  | { view: 'study'; conversationId: number | null }
  | { view: 'profile' }

export function parseHash(hash: string): Route {
  if (hash === '#/profile') return { view: 'profile' }
  const match = /^#\/c\/(\d+)$/.exec(hash)
  return { view: 'study', conversationId: match ? Number(match[1]) : null }
}

export function conversationHref(conversationId: number): string {
  return `#/c/${conversationId}`
}

export function navigate(href: string): void {
  window.location.hash = href.replace(/^#/, '')
}

export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash))
  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash))
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
