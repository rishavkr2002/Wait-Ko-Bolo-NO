export function DashboardPreviewSection({
  user,
  queues,
  health,
  onOpenWorkspace,
  onOpenAuth,
}) {
  const queueCount = user
    ? queues.length
    : (health?.active_queues_count ?? 0)
  const totalWaiting = user
    ? queues.reduce((sum, queue) => sum + (queue.waiting_count || 0), 0)
    : (health?.waiting_tokens_count ?? 0)
  const previewQueues = user ? queues.slice(0, 3) : []

  return (
    <section id="dashboard-preview" className="section-block">
      <div className="container">
        <div className="section-header">
          <span className="section-eyebrow">Command Center</span>
          <h2 className="section-title">
            Designed for Operational Clarity at a Glance
          </h2>
          <p className="section-subtitle">
            Monitor active counters, waiting counts, and live token progression
            inside a protected, organization-scoped dark SaaS workspace.
          </p>
        </div>

        <div className="preview-window">
          <div className="preview-window-bar">
            <div className="window-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
            <span className="window-url">wkbn.app / workspace / queues</span>
            <button
              type="button"
              className="btn btn-gradient btn-sm"
              onClick={onOpenWorkspace}
            >
              {user ? 'Open Full Workspace' : 'Sign In for Workspace'}
            </button>
          </div>

          <div className="preview-shell">
            <aside
              className="preview-sidebar"
              aria-label="Dashboard Preview Sidebar"
            >
              <div className="preview-sidebar-brand">
                <span className="brand-wordmark-badge sm">WKBN</span>
                <span>Console</span>
              </div>
              <div className="preview-nav-list">
                <button
                  type="button"
                  className="preview-nav-item active"
                  onClick={onOpenWorkspace}
                >
                  Queue Board
                </button>
                <button
                  type="button"
                  className="preview-nav-item"
                  onClick={onOpenWorkspace}
                >
                  Join &amp; Issue Token
                </button>
                <button
                  type="button"
                  className="preview-nav-item"
                  onClick={onOpenWorkspace}
                >
                  Live Token Tracker
                </button>
              </div>
              <div className="preview-sidebar-foot">
                <span className={`api-pill ${health ? 'online' : 'offline'}`}>
                  <span className="api-dot" />
                  {health ? 'Django API Live' : 'API Offline'}
                </span>
              </div>
            </aside>

            <div className="preview-main">
              <div className="preview-kpi-row">
                <div className="preview-kpi-card">
                  <span className="kpi-label">
                    {user ? 'Your Queues' : 'Active Queues'}
                  </span>
                  <strong className="kpi-value">{queueCount}</strong>
                </div>
                <div className="preview-kpi-card">
                  <span className="kpi-label">Customers Waiting</span>
                  <strong className="kpi-value">{totalWaiting}</strong>
                </div>
                <div className="preview-kpi-card">
                  <span className="kpi-label">Backend Engine</span>
                  <strong className="kpi-value">
                    {health ? 'SQLite OK' : 'Offline'}
                  </strong>
                </div>
              </div>

              <div className="preview-board">
                <div className="preview-board-head">
                  <h3>
                    {user ? 'Your Organization Queue Snapshot' : 'Protected Queue Console'}
                  </h3>
                  <button
                    type="button"
                    className="link-button"
                    onClick={onOpenWorkspace}
                  >
                    {user ? 'Manage Queues →' : 'Sign In →'}
                  </button>
                </div>

                {!user ? (
                  <div className="preview-empty">
                    <p>
                      Sign in or create an organization account to access your
                      protected queue board, create queues, and advance tokens.
                    </p>
                    <div className="preview-empty-actions">
                      <button
                        type="button"
                        className="btn btn-gradient"
                        onClick={() => onOpenAuth('register')}
                      >
                        Create Account
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline-dark"
                        onClick={() => onOpenAuth('login')}
                      >
                        Login
                      </button>
                    </div>
                  </div>
                ) : previewQueues.length === 0 ? (
                  <div className="preview-empty">
                    <p>
                      No queues created for your organization yet. Open the Live
                      Workspace to create your first virtual queue.
                    </p>
                    <button
                      type="button"
                      className="btn btn-outline-dark"
                      onClick={onOpenWorkspace}
                    >
                      Create First Queue
                    </button>
                  </div>
                ) : (
                  <div className="preview-queue-rows">
                    {previewQueues.map((queue) => (
                      <div key={queue.id} className="preview-queue-row">
                        <div>
                          <div className="preview-q-name">{queue.name}</div>
                          <div className="preview-q-meta">
                            {queue.organization_name} &middot; Prefix{' '}
                            <code>{queue.code_prefix}</code>
                          </div>
                        </div>
                        <div className="preview-q-stats">
                          <span>
                            Serving:{' '}
                            <strong>{queue.currently_serving || '—'}</strong>
                          </span>
                          <span>
                            Waiting: <strong>{queue.waiting_count}</strong>
                          </span>
                          <span
                            className={`status-chip ${queue.status.toLowerCase()}`}
                          >
                            {queue.status}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
