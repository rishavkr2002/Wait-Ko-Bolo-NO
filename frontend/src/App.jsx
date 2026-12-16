import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient } from './api/client'
import './App.css'

function App() {
  const [health, setHealth] = useState(null)
  const [apiError, setApiError] = useState('')
  const [notice, setNotice] = useState('')

  const [queues, setQueues] = useState([])
  const [loadingQueues, setLoadingQueues] = useState(true)
  const [selectedQueueId, setSelectedQueueId] = useState(null)

  const [showCreateQueue, setShowCreateQueue] = useState(false)
  const [queueName, setQueueName] = useState('')
  const [codePrefix, setCodePrefix] = useState('WKBN')
  const [avgMinutes, setAvgMinutes] = useState('5')
  const [creatingQueue, setCreatingQueue] = useState(false)

  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [joining, setJoining] = useState(false)

  const [activeToken, setActiveToken] = useState(null)
  const [lookupCode, setLookupCode] = useState('')
  const [trackingLoading, setTrackingLoading] = useState(false)

  const loadWorkspace = useCallback(async () => {
    setLoadingQueues(true)
    setApiError('')
    try {
      const [healthData, queueData] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getQueues(),
      ])
      setHealth(healthData)
      setQueues(queueData)
      setSelectedQueueId((prev) => {
        if (prev && queueData.some((q) => q.id === prev)) return prev
        return queueData.length > 0 ? queueData[0].id : null
      })
    } catch (err) {
      setHealth(null)
      setApiError(err.message || 'Unable to connect to WKBN backend API.')
    } finally {
      setLoadingQueues(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([apiClient.getHealth(), apiClient.getQueues()])
      .then(([healthData, queueData]) => {
        if (!active) return
        setHealth(healthData)
        setQueues(queueData)
        setSelectedQueueId((prev) => {
          if (prev && queueData.some((q) => q.id === prev)) return prev
          return queueData.length > 0 ? queueData[0].id : null
        })
        setApiError('')
      })
      .catch((err) => {
        if (!active) return
        setHealth(null)
        setApiError(err.message || 'Unable to connect to WKBN backend API.')
      })
      .finally(() => {
        if (active) setLoadingQueues(false)
      })
    return () => {
      active = false
    }
  }, [])

  const selectedQueue = useMemo(
    () => queues.find((q) => q.id === selectedQueueId) || null,
    [queues, selectedQueueId]
  )

  const totalWaiting = useMemo(
    () => queues.reduce((sum, q) => sum + (q.waiting_count || 0), 0),
    [queues]
  )

  async function handleCreateQueue(event) {
    event.preventDefault()
    if (!queueName.trim()) return

    setCreatingQueue(true)
    setApiError('')
    setNotice('')
    try {
      const created = await apiClient.createQueue({
        name: queueName.trim(),
        code_prefix: codePrefix.trim() || 'Q',
        avg_service_minutes: Number(avgMinutes) || 5,
      })
      setQueues((prev) => [...prev, created])
      setSelectedQueueId(created.id)
      setQueueName('')
      setShowCreateQueue(false)
      setNotice(`Queue "${created.name}" created.`)
    } catch (err) {
      setApiError(err.message)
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
      await loadWorkspace()
    } catch (err) {
      setApiError(err.message)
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
      await loadWorkspace()
      if (activeToken) {
        const refreshed = await apiClient.trackToken(activeToken.token_code)
        setActiveToken(refreshed)
      }
    } catch (err) {
      setApiError(err.message)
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
      setApiError(err.message)
    } finally {
      setTrackingLoading(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="container topbar-inner">
          <div className="brand">
            <div className="brand-badge">WKBN</div>
            <div>
              <h1 className="brand-title">Wait Ko Bolo NO</h1>
              <p className="brand-tagline">Wait Less. Live More.</p>
            </div>
          </div>

          <div className="status-group">
            <span className={`status-pill ${health ? 'online' : 'offline'}`}>
              <span className="status-dot" />
              {health
                ? `API Online (${health.database === 'ok' ? 'SQLite OK' : 'DB Issue'})`
                : 'API Offline'}
            </span>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={loadWorkspace}
            >
              Refresh
            </button>
          </div>
        </div>
      </header>

      <main className="main-content">
        <div className="container">
          <section className="hero-banner">
            <div>
              <span className="hero-eyebrow">
                Virtual Queue Management Foundation
              </span>
              <h2 className="hero-heading">
                Smart Tokens. Real-Time Tracking. Zero Physical Lines.
              </h2>
              <p className="hero-subtext">
                Create service queues, generate instant sequential tokens, and
                monitor live waiting positions powered by Django REST Framework
                and React.
              </p>
            </div>

            <div className="hero-stats">
              <div className="stat-box">
                <div className="stat-value">{queues.length}</div>
                <div className="stat-label">Active Queues</div>
              </div>
              <div className="stat-box">
                <div className="stat-value">{totalWaiting}</div>
                <div className="stat-label">Waiting Now</div>
              </div>
              <div className="stat-box">
                <div className="stat-value">
                  {health ? health.version : '—'}
                </div>
                <div className="stat-label">Platform Ver.</div>
              </div>
            </div>
          </section>

          {apiError && (
            <div className="alert error" role="alert">
              <span>{apiError}</span>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setApiError('')}
              >
                Dismiss
              </button>
            </div>
          )}

          {notice && (
            <div className="alert success" role="status">
              <span>{notice}</span>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setNotice('')}
              >
                Dismiss
              </button>
            </div>
          )}

          <div className="workspace-grid">
            <div>
              <section className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Virtual Queues</h2>
                    <p className="card-subtitle">
                      Select a queue to join or advance the service counter.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setShowCreateQueue((prev) => !prev)}
                  >
                    {showCreateQueue ? 'Close Form' : '+ New Queue'}
                  </button>
                </div>

                {showCreateQueue && (
                  <form
                    className="form-stack"
                    onSubmit={handleCreateQueue}
                    style={{ marginBottom: 18 }}
                  >
                    <div className="field">
                      <label htmlFor="queue-name">Queue Name</label>
                      <input
                        id="queue-name"
                        type="text"
                        placeholder="e.g., General Consultation Desk"
                        value={queueName}
                        onChange={(e) => setQueueName(e.target.value)}
                        required
                      />
                    </div>
                    <div className="form-row">
                      <div className="field">
                        <label htmlFor="code-prefix">Token Prefix</label>
                        <input
                          id="code-prefix"
                          type="text"
                          maxLength={8}
                          placeholder="WKBN"
                          value={codePrefix}
                          onChange={(e) => setCodePrefix(e.target.value)}
                        />
                      </div>
                      <div className="field">
                        <label htmlFor="avg-minutes">
                          Avg. Service Time (min)
                        </label>
                        <input
                          id="avg-minutes"
                          type="number"
                          min={1}
                          max={120}
                          value={avgMinutes}
                          onChange={(e) => setAvgMinutes(e.target.value)}
                        />
                      </div>
                    </div>
                    <div>
                      <button
                        type="submit"
                        className="btn btn-primary"
                        disabled={creatingQueue}
                      >
                        {creatingQueue ? 'Creating...' : 'Create Virtual Queue'}
                      </button>
                    </div>
                  </form>
                )}

                {loadingQueues ? (
                  <div className="empty-state">Loading queues...</div>
                ) : queues.length === 0 ? (
                  <div className="empty-state">
                    No queues created yet. Click <strong>+ New Queue</strong> to
                    create your first virtual queue.
                  </div>
                ) : (
                  <div className="queue-list">
                    {queues.map((queue) => (
                      <article
                        key={queue.id}
                        className={`queue-item ${
                          queue.id === selectedQueueId ? 'selected' : ''
                        }`}
                      >
                        <div className="queue-item-top">
                          <div>
                            <h3 className="queue-name">{queue.name}</h3>
                            <p className="queue-org">
                              {queue.organization_name} &middot; Prefix{' '}
                              <code>{queue.code_prefix}</code>
                            </p>
                          </div>
                          <span
                            className={`badge ${queue.status.toLowerCase()}`}
                          >
                            {queue.status}
                          </span>
                        </div>

                        <div className="queue-metrics">
                          <div>
                            <div className="metric-label">Now Serving</div>
                            <div className="metric-value">
                              {queue.currently_serving || '—'}
                            </div>
                          </div>
                          <div>
                            <div className="metric-label">Waiting</div>
                            <div className="metric-value">
                              {queue.waiting_count}
                            </div>
                          </div>
                          <div>
                            <div className="metric-label">Est. Wait</div>
                            <div className="metric-value">
                              {queue.estimated_wait_minutes}m
                            </div>
                          </div>
                        </div>

                        <div className="queue-actions">
                          <button
                            type="button"
                            className="btn btn-primary"
                            onClick={() => setSelectedQueueId(queue.id)}
                          >
                            {queue.id === selectedQueueId
                              ? 'Selected for Join'
                              : 'Select Queue'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary"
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
            </div>

            <div>
              <section className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Join Virtual Queue</h2>
                    <p className="card-subtitle">
                      {selectedQueue
                        ? `Issuing token for: ${selectedQueue.name}`
                        : 'Create or select a queue on the left'}
                    </p>
                  </div>
                </div>

                <form className="form-stack" onSubmit={handleJoinQueue}>
                  <div className="field">
                    <label htmlFor="customer-name">Customer Name</label>
                    <input
                      id="customer-name"
                      type="text"
                      placeholder="Enter full name"
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      disabled={!selectedQueue}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="customer-phone">
                      Phone Number (optional)
                    </label>
                    <input
                      id="customer-phone"
                      type="tel"
                      placeholder="+91 98765 43210"
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      disabled={!selectedQueue}
                    />
                  </div>
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={!selectedQueue || joining}
                  >
                    {joining ? 'Generating Token...' : 'Get My Token'}
                  </button>
                </form>
              </section>

              <section className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Live Token Tracker</h2>
                    <p className="card-subtitle">
                      Look up any issued token code (e.g., WKBN-001).
                    </p>
                  </div>
                </div>

                <form className="form-stack" onSubmit={handleTrackToken}>
                  <div className="form-row">
                    <div className="field">
                      <input
                        type="text"
                        placeholder="Enter token code"
                        value={lookupCode}
                        onChange={(e) => setLookupCode(e.target.value)}
                      />
                    </div>
                    <button
                      type="submit"
                      className="btn btn-secondary"
                      disabled={trackingLoading}
                    >
                      {trackingLoading ? 'Checking...' : 'Track Token'}
                    </button>
                  </div>
                </form>

                {activeToken ? (
                  <div className="token-ticket">
                    <div className="metric-label">
                      {activeToken.queue_name} &middot; {activeToken.status}
                    </div>
                    <div className="token-code">{activeToken.token_code}</div>
                    <div>
                      Customer: <strong>{activeToken.customer_name}</strong>
                    </div>

                    <div className="token-grid">
                      <div className="token-detail">
                        <div className="metric-label">Ahead of You</div>
                        <div className="metric-value">
                          {activeToken.tracking?.position_ahead ?? 0}
                        </div>
                      </div>
                      <div className="token-detail">
                        <div className="metric-label">Est. Wait</div>
                        <div className="metric-value">
                          {activeToken.tracking?.estimated_wait_minutes ?? 0}m
                        </div>
                      </div>
                      <div className="token-detail">
                        <div className="metric-label">Now Serving</div>
                        <div className="metric-value">
                          {activeToken.tracking?.currently_serving_code || '—'}
                        </div>
                      </div>
                      <div className="token-detail">
                        <div className="metric-label">Status</div>
                        <div className="metric-value">{activeToken.status}</div>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="empty-state" style={{ marginTop: 14 }}>
                    Join a queue or enter a token code to view live status.
                  </div>
                )}
              </section>
            </div>
          </div>
        </div>
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <span>
            <strong>Wait Ko Bolo NO (WKBN)</strong> &mdash; Wait Less. Live More.
          </span>
          <span>Foundation Phase &middot; Django REST + React Vite</span>
        </div>
      </footer>
    </div>
  )
}

export default App
