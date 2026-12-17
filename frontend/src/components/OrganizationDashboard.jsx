import { useState } from 'react'
import { navigateToPath } from '../utils/publicUrl'
import { OrganizationLogo } from './OrganizationLogo'
import { QrCodeCard } from './QrCodeCard'

export function OrganizationDashboard({
  organization,
  queues,
  counters = [],
  notifications = null,
  loadingQueues,
  onNavigateTab,
}) {
  const [qrQueueId, setQrQueueId] = useState(null)
  const isOwner = organization.access_role === 'OWNER'
  const waitingTotal = queues.reduce(
    (sum, queue) => sum + (queue.waiting_count || 0),
    0
  )
  const activeCounterCount = counters.filter((c) => c.is_active).length
  const displayPath =
    organization.public_display_path || `/display/${organization.slug}`

  return (
    <div className="org-dashboard-stack">
      <section className="dark-card org-hero-card">
        <div className="org-hero-top">
          <div className="org-identity">
            <OrganizationLogo
              key={
                organization.logo_display_url ||
                organization.logo ||
                organization.name
              }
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
                <span className="status-chip open">
                  Role: {organization.access_role || 'OWNER'}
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
              onClick={() => navigateToPath(displayPath)}
            >
              Display Board
            </button>
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={() => onNavigateTab('counters')}
            >
              Counters
            </button>
            {isOwner && (
              <>
                <button
                  type="button"
                  className="btn btn-outline-dark btn-sm"
                  onClick={() => onNavigateTab('analytics')}
                >
                  Analytics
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
              </>
            )}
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

      <div className="workspace-kpis workspace-kpis-4">
        <div className="dark-kpi-card">
          <span className="kpi-label">Organization Queues</span>
          <strong className="kpi-value">{queues.length}</strong>
        </div>
        <div className="dark-kpi-card">
          <span className="kpi-label">Active Counters</span>
          <strong className="kpi-value">
            {activeCounterCount} / {counters.length}
          </strong>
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
              Service Counters ({counters.length})
            </h3>
            <p className="dark-card-subtitle">
              Active counters increase parallel service capacity and lower
              approximate wait times.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline-dark btn-sm"
            onClick={() => onNavigateTab('counters')}
          >
            Manage Counters &rarr;
          </button>
        </div>

        {counters.length === 0 ? (
          <div className="dark-empty-state">
            No service counters created yet. Add counters to route queues and
            assign staff.
          </div>
        ) : (
          <div className="preview-queue-rows">
            {counters.map((counter) => (
              <div key={counter.id} className="preview-queue-row">
                <div>
                  <div className="preview-q-name">{counter.name}</div>
                  <div className="preview-q-meta">
                    {counter.description || 'Service desk'} &middot;{' '}
                    {counter.queue_count} queue(s)
                  </div>
                </div>
                <div className="preview-q-stats">
                  <span>
                    Active Tokens: <strong>{counter.active_tokens_count}</strong>
                  </span>
                  <span>
                    Staff: <strong>{counter.assigned_staff_count}</strong>
                  </span>
                  <span
                    className={`status-chip ${counter.is_active ? 'open' : 'closed'}`}
                  >
                    {counter.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="dark-card">
        <div className="dark-card-header org-section-head">
          <div>
            <h3 className="dark-card-title">
              Queues for {organization.name}
            </h3>
            <p className="dark-card-subtitle">
              Wait times shown are approximate based on current queue depth and
              active counters.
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
              <div key={queue.id} className="dark-queue-item">
                <div className="preview-queue-row" style={{ border: 'none', padding: 0, background: 'transparent' }}>
                  <div>
                    <div className="preview-q-name">{queue.name}</div>
                    <div className="preview-q-meta">
                      Prefix <code>{queue.code_prefix}</code> &middot;{' '}
                      {queue.counter_name || 'All Active Counters'} &middot; Avg{' '}
                      {queue.avg_service_minutes}m
                    </div>
                  </div>
                  <div className="preview-q-stats">
                    <span>
                      Serving: <strong>{queue.currently_serving || '—'}</strong>
                    </span>
                    <span>
                      Waiting:{' '}
                      <strong>
                        {queue.waiting_count}
                        {queue.max_capacity ? `/${queue.max_capacity}` : ''}
                      </strong>
                    </span>
                    <span>
                      Est. Wait:{' '}
                      <strong>~{queue.estimated_wait_minutes}m</strong>
                    </span>
                    <span
                      className={`status-chip ${queue.status.toLowerCase()}`}
                    >
                      {queue.status}
                    </span>
                    <button
                      type="button"
                      className="btn btn-outline-dark btn-sm"
                      onClick={() =>
                        setQrQueueId((prev) =>
                          prev === queue.id ? null : queue.id
                        )
                      }
                    >
                      {qrQueueId === queue.id ? 'Hide QR' : 'QR Code'}
                    </button>
                  </div>
                </div>
                {qrQueueId === queue.id && (
                  <div style={{ marginTop: 14 }}>
                    <QrCodeCard queue={queue} />
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="dark-card">
        <div className="dark-card-header">
          <h3 className="dark-card-title">Customer Notifications &amp; Activity</h3>
          <p className="dark-card-subtitle">
            {notifications?.capabilities?.status_message ||
              'In-app alerts are active. Connect email or SMS settings to send external customer updates.'}
          </p>
        </div>

        {notifications?.recent_events?.length > 0 ? (
          <div className="token-history-list" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
            {notifications.recent_events.slice(0, 6).map((ev) => (
              <div key={ev.id} className="history-row">
                <span>
                  <code>{ev.token_code}</code> &middot;{' '}
                  <strong>{ev.event_type}</strong> ({ev.delivery_status})
                </span>
                <span>{new Date(ev.created_at).toLocaleTimeString()}</span>
              </div>
            ))}
          </div>
        ) : (
          <div className="dark-empty-state">
            Token call, skip, recall, and completion events are recorded here
            once queue operations occur.
          </div>
        )}
      </section>
    </div>
  )
}
