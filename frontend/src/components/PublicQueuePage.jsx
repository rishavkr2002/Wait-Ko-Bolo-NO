import { useCallback, useEffect, useRef, useState } from 'react'
import { apiClient } from '../api/client'
import { generateClientRequestId, navigateToPath } from '../utils/publicUrl'
import { BrandLogo } from './BrandLogo'
import { DigitalTicketCard } from './DigitalTicketCard'
import { OrganizationLogo } from './OrganizationLogo'

export function PublicQueuePage({ publicSlug }) {
  const [queue, setQueue] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')

  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [customerEmail, setCustomerEmail] = useState('')
  const [emailOptIn, setEmailOptIn] = useState(false)
  const [smsOptIn, setSmsOptIn] = useState(false)
  const [joining, setJoining] = useState(false)
  const [joinError, setJoinError] = useState('')
  const [ticket, setTicket] = useState(null)

  const requestIdRef = useRef(generateClientRequestId())

  const refreshQueue = useCallback(async () => {
    try {
      const data = await apiClient.getPublicQueue(publicSlug)
      setQueue(data)
      setLoadError('')
    } catch (err) {
      setLoadError(err.message || 'Unable to load queue details.')
    } finally {
      setLoading(false)
    }
  }, [publicSlug])

  useEffect(() => {
    let active = true
    apiClient
      .getPublicQueue(publicSlug)
      .then((data) => {
        if (!active) return
        setQueue(data)
        setLoadError('')
      })
      .catch((err) => {
        if (!active) return
        setLoadError(err.message || 'Queue not found or unavailable.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    const intervalId = window.setInterval(() => {
      apiClient
        .getPublicQueue(publicSlug)
        .then((data) => {
          if (active) {
            setQueue(data)
            setLoadError('')
          }
        })
        .catch(() => {
          // Keep existing snapshot during transient network hiccups
        })
    }, 10000)

    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [publicSlug])

  async function handleJoinSubmit(event) {
    event.preventDefault()
    if (!customerName.trim() || joining) return

    setJoining(true)
    setJoinError('')
    try {
      const issued = await apiClient.joinPublicQueue(publicSlug, {
        customer_name: customerName.trim(),
        customer_phone: customerPhone.trim(),
        customer_email: customerEmail.trim(),
        email_opt_in: emailOptIn,
        sms_opt_in: smsOptIn,
        client_request_id: requestIdRef.current,
      })
      setTicket(issued)
      setCustomerName('')
      setCustomerPhone('')
      setCustomerEmail('')
      setEmailOptIn(false)
      setSmsOptIn(false)
      requestIdRef.current = generateClientRequestId()
      await refreshQueue()
    } catch (err) {
      setJoinError(err.message || 'Could not join queue. Please try again.')
      await refreshQueue()
    } finally {
      setJoining(false)
    }
  }

  const availability = queue?.availability_status || 'CLOSED'
  const statusChipClass =
    availability === 'OPEN'
      ? 'open'
      : availability === 'PAUSED'
        ? 'paused'
        : 'closed'

  return (
    <div className="public-shell">
      <header className="saas-navbar">
        <div className="container navbar-inner">
          <BrandLogo onClick={() => navigateToPath('/')} />
          <div className="public-header-actions">
            {queue?.organization_slug && (
              <button
                type="button"
                className="btn btn-outline-dark btn-sm"
                onClick={() =>
                  navigateToPath(`/display/${queue.organization_slug}`)
                }
              >
                Live Display Board
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost-dark btn-sm"
              onClick={() => navigateToPath('/')}
            >
              WKBN Home
            </button>
          </div>
        </div>
      </header>

      <main className="public-main">
        <div className="container public-container">
          {loading ? (
            <div className="dark-card">
              <div className="dark-empty-state">
                Loading queue details...
              </div>
            </div>
          ) : loadError && !queue ? (
            <div className="dark-card">
              <div className="auth-error-banner" role="alert">
                {loadError}
              </div>
              <button
                type="button"
                className="btn btn-outline-dark"
                onClick={() => navigateToPath('/')}
              >
                &larr; Return to WKBN Home
              </button>
            </div>
          ) : (
            <div className="public-queue-stack">
              <section className="dark-card public-queue-hero">
                <div className="org-hero-top">
                  <div className="org-identity">
                    <OrganizationLogo
                      key={queue.business_logo_url || queue.business_name}
                      name={queue.business_name}
                      logoUrl={queue.business_logo_url}
                      size="lg"
                    />
                    <div>
                      <div className="org-badges-row">
                        <span className="step-pill">
                          {queue.business_category}
                        </span>
                        <span className={`status-chip ${statusChipClass}`}>
                          {availability}
                        </span>
                      </div>
                      <h1 className="org-dashboard-name">{queue.name}</h1>
                      <p className="org-dashboard-desc">
                        {queue.business_name}
                        {queue.counter_name ? ` · ${queue.counter_name}` : ''}
                      </p>
                    </div>
                  </div>
                </div>

                {queue.description && (
                  <p className="public-queue-desc">{queue.description}</p>
                )}

                <div className="workspace-kpis workspace-kpis-4">
                  <div className="dark-kpi-card">
                    <span className="kpi-label">Now Serving</span>
                    <strong className="kpi-value">
                      {queue.currently_serving || '—'}
                    </strong>
                  </div>
                  <div className="dark-kpi-card">
                    <span className="kpi-label">Waiting Ahead</span>
                    <strong className="kpi-value">
                      {queue.waiting_count}
                      {queue.max_capacity ? `/${queue.max_capacity}` : ''}
                    </strong>
                  </div>
                  <div className="dark-kpi-card">
                    <span className="kpi-label">Approx. Wait</span>
                    <strong className="kpi-value">
                      ~{queue.estimated_wait_minutes}m
                    </strong>
                  </div>
                  <div className="dark-kpi-card">
                    <span className="kpi-label">Active Counters</span>
                    <strong className="kpi-value">
                      {queue.active_counters_count}
                    </strong>
                  </div>
                </div>

                <p className="approx-note">
                  * Wait times are approximate estimates based on current queue
                  pace.
                </p>
              </section>

              {ticket ? (
                <section className="public-ticket-section">
                  <div className="dark-alert success" role="status">
                    <span>
                      You&apos;re in the queue! Save or bookmark your tracking
                      link to monitor live updates.
                    </span>
                  </div>
                  <DigitalTicketCard ticket={ticket} />
                </section>
              ) : (
                <section className="dark-card">
                  <div className="dark-card-header">
                    <h2 className="dark-card-title">Join This Virtual Queue</h2>
                    <p className="dark-card-subtitle">
                      No account needed. Enter your name to claim an instant
                      digital token.
                    </p>
                  </div>

                  {joinError && (
                    <div className="auth-error-banner" role="alert">
                      {joinError}
                    </div>
                  )}

                  {!queue.is_accepting_tokens ? (
                    <div className="dark-empty-state">
                      <strong>
                        This queue is currently {availability.toLowerCase()}.
                      </strong>
                      <p style={{ marginTop: 6 }}>
                        {availability === 'FULL'
                          ? 'Maximum waiting capacity has been reached. Please check again shortly.'
                          : availability === 'PAUSED'
                            ? 'Queue intake is temporarily paused by staff.'
                            : 'This queue is not accepting new entries right now.'}
                      </p>
                    </div>
                  ) : (
                    <form
                      className="dark-form-stack"
                      onSubmit={handleJoinSubmit}
                    >
                      <div className="dark-field">
                        <label htmlFor="public-customer-name">
                          Your Name *
                        </label>
                        <input
                          id="public-customer-name"
                          type="text"
                          placeholder="Enter your full name"
                          value={customerName}
                          onChange={(e) => setCustomerName(e.target.value)}
                          disabled={joining}
                          required
                        />
                      </div>

                      <div className="dark-field">
                        <label htmlFor="public-customer-phone">
                          Phone Number (optional, e.g. +919876543210)
                        </label>
                        <input
                          id="public-customer-phone"
                          type="tel"
                          placeholder="+919876543210"
                          value={customerPhone}
                          onChange={(e) => setCustomerPhone(e.target.value)}
                          disabled={joining}
                        />
                      </div>

                      <div className="dark-field">
                        <label htmlFor="public-customer-email">
                          Email Address (optional)
                        </label>
                        <input
                          id="public-customer-email"
                          type="email"
                          placeholder="you@example.com"
                          value={customerEmail}
                          onChange={(e) => setCustomerEmail(e.target.value)}
                          disabled={joining}
                        />
                      </div>

                      <div className="public-consent-group">
                        <label className="public-consent-check">
                          <input
                            type="checkbox"
                            checked={emailOptIn}
                            onChange={(e) => setEmailOptIn(e.target.checked)}
                            disabled={joining}
                          />
                          <span>
                            I opt in to receive ticket and queue status alerts by Email.
                          </span>
                        </label>
                        <label className="public-consent-check">
                          <input
                            type="checkbox"
                            checked={smsOptIn}
                            onChange={(e) => setSmsOptIn(e.target.checked)}
                            disabled={joining}
                          />
                          <span>
                            I opt in to receive approaching-turn and called alerts by SMS.
                          </span>
                        </label>
                      </div>

                      <button
                        type="submit"
                        className="btn btn-gradient btn-lg"
                        disabled={joining}
                      >
                        {joining ? 'Issuing Your Token...' : 'Get My Digital Token'}
                      </button>
                    </form>
                  )}
                </section>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
