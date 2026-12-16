import { useCallback, useEffect, useState } from 'react'
import { apiClient } from '../api/client'

const CONFIGURABLE_EVENTS = [
  { key: 'QUEUE_JOINED', label: 'Queue Joined' },
  { key: 'APPROACHING_TURN', label: 'Approaching Turn' },
  { key: 'TOKEN_CALLED', label: 'Token Called / Recalled' },
  { key: 'SERVICE_COMPLETED', label: 'Service Completed' },
  { key: 'TOKEN_SKIPPED', label: 'Token Skipped' },
  { key: 'QUEUE_PAUSED', label: 'Queue Paused' },
  { key: 'QUEUE_RESUMED', label: 'Queue Resumed' },
]

function deliveryStatusChipClass(deliveryStatus) {
  if (deliveryStatus === 'SENT' || deliveryStatus === 'DELIVERED') return 'open'
  if (deliveryStatus === 'PENDING' || deliveryStatus === 'PROCESSING') return 'paused'
  if (deliveryStatus === 'FAILED') return 'closed'
  return 'paused'
}

export function NotificationCenterPanel({
  organization,
  notificationCenter,
  onRefreshCenter,
  onMarkRead,
  onMarkAllRead,
  onUnauthorized,
  onNavigateTab,
}) {
  const [subTab, setSubTab] = useState('monitoring')
  const [statusFilter, setStatusFilter] = useState('')
  const [channelFilter, setChannelFilter] = useState('')
  const [filteredCenter, setFilteredCenter] = useState(null)
  const [loadingEvents, setLoadingEvents] = useState(false)
  const [retryingId, setRetryingId] = useState(null)

  const [settingsData, setSettingsData] = useState(null)
  const [savingSettings, setSavingSettings] = useState(false)

  const [panelError, setPanelError] = useState('')
  const [panelSuccess, setPanelSuccess] = useState('')

  const activeCenter = filteredCenter || notificationCenter
  const capabilities = activeCenter?.capabilities || {}
  const summary = activeCenter?.delivery_summary || {}
  const events = activeCenter?.delivery_events || []
  const inboxItems = notificationCenter?.in_app_notifications || []
  const unreadCount = notificationCenter?.unread_count || 0
  const canManage = Boolean(notificationCenter?.can_manage_settings)

  const loadFilteredCenter = useCallback(
    async (nextStatus = statusFilter, nextChannel = channelFilter) => {
      if (!organization) return
      setLoadingEvents(true)
      setPanelError('')
      try {
        const res = await apiClient.getNotificationCenter(organization.id, {
          delivery_status: nextStatus,
          channel: nextChannel,
        })
        setFilteredCenter(res)
      } catch (err) {
        if (err.status === 401) {
          onUnauthorized()
          return
        }
        setPanelError(err.message || 'Failed to load notification delivery logs.')
      } finally {
        setLoadingEvents(false)
      }
    },
    [organization, statusFilter, channelFilter, onUnauthorized]
  )

  const loadSettings = useCallback(async () => {
    if (!organization) return
    setPanelError('')
    try {
      const res = await apiClient.getNotificationSettings(organization.id)
      setSettingsData(res)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setPanelError(err.message || 'Unable to load notification settings.')
    }
  }, [organization, onUnauthorized])

  useEffect(() => {
    if (subTab !== 'settings' || !organization || settingsData) {
      return undefined
    }
    let active = true
    apiClient
      .getNotificationSettings(organization.id)
      .then((res) => {
        if (active) setSettingsData(res)
      })
      .catch((err) => {
        if (!active) return
        if (err.status === 401) {
          onUnauthorized()
          return
        }
        setPanelError(err.message || 'Unable to load notification settings.')
      })
    return () => {
      active = false
    }
  }, [subTab, organization, settingsData, onUnauthorized])

  async function handleFilterChange(nextStatus, nextChannel) {
    setStatusFilter(nextStatus)
    setChannelFilter(nextChannel)
    await loadFilteredCenter(nextStatus, nextChannel)
  }

  async function handleRetry(eventId) {
    setRetryingId(eventId)
    setPanelError('')
    setPanelSuccess('')
    try {
      const res = await apiClient.retryNotificationEvent(eventId)
      setPanelSuccess(res.detail || 'Notification retry executed.')
      await onRefreshCenter()
      await loadFilteredCenter(statusFilter, channelFilter)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setPanelError(err.message || 'Retry failed or notification is not eligible.')
    } finally {
      setRetryingId(null)
    }
  }

  function handleToggleChannelEvent(channel, eventKey) {
    if (!settingsData) return
    const currentMap = settingsData.enabled_events || {}
    const currentList = currentMap[channel] || []
    const exists = currentList.includes(eventKey)
    const updatedList = exists
      ? currentList.filter((ev) => ev !== eventKey)
      : [...currentList, eventKey]
    setSettingsData({
      ...settingsData,
      enabled_events: {
        ...currentMap,
        [channel]: updatedList,
      },
    })
  }

  async function handleSaveSettings(event) {
    event.preventDefault()
    if (!organization || !settingsData || !canManage) return
    setSavingSettings(true)
    setPanelError('')
    setPanelSuccess('')
    try {
      const updated = await apiClient.updateNotificationSettings(organization.id, {
        email_enabled: Boolean(settingsData.email_enabled),
        sms_enabled: Boolean(settingsData.sms_enabled),
        in_app_enabled: Boolean(settingsData.in_app_enabled),
        enabled_events: settingsData.enabled_events,
        approaching_turn_threshold: Number(settingsData.approaching_turn_threshold) || 2,
        max_retry_attempts: Number(settingsData.max_retry_attempts) || 3,
        retry_backoff_seconds: Number(settingsData.retry_backoff_seconds) || 60,
      })
      setSettingsData(updated)
      setPanelSuccess('Notification settings updated.')
      await onRefreshCenter()
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setPanelError(err.message || 'Could not update notification settings.')
    } finally {
      setSavingSettings(false)
    }
  }

  return (
    <div className="workspace-content-stack">
      <div className="dark-card">
        <div className="dark-card-header org-section-head">
          <div>
            <h2 className="dark-card-title">Notifications &amp; Communication</h2>
            <p className="dark-card-subtitle">
              In-app inbox, provider configuration status, delivery monitoring, and organization channel rules.
            </p>
          </div>
          <div className="org-action-cluster">
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'monitoring' ? 'btn-gradient' : 'btn-outline-dark'}`}
              onClick={() => setSubTab('monitoring')}
            >
              Delivery Monitor ({summary.total ?? 0})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'inbox' ? 'btn-gradient' : 'btn-outline-dark'}`}
              onClick={() => setSubTab('inbox')}
            >
              In-App Inbox ({unreadCount})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${subTab === 'settings' ? 'btn-gradient' : 'btn-outline-dark'}`}
              onClick={() => {
                setSubTab('settings')
                if (!settingsData) loadSettings()
              }}
            >
              Channel Settings
            </button>
          </div>
        </div>

        <div className="notif-provider-banner">
          <div className="notif-cap-pill">
            <span>Email:</span>{' '}
            <strong>
              {capabilities.email_enabled
                ? `${capabilities.email_provider?.toUpperCase()} Ready`
                : 'Not Configured'}
            </strong>
          </div>
          <div className="notif-cap-pill">
            <span>SMS:</span>{' '}
            <strong>
              {capabilities.sms_enabled
                ? `${capabilities.sms_provider?.toUpperCase()} Ready`
                : 'Not Configured'}
            </strong>
          </div>
          <div className="notif-cap-pill">
            <span>Worker:</span>{' '}
            <strong>
              {capabilities.worker_mode === 'async_worker'
                ? 'Background Worker'
                : 'On-Commit Inline'}
            </strong>
          </div>
        </div>
        <p className="approx-note" style={{ marginTop: 8 }}>
          {capabilities.status_message ||
            'Configure SMTP or SMS credentials in backend environment variables to enable external delivery.'}
        </p>

        {panelError && (
          <div className="dark-alert error" role="alert" style={{ marginTop: 12 }}>
            <span>{panelError}</span>
          </div>
        )}
        {panelSuccess && (
          <div className="dark-alert success" role="status" style={{ marginTop: 12 }}>
            <span>{panelSuccess}</span>
          </div>
        )}
      </div>

      {subTab === 'monitoring' && (
        <>
          <div className="workspace-kpis workspace-kpis-4">
            <div className="dark-kpi-card">
              <span className="kpi-label">Total Recorded</span>
              <strong className="kpi-value">{summary.total ?? 0}</strong>
            </div>
            <div className="dark-kpi-card">
              <span className="kpi-label">Sent / Delivered</span>
              <strong className="kpi-value">
                {(summary.sent ?? 0) + (summary.delivered ?? 0)}
              </strong>
            </div>
            <div className="dark-kpi-card">
              <span className="kpi-label">Pending / Failed</span>
              <strong className="kpi-value">
                {(summary.pending ?? 0) + (summary.processing ?? 0)} / {summary.failed ?? 0}
              </strong>
            </div>
            <div className="dark-kpi-card">
              <span className="kpi-label">Not Configured</span>
              <strong className="kpi-value">{summary.not_configured ?? 0}</strong>
            </div>
          </div>

          <div className="dark-card">
            <div className="dark-card-header org-section-head">
              <div>
                <h3 className="dark-card-title">Delivery Log &amp; Retries</h3>
                <p className="dark-card-subtitle">
                  Audit trail without exposing customer phone numbers or email credentials.
                </p>
              </div>
              <div className="notif-filters-row">
                <select
                  aria-label="Filter by delivery status"
                  className="dark-select-sm"
                  value={statusFilter}
                  onChange={(e) => handleFilterChange(e.target.value, channelFilter)}
                >
                  <option value="">All Statuses</option>
                  <option value="PENDING">Pending</option>
                  <option value="PROCESSING">Processing</option>
                  <option value="SENT">Sent</option>
                  <option value="DELIVERED">Delivered</option>
                  <option value="FAILED">Failed</option>
                  <option value="NOT_CONFIGURED">Not Configured</option>
                  <option value="CANCELLED">Cancelled</option>
                </select>
                <select
                  aria-label="Filter by channel"
                  className="dark-select-sm"
                  value={channelFilter}
                  onChange={(e) => handleFilterChange(statusFilter, e.target.value)}
                >
                  <option value="">All Channels</option>
                  <option value="EMAIL">Email</option>
                  <option value="SMS">SMS</option>
                  <option value="NONE">Audit Only</option>
                </select>
                <button
                  type="button"
                  className="btn btn-outline-dark btn-sm"
                  onClick={() => loadFilteredCenter(statusFilter, channelFilter)}
                  disabled={loadingEvents}
                >
                  {loadingEvents ? 'Refreshing...' : 'Refresh'}
                </button>
              </div>
            </div>

            {events.length === 0 ? (
              <div className="dark-empty-state">
                No notification delivery records match the current filters.
              </div>
            ) : (
              <div className="table-scroll-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Token / Queue</th>
                      <th>Event</th>
                      <th>Channel</th>
                      <th>Status</th>
                      <th>Attempts</th>
                      <th>Details</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((ev) => (
                      <tr key={ev.id}>
                        <td>
                          <strong>{ev.token_code || '—'}</strong>
                          <div className="dark-queue-meta">{ev.queue_name}</div>
                        </td>
                        <td>{ev.event_type}</td>
                        <td>{ev.channel}</td>
                        <td>
                          <span
                            className={`status-chip ${deliveryStatusChipClass(ev.delivery_status)}`}
                          >
                            {ev.delivery_status}
                          </span>
                        </td>
                        <td>
                          {ev.attempt_count}/{ev.max_attempts}
                        </td>
                        <td>
                          <div>{ev.detail_message || '—'}</div>
                          {ev.failure_reason && (
                            <div className="notif-failure-note">{ev.failure_reason}</div>
                          )}
                          {ev.provider_message_id && (
                            <div className="dark-queue-meta">
                              Ref: {ev.provider_message_id}
                            </div>
                          )}
                        </td>
                        <td>
                          {ev.retry_eligible && canManage ? (
                            <button
                              type="button"
                              className="btn btn-outline-dark btn-sm"
                              onClick={() => handleRetry(ev.id)}
                              disabled={retryingId === ev.id}
                            >
                              {retryingId === ev.id ? 'Retrying...' : 'Retry'}
                            </button>
                          ) : (
                            <span className="dark-queue-meta">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {subTab === 'inbox' && (
        <div className="dark-card">
          <div className="dark-card-header org-section-head">
            <div>
              <h3 className="dark-card-title">In-App Notification Inbox</h3>
              <p className="dark-card-subtitle">
                Private activity feed for {organization?.name} ({unreadCount} unread).
              </p>
            </div>
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={onMarkAllRead}
              disabled={unreadCount === 0}
            >
              Mark All Read
            </button>
          </div>

          {inboxItems.length === 0 ? (
            <div className="dark-empty-state">
              No in-app notifications recorded yet.
            </div>
          ) : (
            <div className="notif-inbox-list">
              {inboxItems.map((item) => (
                <div
                  key={item.id}
                  className={`notif-inbox-card ${item.is_read ? 'read' : 'unread'}`}
                >
                  <div className="notif-inbox-main">
                    <div className="notif-item-top">
                      <span className="notif-category-chip">
                        {item.category.replace('_', ' ')}
                      </span>
                      <span className="notif-time-meta">
                        {new Date(item.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="notif-item-title">
                      {!item.is_read && <span className="notif-unread-dot" />}
                      <strong>{item.title}</strong>
                    </div>
                    <p className="notif-item-msg">{item.message}</p>
                  </div>
                  <div className="notif-inbox-actions">
                    {item.action_tab && (
                      <button
                        type="button"
                        className="btn btn-ghost-dark btn-sm"
                        onClick={() => onNavigateTab(item.action_tab)}
                      >
                        Open
                      </button>
                    )}
                    {!item.is_read && (
                      <button
                        type="button"
                        className="btn btn-outline-dark btn-sm"
                        onClick={() => onMarkRead(item.id)}
                      >
                        Mark Read
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {subTab === 'settings' && (
        <div className="dark-card">
          <div className="dark-card-header">
            <h3 className="dark-card-title">Organization Notification Settings</h3>
            <p className="dark-card-subtitle">
              {canManage
                ? 'Choose which channels and events trigger customer and team notifications.'
                : 'Read-only view. Only organization owners and managers can change settings.'}
            </p>
          </div>

          {!settingsData ? (
            <div className="dark-empty-state">Loading notification settings...</div>
          ) : (
            <form className="dark-form-stack" onSubmit={handleSaveSettings}>
              <div className="notif-channel-grid">
                <label className="notif-toggle-card">
                  <input
                    type="checkbox"
                    checked={Boolean(settingsData.email_enabled)}
                    disabled={!canManage}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        email_enabled: e.target.checked,
                      })
                    }
                  />
                  <div>
                    <strong>Email Notifications</strong>
                    <span>
                      {capabilities.email_enabled
                        ? `Provider: ${capabilities.email_provider}`
                        : 'SMTP not configured on backend'}
                    </span>
                  </div>
                </label>

                <label className="notif-toggle-card">
                  <input
                    type="checkbox"
                    checked={Boolean(settingsData.sms_enabled)}
                    disabled={!canManage}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        sms_enabled: e.target.checked,
                      })
                    }
                  />
                  <div>
                    <strong>SMS Notifications</strong>
                    <span>
                      {capabilities.sms_enabled
                        ? `Provider: ${capabilities.sms_provider}`
                        : 'SMS gateway not configured on backend'}
                    </span>
                  </div>
                </label>

                <label className="notif-toggle-card">
                  <input
                    type="checkbox"
                    checked={Boolean(settingsData.in_app_enabled)}
                    disabled={!canManage}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        in_app_enabled: e.target.checked,
                      })
                    }
                  />
                  <div>
                    <strong>In-App Alerts</strong>
                    <span>Workspace bell &amp; activity feed</span>
                  </div>
                </label>
              </div>

              <div className="dark-field-row">
                <div className="dark-field">
                  <label htmlFor="notif-approaching-threshold">
                    Approaching Turn Threshold (ahead)
                  </label>
                  <input
                    id="notif-approaching-threshold"
                    type="number"
                    min="0"
                    max="10"
                    disabled={!canManage}
                    value={settingsData.approaching_turn_threshold ?? 2}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        approaching_turn_threshold: e.target.value,
                      })
                    }
                  />
                </div>
                <div className="dark-field">
                  <label htmlFor="notif-max-retries">Max Retry Attempts</label>
                  <input
                    id="notif-max-retries"
                    type="number"
                    min="1"
                    max="10"
                    disabled={!canManage}
                    value={settingsData.max_retry_attempts ?? 3}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        max_retry_attempts: e.target.value,
                      })
                    }
                  />
                </div>
                <div className="dark-field">
                  <label htmlFor="notif-retry-backoff">Retry Backoff (sec)</label>
                  <input
                    id="notif-retry-backoff"
                    type="number"
                    min="10"
                    max="3600"
                    disabled={!canManage}
                    value={settingsData.retry_backoff_seconds ?? 60}
                    onChange={(e) =>
                      setSettingsData({
                        ...settingsData,
                        retry_backoff_seconds: e.target.value,
                      })
                    }
                  />
                </div>
              </div>

              <div className="table-scroll-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Event Trigger</th>
                      <th>Email</th>
                      <th>SMS</th>
                      <th>In-App</th>
                    </tr>
                  </thead>
                  <tbody>
                    {CONFIGURABLE_EVENTS.map((ev) => (
                      <tr key={ev.key}>
                        <td>{ev.label}</td>
                        {['EMAIL', 'SMS', 'IN_APP'].map((ch) => (
                          <td key={ch}>
                            <input
                              type="checkbox"
                              aria-label={`${ev.label} ${ch}`}
                              disabled={!canManage}
                              checked={Boolean(
                                settingsData.enabled_events?.[ch]?.includes(ev.key)
                              )}
                              onChange={() => handleToggleChannelEvent(ch, ev.key)}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {canManage && (
                <div>
                  <button
                    type="submit"
                    className="btn btn-gradient"
                    disabled={savingSettings}
                  >
                    {savingSettings ? 'Saving Settings...' : 'Save Notification Settings'}
                  </button>
                </div>
              )}
            </form>
          )}
        </div>
      )}
    </div>
  )
}
