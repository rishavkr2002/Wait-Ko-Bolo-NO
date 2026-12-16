const CONFIGURED_PUBLIC_ORIGIN = (
  import.meta.env.VITE_PUBLIC_APP_URL || ''
)
  .trim()
  .replace(/\/+$/, '')

export function getPublicAppOrigin() {
  if (CONFIGURED_PUBLIC_ORIGIN) {
    return CONFIGURED_PUBLIC_ORIGIN
  }
  if (typeof window !== 'undefined' && window.location?.origin) {
    return window.location.origin
  }
  return ''
}

export function buildPublicUrl(path) {
  if (!path) return getPublicAppOrigin()
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${getPublicAppOrigin()}${normalizedPath}`
}

export function parseAppRoute(pathname = '') {
  const clean = pathname.replace(/\/+$/, '') || '/'
  const queueMatch = clean.match(/^\/q\/([A-Za-z0-9_-]+)$/)
  if (queueMatch) {
    return { type: 'public-queue', publicSlug: queueMatch[1] }
  }
  const trackMatch = clean.match(/^\/track\/([A-Za-z0-9-]+)$/)
  if (trackMatch) {
    return { type: 'public-track', trackingToken: trackMatch[1] }
  }
  const displayMatch = clean.match(/^\/display\/([A-Za-z0-9_-]+)$/)
  if (displayMatch) {
    return { type: 'public-display', orgSlug: displayMatch[1] }
  }
  return { type: 'app' }
}

export function navigateToPath(path) {
  if (typeof window === 'undefined') return
  window.history.pushState({}, '', path)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function generateClientRequestId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `wkbn-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`
}
