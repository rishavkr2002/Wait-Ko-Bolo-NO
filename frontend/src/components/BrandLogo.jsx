export function BrandLogo({ compact = false, onClick }) {
  return (
    <button
      type="button"
      className="brand-logo"
      onClick={onClick}
      aria-label="Wait Ko Bolo NO Home"
    >
      <span className="brand-wordmark-badge">WKBN</span>
      {!compact && (
        <span className="brand-text-group">
          <span className="brand-name">Wait Ko Bolo NO</span>
          <span className="brand-tagline">Wait Less. Live More.</span>
        </span>
      )}
    </button>
  )
}
