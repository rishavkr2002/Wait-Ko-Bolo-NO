import { useCallback, useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import { navigateToPath } from '../utils/publicUrl'
import { BrandLogo } from './BrandLogo'
import { DigitalTicketCard } from './DigitalTicketCard'

const POLL_INTERVAL_MS = 5000

export function PublicTokenTrackingPage({ trackingToken }) {
  const [ticket, setTicket] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  const fetchLatest = useCallback(async () => {
    setRefreshing(true)
    try {
      const data = await apiClient.trackPublicToken(trackingToken)
      setTicket(data)
      setErrorMessage('')
    } catch (err) {
      setErrorMessage(err.message || 'Unable to refresh token status.')
    } finally {
      setRefreshing(false)
      setLoading(false)
    }
  }, [trackingToken])

  useEffect(() => {
    let active = true
    apiClient
      .trackPublicToken(trackingToken)
      .then((data) => {
        if (!active) return
        setTicket(data)
        setErrorMessage('')
      })
      .catch((err) => {
        if (!active) return
        setErrorMessage(err.message || 'Tracking token not found.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    const intervalId = window.setInterval(() => {
      apiClient
        .trackPublicToken(trackingToken)
        .then((data) => {
          if (active) {
            setTicket(data)
            setErrorMessage('')
          }
        })
        .catch(() => {
          // Preserve current ticket display if transient error occurs
        })
    }, POLL_INTERVAL_MS)

    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [trackingToken])

  return (
    <div className="public-shell">
      <header className="saas-navbar">
        <div className="container navbar-inner">
          <BrandLogo onClick={() => navigateToPath('/')} />
          <div className="public-header-actions">
            <span className="api-pill online">
              <span className="api-dot" />
              Auto-Updating (5s)
            </span>
            <button
              type="button"
              className="btn btn-outline-dark btn-sm"
              onClick={fetchLatest}
              disabled={refreshing}
            >
              {refreshing ? 'Refreshing...' : 'Refresh Now'}
            </button>
          </div>
        </div>
      </header>

      <main className="public-main">
        <div className="container public-container">
          {loading ? (
            <div className="dark-card">
              <div className="dark-empty-state">
                Loading your live token status...
              </div>
            </div>
          ) : errorMessage && !ticket ? (
            <div className="dark-card">
              <div className="auth-error-banner" role="alert">
                {errorMessage}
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
              {ticket.status === 'SERVING' && (
                <div className="dark-alert success" role="status">
                  <span>
                    <strong>It&apos;s your turn!</strong> Please proceed to{' '}
                    <strong>{ticket.counter_name || 'the counter'}</strong>.
                  </span>
                </div>
              )}

              {ticket.status === 'SKIPPED' && (
                <div className="auth-info-banner" role="status">
                  <strong>Token Skipped:</strong> Your token was marked as
                  skipped. Please check with the service desk to be recalled.
                </div>
              )}

              {ticket.status === 'COMPLETED' && (
                <div className="dark-alert success" role="status">
                  <span>
                    <strong>Service Completed:</strong> Thank you for visiting{' '}
                    {ticket.business_name}. Wait Less. Live More.
                  </span>
                </div>
              )}

              <DigitalTicketCard
                ticket={ticket}
                showOpenTrackerButton={false}
              />

              <section className="dark-card">
                <div className="dark-card-header org-section-head">
                  <div>
                    <h2 className="dark-card-title">Live Status &amp; Updates</h2>
                    <p className="dark-card-subtitle">
                      Last updated:{' '}
                      {ticket.last_updated
                        ? new Date(ticket.last_updated).toLocaleTimeString()
                        : '—'}
                    </p>
                  </div>
                  {ticket.queue_public_slug && (
                    <button
                      type="button"
                      className="btn btn-outline-dark btn-sm"
                      onClick={() =>
                        navigateToPath(`/q/${ticket.queue_public_slug}`)
                      }
                    >
                      View Queue Page
                    </button>
                  )}
                </div>

                <div className="notif-status-box">
                  <span className="metric-k">Notification Delivery</span>
                  <p className="dark-queue-meta" style={{ marginTop: 4 }}>
                    {ticket.notification_capabilities?.status_message ||
                      'Notification delivery is not enabled.'}
                  </p>
                </div>

                {ticket.history?.length > 0 && (
                  <div className="token-history-list" style={{ marginTop: 16 }}>
                    <span className="metric-k">Status Timeline</span>
                    {ticket.history.map((entry) => (
                      <div key={entry.id} className="history-row">
                        <span>
                          <strong>{entry.action}</strong> &rarr;{' '}
                          {entry.to_status}
                          {entry.counter_name
                            ? ` (${entry.counter_name})`
                            : ''}
                        </span>
                        <span>
                          {new Date(entry.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
