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
            centers a modern virtual queue platform. Customers scan a QR code to
            get an instant digital ticket and track their turn live, while your
            team manages counters and queues from one place.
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
                {health ? 'Online' : 'Offline'}
              </span>
              <span className="hero-metric-label">Platform Status</span>
            </div>
          </div>
        </div>

        <div className="hero-visual">
          <div className="token-spotlight-card">
            <div className="spotlight-header">
              <span className="spotlight-tag">Live Queue Desk</span>
              <span className={`api-pill ${health ? 'online' : 'offline'}`}>
                <span className="api-dot" />
                {health ? 'Real-Time Ready' : 'Standby'}
              </span>
            </div>

            <div className="spotlight-token-row">
              <div>
                <div className="spotlight-label">Digital Queue Ticket</div>
                <div className="spotlight-code">WKBN-001</div>
              </div>
              <span className="status-chip serving">Instant Ticket</span>
            </div>

            <div className="spotlight-stats">
              <div className="spotlight-stat-box">
                <span className="spotlight-label">Queue Order</span>
                <strong className="spotlight-value">First-Come, Fair</strong>
              </div>
              <div className="spotlight-stat-box">
                <span className="spotlight-label">Account Security</span>
                <strong className="spotlight-value">Role-Based Access</strong>
              </div>
            </div>

            <div className="spotlight-footer">
              <span>QR Check-In &amp; Live Tracking</span>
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
