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

  const [prefDraft, setPrefDraft] = useState(null)
  const [contactEmail, setContactEmail] = useState('')
  const [contactPhone, setContactPhone] = useState('')
  const [savingPrefs, setSavingPrefs] = useState(false)
  const [prefNotice, setPrefNotice] = useState('')
  const [prefError, setPrefError] = useState('')

  const activePrefs = prefDraft ||
    ticket?.notification_preferences || {
      email_opt_in: false,
      sms_opt_in: false,
      queue_status_updates: true,
      approaching_turn_alerts: true,
      token_called_alerts: true,
      has_email: false,
      has_phone: false,
      masked_email: '',
      masked_phone: '',
    }

  function updatePrefField(field, value) {
    setPrefDraft({
      ...activePrefs,
      [field]: value,
    })
  }

  async function handleSavePreferences(event) {
    event.preventDefault()
    if (savingPrefs) return
    setSavingPrefs(true)
    setPrefNotice('')
    setPrefError('')
    try {
      const payload = {
        email_opt_in: Boolean(activePrefs.email_opt_in),
        sms_opt_in: Boolean(activePrefs.sms_opt_in),
        queue_status_updates: Boolean(activePrefs.queue_status_updates),
        approaching_turn_alerts: Boolean(activePrefs.approaching_turn_alerts),
        token_called_alerts: Boolean(activePrefs.token_called_alerts),
      }
      if (contactEmail.trim()) {
        payload.customer_email = contactEmail.trim()
      }
      if (contactPhone.trim()) {
        payload.customer_phone = contactPhone.trim()
      }
      const res = await apiClient.updatePublicTokenPreferences(
        trackingToken,
        payload
      )
      setTicket((prev) =>
        prev
          ? {
              ...prev,
              notification_preferences: res.preferences,
              notification_capabilities: res.capabilities,
            }
          : prev
      )
      setPrefDraft(null)
      setContactEmail('')
      setContactPhone('')
      setPrefNotice(res.detail || 'Notification preferences saved.')
    } catch (err) {
      setPrefError(err.message || 'Could not update notification preferences.')
    } finally {
      setSavingPrefs(false)
    }
  }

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
              Live Updates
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

                <form
                  className="dark-form-stack"
                  style={{ marginTop: 18 }}
                  onSubmit={handleSavePreferences}
                >
                  <div>
                    <h3 className="dark-card-title" style={{ fontSize: '1rem' }}>
                      Your Notification Preferences
                    </h3>
                    <p className="dark-card-subtitle">
                      Choose whether you&apos;d like Email or SMS alerts for your ticket updates.
                    </p>
                  </div>

                  {prefError && (
                    <div className="auth-error-banner" role="alert">
                      {prefError}
                    </div>
                  )}
                  {prefNotice && (
                    <div className="dark-alert success" role="status">
                      <span>{prefNotice}</span>
                    </div>
                  )}

                  <div className="public-consent-group">
                    <label className="public-consent-check">
                      <input
                        type="checkbox"
                        checked={Boolean(activePrefs.email_opt_in)}
                        onChange={(e) =>
                          updatePrefField('email_opt_in', e.target.checked)
                        }
                      />
                      <span>
                        Email Notifications
                        {activePrefs.masked_email
                          ? ` (${activePrefs.masked_email})`
                          : ''}
                      </span>
                    </label>
                    <label className="public-consent-check">
                      <input
                        type="checkbox"
                        checked={Boolean(activePrefs.sms_opt_in)}
                        onChange={(e) =>
                          updatePrefField('sms_opt_in', e.target.checked)
                        }
                      />
                      <span>
                        SMS Notifications
                        {activePrefs.masked_phone
                          ? ` (${activePrefs.masked_phone})`
                          : ''}
                      </span>
                    </label>
                  </div>

                  {(activePrefs.email_opt_in && !activePrefs.has_email) && (
                    <div className="dark-field">
                      <label htmlFor="track-pref-email">Email Address *</label>
                      <input
                        id="track-pref-email"
                        type="email"
                        placeholder="you@example.com"
                        value={contactEmail}
                        onChange={(e) => setContactEmail(e.target.value)}
                      />
                    </div>
                  )}

                  {(activePrefs.sms_opt_in && !activePrefs.has_phone) && (
                    <div className="dark-field">
                      <label htmlFor="track-pref-phone">
                        Phone Number (with country code, e.g. +919876543210) *
                      </label>
                      <input
                        id="track-pref-phone"
                        type="tel"
                        placeholder="+919876543210"
                        value={contactPhone}
                        onChange={(e) => setContactPhone(e.target.value)}
                      />
                    </div>
                  )}

                  <div className="public-consent-group">
                    <label className="public-consent-check">
                      <input
                        type="checkbox"
                        checked={Boolean(activePrefs.approaching_turn_alerts)}
                        onChange={(e) =>
                          updatePrefField(
                            'approaching_turn_alerts',
                            e.target.checked
                          )
                        }
                      />
                      <span>Approaching-turn alerts</span>
                    </label>
                    <label className="public-consent-check">
                      <input
                        type="checkbox"
                        checked={Boolean(activePrefs.token_called_alerts)}
                        onChange={(e) =>
                          updatePrefField('token_called_alerts', e.target.checked)
                        }
                      />
                      <span>Token called / recalled alerts</span>
                    </label>
                    <label className="public-consent-check">
                      <input
                        type="checkbox"
                        checked={Boolean(activePrefs.queue_status_updates)}
                        onChange={(e) =>
                          updatePrefField('queue_status_updates', e.target.checked)
                        }
                      />
                      <span>Queue join, pause/resume &amp; completion updates</span>
                    </label>
                  </div>

                  <div>
                    <button
                      type="submit"
                      className="btn btn-outline-dark btn-sm"
                      disabled={savingPrefs}
                    >
                      {savingPrefs
                        ? 'Saving Preferences...'
                        : 'Save Notification Preferences'}
                    </button>
                  </div>
                </form>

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
