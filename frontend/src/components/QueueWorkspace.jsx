import { useMemo, useState } from 'react'
import { apiClient } from '../api/client'
import { BrandLogo } from './BrandLogo'

export function QueueWorkspace({
  user,
  organizations,
  health,
  queues,
  loadingQueues,
  selectedQueueId,
  setSelectedQueueId,
  loggingOut,
  onReload,
  onBackToLanding,
  onLogout,
  onUnauthorized,
}) {
  const [activeTab, setActiveTab] = useState('queues')
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const [apiError, setApiError] = useState('')
  const [notice, setNotice] = useState('')

  const [showCreateQueue, setShowCreateQueue] = useState(false)
  const [queueName, setQueueName] = useState('')
  const [codePrefix, setCodePrefix] = useState('WKBN')
  const [avgMinutes, setAvgMinutes] = useState('5')
  const [selectedOrgId, setSelectedOrgId] = useState('')
  const [creatingQueue, setCreatingQueue] = useState(false)

  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [joining, setJoining] = useState(false)

  const [activeToken, setActiveToken] = useState(null)
  const [lookupCode, setLookupCode] = useState('')
  const [trackingLoading, setTrackingLoading] = useState(false)

  const primaryOrg = organizations[0] || null
  const effectiveOrgId = selectedOrgId || (primaryOrg ? String(primaryOrg.id) : '')

  const selectedQueue = useMemo(
    () => queues.find((q) => q.id === selectedQueueId) || null,
    [queues, selectedQueueId]
  )

  const totalWaiting = useMemo(
    () => queues.reduce((sum, q) => sum + (q.waiting_count || 0), 0),
    [queues]
  )

  function handleApiFailure(err) {
    if (err.status === 401) {
      onUnauthorized()
      return
    }
    setApiError(err.message)
  }

  async function handleCreateQueue(event) {
    event.preventDefault()
    if (!queueName.trim()) return

    setCreatingQueue(true)
    setApiError('')
    setNotice('')
    try {
      const payload = {
        name: queueName.trim(),
        code_prefix: codePrefix.trim() || 'Q',
        avg_service_minutes: Number(avgMinutes) || 5,
      }
      if (effectiveOrgId) {
        payload.organization = Number(effectiveOrgId)
      }
      const created = await apiClient.createQueue(payload)
      setSelectedQueueId(created.id)
      setQueueName('')
      setShowCreateQueue(false)
      setNotice(`Queue "${created.name}" created under ${created.organization_name}.`)
      await onReload()
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setCreatingQueue(false)
    }
  }

  async function handleJoinQueue(event) {
    event.preventDefault()
    if (!selectedQueue || !customerName.trim()) return

    setJoining(true)
    setApiError('')
    setNotice('')
    try {
      const token = await apiClient.joinQueue(selectedQueue.id, {
        customer_name: customerName.trim(),
        customer_phone: customerPhone.trim(),
      })
      setActiveToken(token)
      setLookupCode(token.token_code)
      setCustomerName('')
      setCustomerPhone('')
      setNotice(`Issued token ${token.token_code} for ${token.customer_name}.`)
      await onReload()
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setJoining(false)
    }
  }

  async function handleCallNext(queueId) {
    setApiError('')
    setNotice('')
    try {
      const result = await apiClient.callNextToken(queueId)
      setNotice(result.detail)
      await onReload()
      if (activeToken) {
        const refreshed = await apiClient.trackToken(activeToken.token_code)
        setActiveToken(refreshed)
      }
    } catch (err) {
      handleApiFailure(err)
    }
  }

  async function handleTrackToken(event) {
    event.preventDefault()
    if (!lookupCode.trim()) return

    setTrackingLoading(true)
    setApiError('')
    try {
      const token = await apiClient.trackToken(lookupCode.trim())
      setActiveToken(token)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setTrackingLoading(false)
    }
  }

  function handleTabChange(tab) {
    setActiveTab(tab)
    setSidebarOpen(false)
  }

  return (
    <div className="workspace-shell">
      <aside
        className={`workspace-sidebar ${sidebarOpen ? 'open' : ''}`}
        aria-label="Workspace Sidebar Navigation"
      >
        <div className="sidebar-top">
          <BrandLogo onClick={onBackToLanding} />
          <button
            type="button"
            className="sidebar-close-btn"
            aria-label="Close sidebar"
            onClick={() => setSidebarOpen(false)}
          >
            &times;
          </button>
        </div>

        <div className="sidebar-user-card">
          <div className="sidebar-user-name">
            {user?.full_name || user?.email}
          </div>
          <div className="sidebar-user-email">{user?.email}</div>
          {primaryOrg && (
            <div className="sidebar-user-org">
              Org: <strong>{primaryOrg.name}</strong>
            </div>
          )}
        </div>

        <div className="sidebar-section-label">Queue Operations</div>
        <nav className="sidebar-nav">
          <button
            type="button"
            className={`sidebar-nav-btn ${activeTab === 'queues' ? 'active' : ''}`}
            onClick={() => handleTabChange('queues')}
          >
            <span>Queue Board &amp; Counters</span>
            <span className="sidebar-count">{queues.length}</span>
          </button>
          <button
            type="button"
            className={`sidebar-nav-btn ${activeTab === 'tracker' ? 'active' : ''}`}
            onClick={() => handleTabChange('tracker')}
          >
            <span>Join &amp; Live Tracker</span>
            {activeToken && (
              <span className="sidebar-count">{activeToken.token_code}</span>
            )}
          </button>
        </nav>

        <div className="sidebar-section-label">Account &amp; Site</div>
        <nav className="sidebar-nav">
          <button
            type="button"
            className="sidebar-nav-btn"
            onClick={onBackToLanding}
          >
            <span>&larr; Back to Landing Page</span>
          </button>
          <button
            type="button"
            className="sidebar-nav-btn danger"
            onClick={onLogout}
            disabled={loggingOut}
          >
            <span>{loggingOut ? 'Signing Out...' : 'Logout'}</span>
          </button>
        </nav>

        <div className="sidebar-footer">
          <div className={`api-pill ${health ? 'online' : 'offline'}`}>
            <span className="api-dot" />
            {health
              ? `Django OK (${health.database === 'ok' ? 'SQLite' : 'DB Issue'})`
              : 'API Offline'}
          </div>
          <p className="sidebar-foot-note">
            WKBN v{health ? health.version : '0.2.0'} &middot; Authenticated
          </p>
        </div>
      </aside>

      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <div className="workspace-main">
        <header className="workspace-topbar">
          <div className="workspace-topbar-left">
            <button
              type="button"
              className="btn btn-outline-dark mobile-sidebar-btn"
              onClick={() => setSidebarOpen(true)}
            >
              Menu
            </button>
            <div>
              <h1 className="workspace-title">
                {primaryOrg ? `${primaryOrg.name} — Workspace` : 'WKBN Queue Workspace'}
              </h1>
              <p className="workspace-subtitle">
                Signed in as {user?.full_name || user?.email} &middot; Manage
                your organization&apos;s queues and tokens.
              </p>
            </div>
          </div>

          <div className="workspace-topbar-actions">
            <button
              type="button"
              className="btn btn-outline-dark"
              onClick={onReload}
            >
              Refresh Data
            </button>
            <button
              type="button"
              className="btn btn-gradient"
              onClick={() => {
                setActiveTab('queues')
                setShowCreateQueue((prev) => !prev)
              }}
            >
              {showCreateQueue ? 'Close Queue Form' : '+ New Queue'}
            </button>
          </div>
        </header>

        <div className="workspace-kpis">
          <div className="dark-kpi-card">
            <span className="kpi-label">Your Queues</span>
            <strong className="kpi-value">{queues.length}</strong>
          </div>
          <div className="dark-kpi-card">
            <span className="kpi-label">Waiting Customers</span>
            <strong className="kpi-value">{totalWaiting}</strong>
          </div>
          <div className="dark-kpi-card">
            <span className="kpi-label">Selected Queue</span>
            <strong className="kpi-value kpi-text">
              {selectedQueue ? selectedQueue.name : 'None'}
            </strong>
          </div>
        </div>

        {apiError && (
          <div className="dark-alert error" role="alert">
            <span>{apiError}</span>
            <button
              type="button"
              className="btn btn-ghost-dark btn-sm"
              onClick={() => setApiError('')}
            >
              Dismiss
            </button>
          </div>
        )}

        {notice && (
          <div className="dark-alert success" role="status">
            <span>{notice}</span>
            <button
              type="button"
              className="btn btn-ghost-dark btn-sm"
              onClick={() => setNotice('')}
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="workspace-grid">
          <section
            className={`dark-card ${activeTab === 'tracker' ? 'mobile-hidden-panel' : ''}`}
          >
            <div className="dark-card-header">
              <div>
                <h2 className="dark-card-title">Virtual Queues</h2>
                <p className="dark-card-subtitle">
                  Only queues belonging to your owned organizations are shown.
                </p>
              </div>
            </div>

            {showCreateQueue && (
              <form className="dark-form-panel" onSubmit={handleCreateQueue}>
                {organizations.length > 1 && (
                  <div className="dark-field">
                    <label htmlFor="ws-org-select">Organization</label>
                    <select
                      id="ws-org-select"
                      value={effectiveOrgId}
                      onChange={(e) => setSelectedOrgId(e.target.value)}
                    >
                      {organizations.map((org) => (
                        <option key={org.id} value={org.id}>
                          {org.name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="dark-field">
                  <label htmlFor="ws-queue-name">Queue Name</label>
                  <input
                    id="ws-queue-name"
                    type="text"
                    placeholder="e.g., General Consultation Desk"
                    value={queueName}
                    onChange={(e) => setQueueName(e.target.value)}
                    required
                  />
                </div>
                <div className="dark-form-row">
                  <div className="dark-field">
                    <label htmlFor="ws-code-prefix">Token Prefix</label>
                    <input
                      id="ws-code-prefix"
                      type="text"
                      maxLength={8}
                      placeholder="WKBN"
                      value={codePrefix}
                      onChange={(e) => setCodePrefix(e.target.value)}
                    />
                  </div>
                  <div className="dark-field">
                    <label htmlFor="ws-avg-minutes">
                      Avg. Service Time (min)
                    </label>
                    <input
                      id="ws-avg-minutes"
                      type="number"
                      min={1}
                      max={120}
                      value={avgMinutes}
                      onChange={(e) => setAvgMinutes(e.target.value)}
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  className="btn btn-gradient"
                  disabled={creatingQueue}
                >
                  {creatingQueue ? 'Creating...' : 'Create Virtual Queue'}
                </button>
              </form>
            )}

            {loadingQueues ? (
              <div className="dark-empty-state">Loading queues...</div>
            ) : queues.length === 0 ? (
              <div className="dark-empty-state">
                No queues created yet. Click <strong>+ New Queue</strong> to
                create your first virtual queue.
              </div>
            ) : (
              <div className="dark-queue-list">
                {queues.map((queue) => (
                  <article
                    key={queue.id}
                    className={`dark-queue-item ${
                      queue.id === selectedQueueId ? 'selected' : ''
                    }`}
                  >
                    <div className="dark-queue-top">
                      <div>
                        <h3 className="dark-queue-name">{queue.name}</h3>
                        <p className="dark-queue-meta">
                          {queue.organization_name} &middot; Prefix{' '}
                          <code>{queue.code_prefix}</code>
                        </p>
                      </div>
                      <span
                        className={`status-chip ${queue.status.toLowerCase()}`}
                      >
                        {queue.status}
                      </span>
                    </div>

                    <div className="dark-queue-metrics">
                      <div>
                        <span className="metric-k">Now Serving</span>
                        <strong className="metric-v">
                          {queue.currently_serving || '—'}
                        </strong>
                      </div>
                      <div>
                        <span className="metric-k">Waiting</span>
                        <strong className="metric-v">
                          {queue.waiting_count}
                        </strong>
                      </div>
                      <div>
                        <span className="metric-k">Est. Wait</span>
                        <strong className="metric-v">
                          {queue.estimated_wait_minutes}m
                        </strong>
                      </div>
                    </div>

                    <div className="dark-queue-actions">
                      <button
                        type="button"
                        className="btn btn-gradient btn-sm"
                        onClick={() => {
                          setSelectedQueueId(queue.id)
                          setActiveTab('tracker')
                        }}
                      >
                        {queue.id === selectedQueueId
                          ? 'Selected for Join'
                          : 'Select Queue'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline-dark btn-sm"
                        onClick={() => handleCallNext(queue.id)}
                      >
                        Call Next Token
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          <div
            className={`workspace-right-col ${activeTab === 'queues' ? 'mobile-secondary-panel' : ''}`}
          >
            <section className="dark-card">
              <div className="dark-card-header">
                <div>
                  <h2 className="dark-card-title">Join Virtual Queue</h2>
                  <p className="dark-card-subtitle">
                    {selectedQueue
                      ? `Issuing token for: ${selectedQueue.name}`
                      : 'Select or create a queue first'}
                  </p>
                </div>
              </div>

              <form className="dark-form-stack" onSubmit={handleJoinQueue}>
                <div className="dark-field">
                  <label htmlFor="ws-customer-name">Customer Name</label>
                  <input
                    id="ws-customer-name"
                    type="text"
                    placeholder="Enter full name"
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    disabled={!selectedQueue}
                    required
                  />
                </div>
                <div className="dark-field">
                  <label htmlFor="ws-customer-phone">
                    Phone Number (optional)
                  </label>
                  <input
                    id="ws-customer-phone"
                    type="tel"
                    placeholder="+91 98765 43210"
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(e.target.value)}
                    disabled={!selectedQueue}
                  />
                </div>
                <button
                  type="submit"
                  className="btn btn-gradient"
                  disabled={!selectedQueue || joining}
                >
                  {joining ? 'Generating Token...' : 'Get My Token'}
                </button>
              </form>
            </section>

            <section className="dark-card">
              <div className="dark-card-header">
                <div>
                  <h2 className="dark-card-title">Live Token Tracker</h2>
                  <p className="dark-card-subtitle">
                    Look up any issued token code (e.g., WKBN-001).
                  </p>
                </div>
              </div>

              <form className="dark-form-stack" onSubmit={handleTrackToken}>
                <div className="dark-form-row">
                  <div className="dark-field">
                    <input
                      type="text"
                      placeholder="Enter token code"
                      value={lookupCode}
                      onChange={(e) => setLookupCode(e.target.value)}
                    />
                  </div>
                  <button
                    type="submit"
                    className="btn btn-outline-dark"
                    disabled={trackingLoading}
                  >
                    {trackingLoading ? 'Checking...' : 'Track Token'}
                  </button>
                </div>
              </form>

              {activeToken ? (
                <div className="dark-token-ticket">
                  <div className="ticket-meta">
                    {activeToken.queue_name} &middot; {activeToken.status}
                  </div>
                  <div className="ticket-code">{activeToken.token_code}</div>
                  <div className="ticket-customer">
                    Customer: <strong>{activeToken.customer_name}</strong>
                  </div>

                  <div className="ticket-grid">
                    <div className="ticket-cell">
                      <span className="metric-k">Ahead of You</span>
                      <strong className="metric-v">
                        {activeToken.tracking?.position_ahead ?? 0}
                      </strong>
                    </div>
                    <div className="ticket-cell">
                      <span className="metric-k">Est. Wait</span>
                      <strong className="metric-v">
                        {activeToken.tracking?.estimated_wait_minutes ?? 0}m
                      </strong>
                    </div>
                    <div className="ticket-cell">
                      <span className="metric-k">Now Serving</span>
                      <strong className="metric-v">
                        {activeToken.tracking?.currently_serving_code || '—'}
                      </strong>
                    </div>
                    <div className="ticket-cell">
                      <span className="metric-k">Status</span>
                      <strong className="metric-v">{activeToken.status}</strong>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="dark-empty-state" style={{ marginTop: 14 }}>
                  Join a queue or enter a token code to view live status.
                </div>
              )}
            </section>
          </div>
        </div>
      </div>
    </div>
  )
}
