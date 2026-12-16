import { OrganizationLogo } from './OrganizationLogo'

export function OrganizationDashboard({
  organization,
  queues,
  loadingQueues,
  onNavigateTab,
}) {
  const waitingTotal = queues.reduce(
    (sum, queue) => sum + (queue.waiting_count || 0),
    0
  )

  return (
    <div className="org-dashboard-stack">
      <section className="dark-card org-hero-card">
        <div className="org-hero-top">
          <div className="org-identity">
            <OrganizationLogo
              key={organization.logo_display_url || organization.logo || organization.name}
              name={organization.name}
              logoUrl={organization.logo_display_url || organization.logo}
              size="lg"
            />
            <div>
              <div className="org-badges-row">
                <span className="step-pill">{organization.category}</span>
                <span
                  className={`status-chip ${organization.is_active ? 'open' : 'closed'}`}
                >
                  {organization.is_active ? 'Active' : 'Inactive'}
                </span>
                <span
                  className={`status-chip ${organization.accepting_walkins ? 'serving' : 'paused'}`}
                >
                  {organization.accepting_walkins
                    ? 'Walk-ins Open'
                    : 'Walk-ins Paused'}
                </span>
              </div>
              <h2 className="org-dashboard-name">{organization.name}</h2>
              <p className="org-dashboard-desc">
                {organization.description ||
                  'No business description added yet. Update your business profile to display service details.'}
              </p>
            </div>
          </div>

          <div className="org-hero-actions">
            <button
              type="button"
              className="btn btn-gradient btn-sm"
              onClick={() => onNavigateTab('queues')}
            >
              Manage Queues
            </button>
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={() => onNavigateTab('profile')}
            >
              Edit Profile
            </button>
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={() => onNavigateTab('settings')}
            >
              Settings
            </button>
          </div>
        </div>

        <div className="org-contact-grid">
          <div className="org-contact-cell">
            <span className="metric-k">Business Email</span>
            <strong className="org-contact-val">
              {organization.email || 'Not configured'}
            </strong>
          </div>
          <div className="org-contact-cell">
            <span className="metric-k">Phone Number</span>
            <strong className="org-contact-val">
              {organization.phone || 'Not configured'}
            </strong>
          </div>
          <div className="org-contact-cell">
            <span className="metric-k">Address</span>
            <strong className="org-contact-val">
              {organization.address || 'Not configured'}
            </strong>
          </div>
        </div>
      </section>

      <div className="workspace-kpis">
        <div className="dark-kpi-card">
          <span className="kpi-label">Organization Queues</span>
          <strong className="kpi-value">{queues.length}</strong>
        </div>
        <div className="dark-kpi-card">
          <span className="kpi-label">Waiting Customers</span>
          <strong className="kpi-value">{waitingTotal}</strong>
        </div>
        <div className="dark-kpi-card">
          <span className="kpi-label">Default Service Time</span>
          <strong className="kpi-value">
            {organization.default_avg_service_minutes}m
          </strong>
        </div>
      </div>

      <section className="dark-card">
        <div className="dark-card-header org-section-head">
          <div>
            <h3 className="dark-card-title">
              Queues for {organization.name}
            </h3>
            <p className="dark-card-subtitle">
              Strictly isolated to this organization.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-gradient btn-sm"
            onClick={() => onNavigateTab('queues')}
          >
            Open Queue Board &rarr;
          </button>
        </div>

        {loadingQueues ? (
          <div className="dark-empty-state">Loading organization queues...</div>
        ) : queues.length === 0 ? (
          <div className="dark-empty-state">
            <p style={{ marginBottom: 12 }}>
              <strong>{organization.name}</strong> has no virtual queues yet.
            </p>
            <button
              type="button"
              className="btn btn-gradient btn-sm"
              onClick={() => onNavigateTab('queues')}
            >
              + Create First Queue for {organization.name}
            </button>
          </div>
        ) : (
          <div className="preview-queue-rows">
            {queues.map((queue) => (
              <div key={queue.id} className="preview-queue-row">
                <div>
                  <div className="preview-q-name">{queue.name}</div>
                  <div className="preview-q-meta">
                    Prefix <code>{queue.code_prefix}</code> &middot; Avg{' '}
                    {queue.avg_service_minutes}m
                  </div>
                </div>
                <div className="preview-q-stats">
                  <span>
                    Serving: <strong>{queue.currently_serving || '—'}</strong>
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
      </section>
    </div>
  )
}
