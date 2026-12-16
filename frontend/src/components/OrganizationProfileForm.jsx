import { useState } from 'react'
import { apiClient } from '../api/client'
import { OrganizationLogo } from './OrganizationLogo'

const BUSINESS_CATEGORIES = [
  'General Service',
  'Healthcare',
  'Banking & Finance',
  'Education & Campus',
  'Government & Civic',
  'Retail & Service',
  'Hospitality',
]

export function OrganizationProfileForm({
  organization,
  onUpdated,
  onUnauthorized,
}) {
  const [name, setName] = useState(organization.name || '')
  const [category, setCategory] = useState(
    organization.category || 'General Service'
  )
  const [description, setDescription] = useState(organization.description || '')
  const [email, setEmail] = useState(organization.email || '')
  const [phone, setPhone] = useState(organization.phone || '')
  const [address, setAddress] = useState(organization.address || '')
  const [logo, setLogo] = useState(organization.logo || '')

  const [saving, setSaving] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setErrorMessage('')
    setSuccessMessage('')

    if (name.trim().length < 2) {
      setErrorMessage('Business name must be at least 2 characters long.')
      return
    }

    setSaving(true)
    try {
      const updated = await apiClient.updateOrganization(organization.id, {
        name: name.trim(),
        category,
        description: description.trim(),
        email: email.trim(),
        phone: phone.trim(),
        address: address.trim(),
        logo: logo.trim(),
      })
      await onUpdated(updated)
      setSuccessMessage(`Saved profile updates for "${updated.name}".`)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setErrorMessage(err.message || 'Unable to save organization profile.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="dark-card">
      <div className="dark-card-header org-profile-head">
        <div className="org-identity">
          <OrganizationLogo
            key={logo || name}
            name={name || organization.name}
            logoUrl={logo.trim()}
            size="lg"
          />
          <div>
            <h2 className="dark-card-title">Organization Profile</h2>
            <p className="dark-card-subtitle">
              Update business details displayed for{' '}
              <strong>{organization.name}</strong>.
            </p>
          </div>
        </div>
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
        <div className="dark-form-row">
          <div className="dark-field">
            <label htmlFor="profile-name">Business Name *</label>
            <input
              id="profile-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              disabled={saving}
              required
            />
          </div>

          <div className="dark-field">
            <label htmlFor="profile-category">Business Category</label>
            <select
              id="profile-category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              disabled={saving}
            >
              {!BUSINESS_CATEGORIES.includes(category) && (
                <option value={category}>{category}</option>
              )}
              {BUSINESS_CATEGORIES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="dark-field">
          <label htmlFor="profile-description">Business Description</label>
          <textarea
            id="profile-description"
            rows={3}
            placeholder="Describe your organization's services and counters..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            disabled={saving}
          />
        </div>

        <div className="dark-form-row">
          <div className="dark-field">
            <label htmlFor="profile-email">Business Email</label>
            <input
              id="profile-email"
              type="email"
              placeholder="contact@organization.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={saving}
            />
          </div>

          <div className="dark-field">
            <label htmlFor="profile-phone">Phone Number</label>
            <input
              id="profile-phone"
              type="tel"
              placeholder="+91 98765 43210"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              disabled={saving}
            />
          </div>
        </div>

        <div className="dark-field">
          <label htmlFor="profile-address">Address</label>
          <input
            id="profile-address"
            type="text"
            placeholder="Office or branch address"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            disabled={saving}
          />
        </div>

        <div className="dark-field">
          <label htmlFor="profile-logo">Logo URL (optional)</label>
          <input
            id="profile-logo"
            type="url"
            placeholder="https://example.com/logo.png"
            value={logo}
            onChange={(e) => setLogo(e.target.value)}
            disabled={saving}
          />
        </div>

        <div>
          <button type="submit" className="btn btn-gradient" disabled={saving}>
            {saving ? 'Saving Profile...' : 'Save Organization Profile'}
          </button>
        </div>
      </form>
    </section>
  )
}
