import { useState } from 'react'
import { buildPublicUrl, navigateToPath } from '../utils/publicUrl'
import { OrganizationLogo } from './OrganizationLogo'

export function DigitalTicketCard({ ticket, showOpenTrackerButton = true }) {
  const [copied, setCopied] = useState(false)
  const [shareNote, setShareNote] = useState('')

  const trackingPath = ticket.tracking_path || `/track/${ticket.tracking_token}`
  const trackingUrl = buildPublicUrl(trackingPath)

  const statusClass =
    ticket.status === 'SERVING'
      ? 'serving'
      : ticket.status === 'SKIPPED'
        ? 'paused'
        : ticket.status === 'COMPLETED'
          ? 'open'
          : 'open'

  async function handleCopyTrackingLink() {
    setShareNote('')
    try {
      await navigator.clipboard.writeText(trackingUrl)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setShareNote('Copy the tracking URL below to reopen your ticket.')
    }
  }

  async function handleShareTicket() {
    setShareNote('')
    if (navigator.share) {
      try {
        await navigator.share({
          title: `WKBN Token ${ticket.token_code}`,
          text: `Track live queue status for ${ticket.token_code} at ${ticket.business_name}.`,
          url: trackingUrl,
        })
        return
      } catch {
        // Fallback to clipboard copy
      }
    }
    await handleCopyTrackingLink()
    setShareNote('Ticket tracking link copied to clipboard.')
  }

  return (
    <article className="digital-ticket-card">
      <div className="ticket-brand-row">
        <div className="org-identity" style={{ alignItems: 'center' }}>
          <OrganizationLogo
            key={ticket.business_logo_url || ticket.business_name}
            name={ticket.business_name}
            logoUrl={ticket.business_logo_url}
            size="md"
          />
          <div>
            <div className="ticket-business-name">{ticket.business_name}</div>
            <div className="dark-queue-meta">
              {ticket.queue_name}
              {ticket.counter_name ? ` · ${ticket.counter_name}` : ''}
            </div>
          </div>
        </div>
        <span className={`status-chip ${statusClass}`}>{ticket.status}</span>
      </div>

      <div className="ticket-hero-strip">
        <div>
          <span className="metric-k">Your Token Number</span>
          <div className="digital-ticket-code">{ticket.token_code}</div>
          <div className="ticket-customer">
            Guest: <strong>{ticket.customer_name}</strong>
          </div>
        </div>
        <div className="ticket-joined-meta">
          <span className="metric-k">Joined</span>
          <strong className="org-contact-val">
            {new Date(ticket.joined_at).toLocaleString()}
          </strong>
        </div>
      </div>

      <div className="ticket-grid ticket-grid-4">
        <div className="ticket-cell">
          <span className="metric-k">People Ahead</span>
          <strong className="metric-v">
            {ticket.tracking?.position_ahead ?? 0}
          </strong>
        </div>
        <div className="ticket-cell">
          <span className="metric-k">Est. Wait (Approx.)</span>
          <strong className="metric-v">
            ~{ticket.tracking?.estimated_wait_minutes ?? 0}m
          </strong>
        </div>
        <div className="ticket-cell">
          <span className="metric-k">Now Serving</span>
          <strong className="metric-v">
            {ticket.tracking?.currently_serving_code || '—'}
          </strong>
        </div>
        <div className="ticket-cell">
          <span className="metric-k">Counter</span>
          <strong className="org-contact-val">
            {ticket.counter_name || 'Main Desk'}
          </strong>
        </div>
      </div>

      <p className="approx-note">
        *{' '}
        {ticket.tracking?.estimate_note ||
          'Estimated waiting time is approximate.'}
      </p>

      <div className="qr-url-box" style={{ marginTop: 12 }}>
        <span className="metric-k" style={{ marginBottom: 4 }}>
          Personal Ticket Tracking Link
        </span>
        <code>{trackingUrl}</code>
      </div>

      <div className="dark-queue-actions" style={{ marginTop: 12 }}>
        {showOpenTrackerButton && (
          <button
            type="button"
            className="btn btn-gradient btn-sm"
            onClick={() => navigateToPath(trackingPath)}
          >
            Open Live Tracking Page
          </button>
        )}
        <button
          type="button"
          className="btn btn-outline-dark btn-sm"
          onClick={handleCopyTrackingLink}
        >
          {copied ? 'Link Copied!' : 'Copy Tracking Link'}
        </button>
        <button
          type="button"
          className="btn btn-outline-dark btn-sm"
          onClick={handleShareTicket}
        >
          Share Ticket
        </button>
      </div>

      {shareNote && <p className="approx-note">{shareNote}</p>}
    </article>
  )
}
