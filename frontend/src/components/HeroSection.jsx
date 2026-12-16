export function HeroSection({
  user,
  health,
  queues,
  onOpenWorkspace,
  onOpenAuth,
}) {
  const queueCount = user
    ? queues.length
    : (health?.active_queues_count ?? 0)
  const totalWaiting = user
    ? queues.reduce((sum, queue) => sum + (queue.waiting_count || 0), 0)
    : (health?.waiting_tokens_count ?? 0)

  return (
    <section className="hero-section">
      <div className="hero-glow hero-glow-blue" aria-hidden="true" />
      <div className="hero-glow hero-glow-violet" aria-hidden="true" />

      <div className="container hero-grid">
        <div className="hero-copy">
          <div className="hero-badge">
            <span className="hero-badge-dot" />
            WKBN Virtual Queue Platform &middot; Wait Less. Live More.
          </div>

          <h1 className="hero-title">
            Say <span className="gradient-text">NO to Waiting</span> in
            Crowded Physical Lines.
          </h1>

          <p className="hero-description">
            Wait Ko Bolo NO (WKBN) gives clinics, banks, campuses, and service
            centers an intelligent virtual queue engine. Customers claim
            instant digital tokens and track live progress from anywhere while
            teams manage counters effortlessly.
          </p>

          <div className="hero-cta-group">
            <button
              type="button"
              className="btn btn-gradient btn-lg"
              onClick={onOpenWorkspace}
            >
              {user ? 'Open My Queue Workspace' : 'Launch Live Queue Workspace'}
            </button>
            {!user && (
              <button
                type="button"
                className="btn btn-outline-dark btn-lg"
                onClick={() => onOpenAuth('register')}
              >
                Create Organization Account
              </button>
            )}
          </div>

          <div className="hero-metrics-bar">
            <div className="hero-metric">
              <span className="hero-metric-value">{queueCount}</span>
              <span className="hero-metric-label">
                {user ? 'Your Queues' : 'Live Queues'}
              </span>
            </div>
            <div className="hero-metric-divider" />
            <div className="hero-metric">
              <span className="hero-metric-value">{totalWaiting}</span>
              <span className="hero-metric-label">Waiting Customers</span>
            </div>
            <div className="hero-metric-divider" />
            <div className="hero-metric">
              <span className="hero-metric-value">
                {health ? `v${health.version}` : 'Offline'}
              </span>
              <span className="hero-metric-label">
                {health ? 'Django + SQLite' : 'API Status'}
              </span>
            </div>
          </div>
        </div>

        <div className="hero-visual">
          <div className="token-spotlight-card">
            <div className="spotlight-header">
              <span className="spotlight-tag">Live Queue Engine</span>
              <span className={`api-pill ${health ? 'online' : 'offline'}`}>
                <span className="api-dot" />
                {health ? 'Connected' : 'Standby'}
              </span>
            </div>

            <div className="spotlight-token-row">
              <div>
                <div className="spotlight-label">Sample Token Format</div>
                <div className="spotlight-code">WKBN-001</div>
              </div>
              <span className="status-chip serving">Atomic Issuance</span>
            </div>

            <div className="spotlight-stats">
              <div className="spotlight-stat-box">
                <span className="spotlight-label">Service Flow</span>
                <strong className="spotlight-value">Sequential FIFO</strong>
              </div>
              <div className="spotlight-stat-box">
                <span className="spotlight-label">Access Control</span>
                <strong className="spotlight-value">Owner Protected</strong>
              </div>
            </div>

            <div className="spotlight-footer">
              <span>Built on Django REST + React Vite</span>
              <button
                type="button"
                className="link-button"
                onClick={onOpenWorkspace}
              >
                {user ? 'Go to Workspace →' : 'Sign In to Manage →'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
