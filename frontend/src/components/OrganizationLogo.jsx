import { useState } from 'react'

export function OrganizationLogo({ name = 'WKBN', logoUrl = '', size = 'md' }) {
  const [failed, setFailed] = useState(false)
  const initials = (name || 'WKBN')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('') || 'WK'

  if (logoUrl && !failed) {
    return (
      <img
        src={logoUrl}
        alt={`${name} logo`}
        className={`org-logo-img ${size}`}
        onError={() => setFailed(true)}
      />
    )
  }

  return (
    <div className={`org-logo-fallback ${size}`} aria-hidden="true">
      {initials}
    </div>
  )
}
