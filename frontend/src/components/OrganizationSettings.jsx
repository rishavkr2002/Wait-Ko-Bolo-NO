import { useState } from 'react'
import { apiClient } from '../api/client'

export function OrganizationSettings({
  organization,
  onUpdated,
  onUnauthorized,
}) {
  const [isActive, setIsActive] = useState(Boolean(organization.is_active))
  const [acceptingWalkins, setAcceptingWalkins] = useState(
    Boolean(organization.accepting_walkins)
  )
  const [defaultAvgMinutes, setDefaultAvgMinutes] = useState(
    String(organization.default_avg_service_minutes || 5)
  )

  const [saving, setSaving] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setErrorMessage('')
    setSuccessMessage('')

    const parsedMinutes = Number(defaultAvgMinutes)
    if (!Number.isFinite(parsedMinutes) || parsedMinutes < 1 || parsedMinutes > 240) {
      setErrorMessage('Default service duration must be between 1 and 240 minutes.')
      return
    }

    setSaving(true)
    try {
      const updated = await apiClient.updateOrganization(organization.id, {
        is_active: isActive,
        accepting_walkins: acceptingWalkins,
        default_avg_service_minutes: parsedMinutes,
      })
      await onUpdated(updated)
      setSuccessMessage(`Settings saved for "${updated.name}".`)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setErrorMessage(err.message || 'Unable to update organization settings.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="org-dashboard-stack">
      <section className="dark-card">
        <div className="dark-card-header">
          <h2 className="dark-card-title">Organization Settings</h2>
          <p className="dark-card-subtitle">
            Control availability, walk-in enrollment, and default queue timing
            for <strong>{organization.name}</strong>.
          </p>
        </div>

        {errorMessage && (
          <div className="auth-error-banner" role="alert">
            {errorMessage}
          </div>
        )}

        {successMessage && (
          <div className="dark-alert success" role="status">
            <span>{successMessage}</span>
          </div>
        )}

        <form className="dark-form-stack" onSubmit={handleSubmit}>
          <label className="setting-toggle-card">
            <div>
              <strong className="setting-title">Organization Active</strong>
              <p className="setting-desc">
                When disabled, all queues under this organization stop accepting
                new customer joins.
              </p>
            </div>
            <input
              id="setting-is-active"
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
              disabled={saving}
            />
          </label>

          <label className="setting-toggle-card">
            <div>
              <strong className="setting-title">
                Accept Walk-in Queue Joins
              </strong>
              <p className="setting-desc">
                Allow customers to claim new virtual tokens on open queues.
              </p>
            </div>
            <input
              id="setting-accepting-walkins"
              type="checkbox"
              checked={acceptingWalkins}
              onChange={(e) => setAcceptingWalkins(e.target.checked)}
              disabled={saving}
            />
          </label>

          <div className="dark-field" style={{ maxWidth: 300 }}>
            <label htmlFor="setting-default-minutes">
              Default Service Time (minutes)
            </label>
            <input
              id="setting-default-minutes"
              type="number"
              min={1}
              max={240}
              value={defaultAvgMinutes}
              onChange={(e) => setDefaultAvgMinutes(e.target.value)}
              disabled={saving}
            />
          </div>

          <div>
            <button type="submit" className="btn btn-gradient" disabled={saving}>
              {saving ? 'Saving Settings...' : 'Save Organization Settings'}
            </button>
          </div>
        </form>
      </section>

      <section className="dark-card">
        <div className="dark-card-header">
          <h3 className="dark-card-title">Business Reference Details</h3>
        </div>
        <div className="org-contact-grid">
          <div className="org-contact-cell">
            <span className="metric-k">Business ID</span>
            <strong className="metric-v">#{organization.id}</strong>
          </div>
          <div className="org-contact-cell">
            <span className="metric-k">Public Page Handle</span>
            <strong className="org-contact-val">
              <code>{organization.slug}</code>
            </strong>
          </div>
          <div className="org-contact-cell">
            <span className="metric-k">Account Owner ID</span>
            <strong className="metric-v">#{organization.owner_id}</strong>
          </div>
        </div>
      </section>
    </div>
  )
}
