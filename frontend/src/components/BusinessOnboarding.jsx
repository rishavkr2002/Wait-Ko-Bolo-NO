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

export function BusinessOnboarding({
  hasExistingOrganizations,
  onCreated,
  onCancel,
  onUnauthorized,
}) {
  const [name, setName] = useState('')
  const [category, setCategory] = useState('General Service')
  const [description, setDescription] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [address, setAddress] = useState('')
  const [logo, setLogo] = useState('')
  const [logoFile, setLogoFile] = useState(null)
  const [logoPreview, setLogoPreview] = useState('')
  const [defaultAvgMinutes, setDefaultAvgMinutes] = useState('5')
  const [acceptingWalkins, setAcceptingWalkins] = useState(true)

  const [submitting, setSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  function handleLogoFileChange(event) {
    const file = event.target.files?.[0] || null
    setLogoFile(file)
    if (!file) {
      setLogoPreview('')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setLogoPreview(reader.result)
      }
    }
    reader.readAsDataURL(file)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setErrorMessage('')

    if (name.trim().length < 2) {
      setErrorMessage('Business name must be at least 2 characters long.')
      return
    }

    setSubmitting(true)
    try {
      let payload
      if (logoFile) {
        const formData = new FormData()
        formData.append('name', name.trim())
        formData.append('category', category)
        formData.append('description', description.trim())
        formData.append('email', email.trim())
        formData.append('phone', phone.trim())
        formData.append('address', address.trim())
        formData.append('logo', logo.trim())
        formData.append('logo_file', logoFile)
        formData.append(
          'default_avg_service_minutes',
          String(Number(defaultAvgMinutes) || 5)
        )
        formData.append('is_active', 'true')
        formData.append('accepting_walkins', acceptingWalkins ? 'true' : 'false')
        payload = formData
      } else {
        payload = {
          name: name.trim(),
          category,
          description: description.trim(),
          email: email.trim(),
          phone: phone.trim(),
          address: address.trim(),
          logo: logo.trim(),
          default_avg_service_minutes: Number(defaultAvgMinutes) || 5,
          accepting_walkins: acceptingWalkins,
        }
      }

      const created = await apiClient.createOrganization(payload)
      await onCreated(created)
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized()
        return
      }
      setErrorMessage(err.message || 'Unable to create organization.')
    } finally {
      setSubmitting(false)
    }
  }

  const resolvedPreview = logoPreview || logo.trim()

  return (
    <section className="onboarding-layout">
      <div className="dark-card onboarding-intro-card">
        <span className="section-eyebrow">Business Onboarding</span>
        <h2 className="onboarding-title">
          Set Up Your Organization in <span className="gradient-text">WKBN</span>
        </h2>
        <p className="onboarding-copy">
          Create a dedicated business workspace with separate virtual queues,
          custom service defaults, and customer-ready business details.
        </p>

        <div className="onboarding-preview-box">
          <div className="onboarding-preview-head">
            <OrganizationLogo
              key={resolvedPreview || name}
              name={name || 'Your Business'}
              logoUrl={resolvedPreview}
              size="lg"
            />
            <div>
              <div className="preview-q-name">
                {name.trim() || 'Your Business Name'}
              </div>
              <div className="preview-q-meta">{category}</div>
            </div>
          </div>
          <p className="onboarding-preview-desc">
            {description.trim() ||
              'Your business description and contact details appear in your organization dashboard.'}
          </p>
        </div>

        <ul className="onboarding-checklist">
          <li>Separate, private queues and tickets for each business</li>
          <li>Configurable default service duration &amp; walk-in controls</li>
          <li>Easy organization switcher for multi-branch owners</li>
        </ul>

        {hasExistingOrganizations && (
          <button
            type="button"
            className="btn btn-outline-dark"
            onClick={onCancel}
            disabled={submitting}
          >
            &larr; Back to Organization Dashboard
          </button>
        )}
      </div>

      <div className="dark-card">
        <div className="dark-card-header">
          <div>
            <h2 className="dark-card-title">Business Registration Form</h2>
            <p className="dark-card-subtitle">
              All business details are saved securely so you can start managing queues right away.
            </p>
          </div>
        </div>

        {errorMessage && (
          <div className="auth-error-banner" role="alert">
            {errorMessage}
          </div>
        )}

        <form className="dark-form-stack" onSubmit={handleSubmit}>
          <div className="dark-form-row">
            <div className="dark-field">
              <label htmlFor="onboard-name">Business Name *</label>
              <input
                id="onboard-name"
                type="text"
                placeholder="e.g., Sunrise Diagnostics"
                value={name}
                onChange={(e) => setName(e.target.value)}
                disabled={submitting}
                required
              />
            </div>

            <div className="dark-field">
              <label htmlFor="onboard-category">Business Category *</label>
              <select
                id="onboard-category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                disabled={submitting}
              >
                {BUSINESS_CATEGORIES.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="dark-field">
            <label htmlFor="onboard-description">Business Description</label>
            <textarea
              id="onboard-description"
              rows={3}
              placeholder="Describe services, counters, or visiting hours..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={submitting}
            />
          </div>

          <div className="dark-form-row">
            <div className="dark-field">
              <label htmlFor="onboard-email">Business Email</label>
              <input
                id="onboard-email"
                type="email"
                placeholder="contact@business.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={submitting}
              />
            </div>

            <div className="dark-field">
              <label htmlFor="onboard-phone">Phone Number</label>
              <input
                id="onboard-phone"
                type="tel"
                placeholder="+91 98765 43210"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                disabled={submitting}
              />
            </div>
          </div>

          <div className="dark-field">
            <label htmlFor="onboard-address">Business Address</label>
            <input
              id="onboard-address"
              type="text"
              placeholder="Street, city, postal code"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              disabled={submitting}
            />
          </div>

          <div className="dark-form-row">
            <div className="dark-field">
              <label htmlFor="onboard-logo-file">
                Upload Organization Logo (optional)
              </label>
              <input
                id="onboard-logo-file"
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml,image/gif"
                onChange={handleLogoFileChange}
                disabled={submitting}
              />
            </div>

            <div className="dark-field">
              <label htmlFor="onboard-logo">Or Logo URL (optional)</label>
              <input
                id="onboard-logo"
                type="url"
                placeholder="https://example.com/logo.png"
                value={logo}
                onChange={(e) => setLogo(e.target.value)}
                disabled={submitting}
              />
            </div>
          </div>

          <div className="dark-field" style={{ maxWidth: 280 }}>
            <label htmlFor="onboard-avg-minutes">
              Default Service Time (min)
            </label>
            <input
              id="onboard-avg-minutes"
              type="number"
              min={1}
              max={240}
              value={defaultAvgMinutes}
              onChange={(e) => setDefaultAvgMinutes(e.target.value)}
              disabled={submitting}
            />
          </div>

          <label className="dark-checkbox-row">
            <input
              type="checkbox"
              checked={acceptingWalkins}
              onChange={(e) => setAcceptingWalkins(e.target.checked)}
              disabled={submitting}
            />
            <span>Accept walk-in queue joins immediately after onboarding</span>
          </label>

          <button
            type="submit"
            className="btn btn-gradient"
            disabled={submitting}
          >
            {submitting
              ? 'Creating Organization...'
              : 'Complete Onboarding & Open Dashboard'}
          </button>
        </form>
      </div>
    </section>
  )
}
