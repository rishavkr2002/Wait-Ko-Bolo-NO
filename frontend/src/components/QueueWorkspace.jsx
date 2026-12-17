import { useMemo, useState } from 'react'
import { apiClient } from '../api/client'
import { navigateToPath } from '../utils/publicUrl'
import { AnalyticsDashboard } from './AnalyticsDashboard'
import { BrandLogo } from './BrandLogo'
import { BusinessOnboarding } from './BusinessOnboarding'
import { CounterManagement } from './CounterManagement'
import { NotificationBell } from './NotificationBell'
import { NotificationCenterPanel } from './NotificationCenterPanel'
import { OrganizationDashboard } from './OrganizationDashboard'
import { OrganizationLogo } from './OrganizationLogo'
import { OrganizationProfileForm } from './OrganizationProfileForm'
import { OrganizationSettings } from './OrganizationSettings'
import { QrCodeCard } from './QrCodeCard'
import { StaffManagement } from './StaffManagement'

export function QueueWorkspace({
  user,
  organizations,
  activeOrganization,
  onSelectOrganization,
  onOrganizationCreated,
  onOrganizationUpdated,
  health,
  queues,
  counters,
  staffMembers,
  notifications,
  notificationCenter,
  onRefreshNotificationCenter,
  onMarkNotificationRead,
  onMarkAllNotificationsRead,
  selectedQueueDetail,
  loadingQueues,
  loadingCounters,
  loadingStaff,
  selectedQueueId,
  setSelectedQueueId,
  loggingOut,
  onReload,
  onBackToLanding,
  onLogout,
  onUnauthorized,
}) {
  const [activeTab, setActiveTab] = useState(() =>
    organizations.length === 0 ? 'onboarding' : 'dashboard'
  )
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const [apiError, setApiError] = useState('')
  const [notice, setNotice] = useState('')

  const [showCreateQueue, setShowCreateQueue] = useState(false)
  const [queueName, setQueueName] = useState('')
  const [codePrefix, setCodePrefix] = useState('WKBN')
  const [avgMinutes, setAvgMinutes] = useState('')
  const [maxCapacity, setMaxCapacity] = useState('')
  const [queueCounterId, setQueueCounterId] = useState('')
  const [creatingQueue, setCreatingQueue] = useState(false)

  const [editingQueueId, setEditingQueueId] = useState(null)
  const [editQueueName, setEditQueueName] = useState('')
  const [editQueuePrefix, setEditQueuePrefix] = useState('')
  const [editQueueAvg, setEditQueueAvg] = useState('5')
  const [editQueueCapacity, setEditQueueCapacity] = useState('')
  const [editQueueCounterId, setEditQueueCounterId] = useState('')
  const [editQueueActive, setEditQueueActive] = useState(true)
  const [savingQueueId, setSavingQueueId] = useState(null)

  const [operatingTokenId, setOperatingTokenId] = useState(null)
  const [expandedQrQueueId, setExpandedQrQueueId] = useState(null)

  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [joining, setJoining] = useState(false)

  const [activeToken, setActiveToken] = useState(null)
  const [lookupCode, setLookupCode] = useState('')
  const [trackingLoading, setTrackingLoading] = useState(false)

  const isOwner = activeOrganization?.access_role === 'OWNER'
  const canManageQueues =
    isOwner || activeOrganization?.access_role === 'MANAGER'

  const selectedQueue = useMemo(
    () => queues.find((q) => q.id === selectedQueueId) || null,
    [queues, selectedQueueId]
  )

  const totalWaiting = useMemo(
    () => queues.reduce((sum, q) => sum + (q.waiting_count || 0), 0),
    [queues]
  )

  const defaultAvgPlaceholder = String(
    activeOrganization?.default_avg_service_minutes || 5
  )

  function handleApiFailure(err) {
    if (err.status === 401) {
      onUnauthorized()
      return
    }
    setApiError(err.message)
  }

  async function handleSwitchOrganization(nextOrgId) {
    setApiError('')
    setNotice('')
    setActiveToken(null)
    setLookupCode('')
    setShowCreateQueue(false)
    setEditingQueueId(null)
    await onSelectOrganization(Number(nextOrgId))
    if (activeTab === 'onboarding') {
      setActiveTab('dashboard')
    }
  }

  async function handleCreateQueue(event) {
    event.preventDefault()
    if (!queueName.trim() || !activeOrganization) return

    setCreatingQueue(true)
    setApiError('')
    setNotice('')
    try {
      const payload = {
        organization: activeOrganization.id,
        name: queueName.trim(),
        code_prefix: codePrefix.trim() || 'Q',
        avg_service_minutes:
          Number(avgMinutes || defaultAvgPlaceholder) || 5,
      }
      if (maxCapacity.trim()) {
        payload.max_capacity = Number(maxCapacity)
      }
      if (queueCounterId) {
        payload.counter = Number(queueCounterId)
      }

      const created = await apiClient.createQueue(payload)
      setSelectedQueueId(created.id)
      setQueueName('')
      setAvgMinutes('')
      setMaxCapacity('')
      setQueueCounterId('')
      setShowCreateQueue(false)
      setNotice(
        `Queue "${created.name}" created under ${created.organization_name}.`
      )
      await onReload(created.id)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setCreatingQueue(false)
    }
  }

  function startEditQueue(queue) {
    setEditingQueueId(queue.id)
    setEditQueueName(queue.name)
    setEditQueuePrefix(queue.code_prefix)
    setEditQueueAvg(String(queue.avg_service_minutes))
    setEditQueueCapacity(
      queue.max_capacity !== null && queue.max_capacity !== undefined
        ? String(queue.max_capacity)
        : ''
    )
    setEditQueueCounterId(queue.counter ? String(queue.counter) : '')
    setEditQueueActive(Boolean(queue.is_active))
    setApiError('')
    setNotice('')
  }

  async function handleSaveQueueConfig(queueId) {
    setSavingQueueId(queueId)
    setApiError('')
    setNotice('')
    try {
      const updated = await apiClient.updateQueue(queueId, {
        name: editQueueName.trim(),
        code_prefix: editQueuePrefix.trim(),
        avg_service_minutes: Number(editQueueAvg) || 5,
        max_capacity: editQueueCapacity.trim()
          ? Number(editQueueCapacity)
          : null,
        counter: editQueueCounterId ? Number(editQueueCounterId) : null,
        is_active: editQueueActive,
      })
      setEditingQueueId(null)
      setNotice(`Updated configuration for "${updated.name}".`)
      await onReload(queueId)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setSavingQueueId(null)
    }
  }

  async function handlePauseResume(queue) {
    setSavingQueueId(queue.id)
    setApiError('')
    setNotice('')
    try {
      const updated =
        queue.status === 'OPEN'
          ? await apiClient.pauseQueue(queue.id)
          : await apiClient.resumeQueue(queue.id)
      setNotice(`Queue "${updated.name}" is now ${updated.status}.`)
      await onReload(queue.id)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setSavingQueueId(null)
    }
  }

  async function handleToggleQueueActive(queue) {
    setSavingQueueId(queue.id)
    setApiError('')
    setNotice('')
    try {
      const updated = await apiClient.updateQueue(queue.id, {
        is_active: !queue.is_active,
      })
      setNotice(
        `Queue "${updated.name}" ${updated.is_active ? 'activated' : 'deactivated'}.`
      )
      await onReload(queue.id)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setSavingQueueId(null)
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
      await onReload(selectedQueue.id)
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setJoining(false)
    }
  }

  async function refreshTrackedTokenIfPresent(tokenCode = null) {
    const code = tokenCode || activeToken?.token_code
    if (!code) return
    try {
      const refreshed = await apiClient.trackToken(code)
      setActiveToken(refreshed)
    } catch {
      // Ignore if token no longer tracked
    }
  }

  async function handleCallNext(queueId) {
    setApiError('')
    setNotice('')
    try {
      const result = await apiClient.callNextToken(queueId)
      setNotice(result.detail)
      await onReload(queueId)
      await refreshTrackedTokenIfPresent()
    } catch (err) {
      handleApiFailure(err)
    }
  }

  async function handleTokenAction(actionType, token) {
    setOperatingTokenId(token.id)
    setApiError('')
    setNotice('')
    try {
      let res
      if (actionType === 'skip') {
        res = await apiClient.skipToken(token.id)
      } else if (actionType === 'recall') {
        res = await apiClient.recallToken(token.id)
      } else if (actionType === 'complete') {
        res = await apiClient.completeToken(token.id)
      }
      if (res?.detail) setNotice(res.detail)
      await onReload(selectedQueueId)
      await refreshTrackedTokenIfPresent(
        activeToken?.id === token.id ? token.token_code : null
      )
    } catch (err) {
      handleApiFailure(err)
    } finally {
      setOperatingTokenId(null)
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
    setApiError('')
  }

  const effectiveTab =
    !activeOrganization || activeTab === 'onboarding'
      ? 'onboarding'
      : activeTab

  const isSelectedDetailReady =
    Boolean(selectedQueueDetail) &&
    Boolean(selectedQueue) &&
    selectedQueueDetail.id === selectedQueue.id

  const detailActiveTokens = isSelectedDetailReady
    ? selectedQueueDetail.active_tokens || []
    : []
  const detailSkippedTokens = isSelectedDetailReady
    ? selectedQueueDetail.skipped_tokens || []
    : []
  const detailCompletedTokens = isSelectedDetailReady
    ? selectedQueueDetail.recent_completed_tokens || []
    : []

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
        </div>

        <div className="sidebar-org-switcher">
          <div className="sidebar-section-label" style={{ marginTop: 0 }}>
            Organization
          </div>

          {activeOrganization ? (
            <div className="switcher-active-box">
              <OrganizationLogo
                key={
                  activeOrganization.logo_display_url ||
                  activeOrganization.logo ||
                  activeOrganization.name
                }
                name={activeOrganization.name}
                logoUrl={
                  activeOrganization.logo_display_url || activeOrganization.logo
                }
                size="sm"
              />
              <div className="switcher-active-meta">
                <strong>{activeOrganization.name}</strong>
                <span>
                  {activeOrganization.category} &middot;{' '}
                  {activeOrganization.access_role}
                </span>
              </div>
            </div>
          ) : (
            <div className="switcher-empty-note">
              No organization onboarded yet.
            </div>
          )}

          {organizations.length > 1 && activeOrganization && (
            <div className="dark-field">
              <select
                aria-label="Switch Organization"
                value={activeOrganization.id}
                onChange={(e) => handleSwitchOrganization(e.target.value)}
              >
                {organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name} ({org.category})
                  </option>
                ))}
              </select>
            </div>
          )}

          <button
            type="button"
            className="btn btn-outline-dark btn-sm"
            onClick={() => handleTabChange('onboarding')}
          >
            + Onboard New Business
          </button>
        </div>

        <div className="sidebar-section-label">Queue Operations</div>
        <nav className="sidebar-nav">
          <button
            type="button"
            className={`sidebar-nav-btn ${effectiveTab === 'dashboard' ? 'active' : ''}`}
            onClick={() => handleTabChange('dashboard')}
            disabled={!activeOrganization}
          >
            <span>Org Dashboard</span>
          </button>
          <button
            type="button"
            className={`sidebar-nav-btn ${effectiveTab === 'queues' ? 'active' : ''}`}
            onClick={() => handleTabChange('queues')}
            disabled={!activeOrganization}
          >
            <span>Queue Board &amp; Tokens</span>
            <span className="sidebar-count">{queues.length}</span>
          </button>
          <button
            type="button"
            className={`sidebar-nav-btn ${effectiveTab === 'tracker' ? 'active' : ''}`}
            onClick={() => handleTabChange('tracker')}
            disabled={!activeOrganization}
          >
            <span>Join &amp; Live Tracker</span>
            {activeToken && (
              <span className="sidebar-count">{activeToken.token_code}</span>
            )}
          </button>
          <button
            type="button"
            className={`sidebar-nav-btn ${effectiveTab === 'counters' ? 'active' : ''}`}
            onClick={() => handleTabChange('counters')}
            disabled={!activeOrganization}
          >
            <span>Service Counters</span>
            <span className="sidebar-count">{counters.length}</span>
          </button>
          <button
            type="button"
            className={`sidebar-nav-btn ${effectiveTab === 'notifications' ? 'active' : ''}`}
            onClick={() => handleTabChange('notifications')}
            disabled={!activeOrganization}
          >
            <span>Notifications</span>
            {(notificationCenter?.unread_count || 0) > 0 && (
              <span className="sidebar-count">
                {notificationCenter.unread_count}
              </span>
            )}
          </button>
        </nav>

        {isOwner && (
          <>
            <div className="sidebar-section-label">Organization Admin</div>
            <nav className="sidebar-nav">
              <button
                type="button"
                className={`sidebar-nav-btn ${effectiveTab === 'analytics' ? 'active' : ''}`}
                onClick={() => handleTabChange('analytics')}
                disabled={!activeOrganization}
              >
                <span>Analytics &amp; Reports</span>
              </button>
              <button
                type="button"
                className={`sidebar-nav-btn ${effectiveTab === 'staff' ? 'active' : ''}`}
                onClick={() => handleTabChange('staff')}
                disabled={!activeOrganization}
              >
                <span>Staff Assignment</span>
                <span className="sidebar-count">{staffMembers.length}</span>
              </button>
              <button
                type="button"
                className={`sidebar-nav-btn ${effectiveTab === 'profile' ? 'active' : ''}`}
                onClick={() => handleTabChange('profile')}
                disabled={!activeOrganization}
              >
                <span>Business Profile</span>
              </button>
              <button
                type="button"
                className={`sidebar-nav-btn ${effectiveTab === 'settings' ? 'active' : ''}`}
                onClick={() => handleTabChange('settings')}
                disabled={!activeOrganization}
              >
                <span>Org Settings</span>
              </button>
            </nav>
          </>
        )}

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
              ? health.database === 'ok'
                ? 'System Online'
                : 'Storage Issue'
              : 'System Offline'}
          </div>
          <p className="sidebar-foot-note">
            Wait Ko Bolo NO &middot; Multi-Counter Desk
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
              aria-label="Open workspace navigation menu"
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen(true)}
            >
              Menu
            </button>
            <div>
              <h1 className="workspace-title">
                {effectiveTab === 'onboarding'
                  ? 'Business Onboarding'
                  : activeOrganization
                    ? activeOrganization.name
                    : 'WKBN Workspace'}
              </h1>
              <p className="workspace-subtitle">
                Signed in as {user?.full_name || user?.email}
                {activeOrganization && effectiveTab !== 'onboarding'
                  ? ` · ${activeOrganization.category} · ${activeOrganization.access_role}`
                  : ''}
              </p>
            </div>
          </div>

          <div className="workspace-topbar-actions">
            {activeOrganization && (
              <NotificationBell
                notificationCenter={notificationCenter}
                onMarkRead={onMarkNotificationRead}
                onMarkAllRead={onMarkAllNotificationsRead}
                onOpenNotificationCenter={() => handleTabChange('notifications')}
                onNavigateTab={handleTabChange}
              />
            )}
            {activeOrganization && (
              <button
                type="button"
                className="btn btn-outline-dark"
                onClick={() =>
                  navigateToPath(
                    activeOrganization.public_display_path ||
                      `/display/${activeOrganization.slug}`
                  )
                }
              >
                Display Board
              </button>
            )}
            {activeOrganization && (
              <button
                type="button"
                className="btn btn-outline-dark"
                onClick={() => onReload(selectedQueueId)}
              >
                Refresh Data
              </button>
            )}
            {activeOrganization && canManageQueues && (
              <button
                type="button"
                className="btn btn-gradient"
                onClick={() => {
                  setActiveTab('queues')
                  setShowCreateQueue(true)
                }}
              >
                + New Queue
              </button>
            )}
          </div>
        </header>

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

        {effectiveTab === 'onboarding' ? (
          <BusinessOnboarding
            hasExistingOrganizations={organizations.length > 0}
            onCreated={async (created) => {
              await onOrganizationCreated(created)
              setActiveToken(null)
              setLookupCode('')
              setNotice(`Organization "${created.name}" onboarded successfully.`)
              setActiveTab('dashboard')
            }}
            onCancel={() => setActiveTab('dashboard')}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'dashboard' && activeOrganization ? (
          <OrganizationDashboard
            organization={activeOrganization}
            queues={queues}
            counters={counters}
            notifications={notifications}
            loadingQueues={loadingQueues}
            onNavigateTab={handleTabChange}
          />
        ) : effectiveTab === 'analytics' && activeOrganization ? (
          <AnalyticsDashboard
            key={activeOrganization.id}
            organization={activeOrganization}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'counters' && activeOrganization ? (
          <CounterManagement
            organization={activeOrganization}
            counters={counters}
            loadingCounters={loadingCounters}
            onReload={() => onReload(selectedQueueId)}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'staff' && activeOrganization ? (
          <StaffManagement
            organization={activeOrganization}
            counters={counters}
            staffMembers={staffMembers}
            loadingStaff={loadingStaff}
            onReload={() => onReload(selectedQueueId)}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'profile' && activeOrganization ? (
          <OrganizationProfileForm
            key={activeOrganization.id}
            organization={activeOrganization}
            onUpdated={onOrganizationUpdated}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'settings' && activeOrganization ? (
          <OrganizationSettings
            key={activeOrganization.id}
            organization={activeOrganization}
            onUpdated={onOrganizationUpdated}
            onUnauthorized={onUnauthorized}
          />
        ) : effectiveTab === 'notifications' && activeOrganization ? (
          <NotificationCenterPanel
            key={activeOrganization.id}
            organization={activeOrganization}
            notificationCenter={notificationCenter}
            onRefreshCenter={onRefreshNotificationCenter}
            onMarkRead={onMarkNotificationRead}
            onMarkAllRead={onMarkAllNotificationsRead}
            onUnauthorized={onUnauthorized}
            onNavigateTab={handleTabChange}
          />
        ) : (
          <>
            <div className="workspace-kpis">
              <div className="dark-kpi-card">
                <span className="kpi-label">Organization Queues</span>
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

            <div className="workspace-grid">
              <section
                className={`dark-card ${effectiveTab === 'tracker' ? 'mobile-hidden-panel' : ''}`}
              >
                <div className="dark-card-header org-section-head">
                  <div>
                    <h2 className="dark-card-title">
                      Queues — {activeOrganization?.name}
                    </h2>
                    <p className="dark-card-subtitle">
                      Wait times are approximate estimates based on queue pace
                      and active counters.
                    </p>
                  </div>
                  {canManageQueues && (
                    <button
                      type="button"
                      className="btn btn-outline-dark btn-sm"
                      onClick={() => setShowCreateQueue((prev) => !prev)}
                    >
                      {showCreateQueue ? 'Close Form' : '+ Add Queue'}
                    </button>
                  )}
                </div>

                {showCreateQueue && canManageQueues && (
                  <form className="dark-form-panel" onSubmit={handleCreateQueue}>
                    <div className="dark-form-row">
                      <div className="dark-field">
                        <label htmlFor="ws-queue-name">Queue Name *</label>
                        <input
                          id="ws-queue-name"
                          type="text"
                          placeholder="e.g., General Consultation Desk"
                          value={queueName}
                          onChange={(e) => setQueueName(e.target.value)}
                          required
                        />
                      </div>
                      <div className="dark-field">
                        <label htmlFor="ws-queue-counter">
                          Service Counter (optional)
                        </label>
                        <select
                          id="ws-queue-counter"
                          value={queueCounterId}
                          onChange={(e) => setQueueCounterId(e.target.value)}
                        >
                          <option value="">All Active Org Counters</option>
                          {counters.map((counter) => (
                            <option key={counter.id} value={counter.id}>
                              {counter.name}
                              {counter.is_active ? '' : ' (Inactive)'}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="dark-form-row-3">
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
                          Avg. Service (min)
                        </label>
                        <input
                          id="ws-avg-minutes"
                          type="number"
                          min={1}
                          max={240}
                          placeholder={defaultAvgPlaceholder}
                          value={avgMinutes}
                          onChange={(e) => setAvgMinutes(e.target.value)}
                        />
                      </div>
                      <div className="dark-field">
                        <label htmlFor="ws-max-capacity">
                          Max Capacity (opt.)
                        </label>
                        <input
                          id="ws-max-capacity"
                          type="number"
                          min={1}
                          placeholder="Unlimited"
                          value={maxCapacity}
                          onChange={(e) => setMaxCapacity(e.target.value)}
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
                    No queues created for{' '}
                    <strong>{activeOrganization?.name}</strong> yet.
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
                              Prefix <code>{queue.code_prefix}</code> &middot;{' '}
                              {queue.counter_name || 'All Active Counters'}{' '}
                              &middot; Avg {queue.avg_service_minutes}m
                            </p>
                          </div>
                          <div className="org-badges-row" style={{ marginBottom: 0 }}>
                            {!queue.is_active && (
                              <span className="status-chip closed">Inactive</span>
                            )}
                            <span
                              className={`status-chip ${queue.status.toLowerCase()}`}
                            >
                              {queue.status}
                            </span>
                          </div>
                        </div>

                        <div className="dark-queue-metrics dark-queue-metrics-4">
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
                              {queue.max_capacity ? `/${queue.max_capacity}` : ''}
                            </strong>
                          </div>
                          <div>
                            <span className="metric-k">Skipped</span>
                            <strong className="metric-v">
                              {queue.skipped_count ?? 0}
                            </strong>
                          </div>
                          <div>
                            <span className="metric-k">Approx. Wait</span>
                            <strong className="metric-v">
                              ~{queue.estimated_wait_minutes}m
                            </strong>
                          </div>
                        </div>

                        {editingQueueId === queue.id ? (
                          <div className="dark-form-panel" style={{ marginBottom: 0 }}>
                            <div className="dark-form-row">
                              <div className="dark-field">
                                <label htmlFor={`eq-name-${queue.id}`}>
                                  Queue Name
                                </label>
                                <input
                                  id={`eq-name-${queue.id}`}
                                  type="text"
                                  value={editQueueName}
                                  onChange={(e) =>
                                    setEditQueueName(e.target.value)
                                  }
                                />
                              </div>
                              <div className="dark-field">
                                <label htmlFor={`eq-counter-${queue.id}`}>
                                  Counter
                                </label>
                                <select
                                  id={`eq-counter-${queue.id}`}
                                  value={editQueueCounterId}
                                  onChange={(e) =>
                                    setEditQueueCounterId(e.target.value)
                                  }
                                >
                                  <option value="">
                                    All Active Org Counters
                                  </option>
                                  {counters.map((c) => (
                                    <option key={c.id} value={c.id}>
                                      {c.name}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            </div>
                            <div className="dark-form-row-3">
                              <div className="dark-field">
                                <label htmlFor={`eq-prefix-${queue.id}`}>
                                  Prefix
                                </label>
                                <input
                                  id={`eq-prefix-${queue.id}`}
                                  type="text"
                                  maxLength={8}
                                  value={editQueuePrefix}
                                  onChange={(e) =>
                                    setEditQueuePrefix(e.target.value)
                                  }
                                />
                              </div>
                              <div className="dark-field">
                                <label htmlFor={`eq-avg-${queue.id}`}>
                                  Avg (min)
                                </label>
                                <input
                                  id={`eq-avg-${queue.id}`}
                                  type="number"
                                  min={1}
                                  max={240}
                                  value={editQueueAvg}
                                  onChange={(e) =>
                                    setEditQueueAvg(e.target.value)
                                  }
                                />
                              </div>
                              <div className="dark-field">
                                <label htmlFor={`eq-cap-${queue.id}`}>
                                  Max Capacity
                                </label>
                                <input
                                  id={`eq-cap-${queue.id}`}
                                  type="number"
                                  min={1}
                                  placeholder="Unlimited"
                                  value={editQueueCapacity}
                                  onChange={(e) =>
                                    setEditQueueCapacity(e.target.value)
                                  }
                                />
                              </div>
                            </div>
                            <label className="dark-checkbox-row">
                              <input
                                type="checkbox"
                                checked={editQueueActive}
                                onChange={(e) =>
                                  setEditQueueActive(e.target.checked)
                                }
                              />
                              <span>Queue Active</span>
                            </label>
                            <div className="dark-queue-actions">
                              <button
                                type="button"
                                className="btn btn-gradient btn-sm"
                                onClick={() => handleSaveQueueConfig(queue.id)}
                                disabled={savingQueueId === queue.id}
                              >
                                {savingQueueId === queue.id
                                  ? 'Saving...'
                                  : 'Save Config'}
                              </button>
                              <button
                                type="button"
                                className="btn btn-outline-dark btn-sm"
                                onClick={() => setEditingQueueId(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="dark-queue-actions">
                            <button
                              type="button"
                              className="btn btn-gradient btn-sm"
                              onClick={() => setSelectedQueueId(queue.id)}
                            >
                              {queue.id === selectedQueueId
                                ? 'Selected'
                                : 'Select Queue'}
                            </button>
                            <button
                              type="button"
                              className="btn btn-outline-dark btn-sm"
                              onClick={() => handleCallNext(queue.id)}
                            >
                              Call Next Token
                            </button>
                            <button
                              type="button"
                              className="btn btn-outline-dark btn-sm"
                              onClick={() =>
                                setExpandedQrQueueId((prev) =>
                                  prev === queue.id ? null : queue.id
                                )
                              }
                            >
                              {expandedQrQueueId === queue.id
                                ? 'Hide QR'
                                : 'QR & Link'}
                            </button>
                            {canManageQueues && (
                              <>
                                <button
                                  type="button"
                                  className="btn btn-outline-dark btn-sm"
                                  onClick={() => handlePauseResume(queue)}
                                  disabled={savingQueueId === queue.id}
                                >
                                  {queue.status === 'OPEN'
                                    ? 'Pause Queue'
                                    : 'Resume Queue'}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-outline-dark btn-sm"
                                  onClick={() => handleToggleQueueActive(queue)}
                                  disabled={savingQueueId === queue.id}
                                >
                                  {queue.is_active ? 'Deactivate' : 'Activate'}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-outline-dark btn-sm"
                                  onClick={() => startEditQueue(queue)}
                                >
                                  Configure
                                </button>
                              </>
                            )}
                          </div>
                        )}

                        {expandedQrQueueId === queue.id && (
                          <div style={{ marginTop: 14 }}>
                            <QrCodeCard queue={queue} />
                          </div>
                        )}
                      </article>
                    ))}
                  </div>
                )}

                {selectedQueue && (
                  <div className="token-ops-panel">
                    <div className="token-ops-head">
                      <h3>
                        Live Token Operations &mdash; {selectedQueue.name}
                      </h3>
                      <span className="dark-queue-meta">
                        Click Skip, Recall, or Complete on live tokens
                      </span>
                    </div>

                    {detailActiveTokens.length === 0 &&
                    detailSkippedTokens.length === 0 ? (
                      <div className="dark-empty-state">
                        No active or skipped tokens in this queue yet.
                      </div>
                    ) : (
                      <div className="token-ops-list">
                        {detailActiveTokens.map((tok) => (
                          <div key={tok.id} className="token-op-row">
                            <div>
                              <div className="token-op-title">
                                <code>{tok.token_code}</code>{' '}
                                <strong>{tok.customer_name}</strong>
                                <span
                                  className={`status-chip ${tok.status === 'SERVING' ? 'serving' : 'open'}`}
                                >
                                  {tok.status}
                                </span>
                              </div>
                              <div className="dark-queue-meta">
                                {tok.status === 'WAITING'
                                  ? `Approx. wait ~${tok.tracking?.estimated_wait_minutes ?? 0}m (${tok.tracking?.position_ahead ?? 0} ahead)`
                                  : `Called ${tok.called_count}x${tok.served_by_counter_name ? ` at ${tok.served_by_counter_name}` : ''}`}
                              </div>
                            </div>
                            <div className="dark-queue-actions">
                              {tok.status === 'SERVING' && (
                                <>
                                  <button
                                    type="button"
                                    className="btn btn-gradient btn-sm"
                                    onClick={() =>
                                      handleTokenAction('complete', tok)
                                    }
                                    disabled={operatingTokenId === tok.id}
                                  >
                                    Complete
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-outline-dark btn-sm"
                                    onClick={() =>
                                      handleTokenAction('recall', tok)
                                    }
                                    disabled={operatingTokenId === tok.id}
                                  >
                                    Recall
                                  </button>
                                </>
                              )}
                              <button
                                type="button"
                                className="btn btn-outline-dark btn-sm"
                                onClick={() => handleTokenAction('skip', tok)}
                                disabled={operatingTokenId === tok.id}
                              >
                                Skip
                              </button>
                            </div>
                          </div>
                        ))}

                        {detailSkippedTokens.map((tok) => (
                          <div key={tok.id} className="token-op-row skipped">
                            <div>
                              <div className="token-op-title">
                                <code>{tok.token_code}</code>{' '}
                                <strong>{tok.customer_name}</strong>
                                <span className="status-chip paused">
                                  SKIPPED
                                </span>
                              </div>
                              <div className="dark-queue-meta">
                                Skipped &middot; Called {tok.called_count}x
                              </div>
                            </div>
                            <div className="dark-queue-actions">
                              <button
                                type="button"
                                className="btn btn-gradient btn-sm"
                                onClick={() => handleTokenAction('recall', tok)}
                                disabled={operatingTokenId === tok.id}
                              >
                                Recall Token
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {detailCompletedTokens.length > 0 && (
                      <div className="completed-strip">
                        <span className="metric-k">
                          Recently Completed ({detailCompletedTokens.length})
                        </span>
                        <div className="counter-pill-list">
                          {detailCompletedTokens.map((tok) => (
                            <span key={tok.id} className="counter-pill">
                              {tok.token_code} ({tok.customer_name})
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </section>

              <div
                className={`workspace-right-col ${effectiveTab === 'queues' ? 'mobile-secondary-panel' : ''}`}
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
                        Look up any issued token code (e.g., CON-001).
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
                      <div className="ticket-code">
                        {activeToken.token_code}
                      </div>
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
                          <span className="metric-k">Approx. Wait</span>
                          <strong className="metric-v">
                            ~{activeToken.tracking?.estimated_wait_minutes ?? 0}m
                          </strong>
                        </div>
                        <div className="ticket-cell">
                          <span className="metric-k">Now Serving</span>
                          <strong className="metric-v">
                            {activeToken.tracking?.currently_serving_code ||
                              '—'}
                          </strong>
                        </div>
                        <div className="ticket-cell">
                          <span className="metric-k">Active Counters</span>
                          <strong className="metric-v">
                            {activeToken.tracking?.active_counters_count ?? 1}
                          </strong>
                        </div>
                      </div>

                      <p className="approx-note">
                        *{' '}
                        {activeToken.tracking?.estimate_note ||
                          'Estimated wait time is approximate.'}
                      </p>

                      {activeToken.tracking_path && (
                        <div style={{ marginTop: 10 }}>
                          <button
                            type="button"
                            className="btn btn-outline-dark btn-sm"
                            onClick={() =>
                              navigateToPath(activeToken.tracking_path)
                            }
                          >
                            Open Customer Tracking Page
                          </button>
                        </div>
                      )}

                      {activeToken.history?.length > 0 && (
                        <div className="token-history-list">
                          <span className="metric-k">Token History</span>
                          {activeToken.history.map((entry) => (
                            <div key={entry.id} className="history-row">
                              <span>
                                <strong>{entry.action}</strong> ({entry.to_status})
                              </span>
                              <span>
                                {new Date(entry.created_at).toLocaleTimeString()}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="dark-empty-state" style={{ marginTop: 14 }}>
                      Join a queue or enter a token code to view live status.
                    </div>
                  )}
                </section>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
