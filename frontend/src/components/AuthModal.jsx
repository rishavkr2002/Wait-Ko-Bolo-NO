import { useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import { BrandLogo } from './BrandLogo'

export function AuthModal({
  isOpen,
  initialMode = 'login',
  noticeMessage = '',
  onClose,
  onAuthSuccess,
}) {
  const [mode, setMode] = useState(initialMode)
  const [fullName, setFullName] = useState('')
  const [organizationName, setOrganizationName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')

  useEffect(() => {
    if (!isOpen) return undefined
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !submitting) {
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isOpen, submitting, onClose])

  if (!isOpen) return null

  const isRegister = mode === 'register'

  function switchMode(nextMode) {
    setMode(nextMode)
    setErrorMessage('')
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setErrorMessage('')

    const trimmedEmail = email.trim()
    if (!trimmedEmail || !password) {
      setErrorMessage('Email and password are required.')
      return
    }
    if (isRegister && password.length < 8) {
      setErrorMessage('Password must be at least 8 characters long.')
      return
    }

    setSubmitting(true)
    try {
      const payload = isRegister
        ? await apiClient.register({
            full_name: fullName.trim(),
            organization_name: organizationName.trim(),
            email: trimmedEmail,
            password,
          })
        : await apiClient.login({
            email: trimmedEmail,
            password,
          })
      onAuthSuccess(payload)
    } catch (err) {
      setErrorMessage(err.message || 'Unable to sign in. Please check your details and try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onClick={onClose}
    >
      <div className="auth-modal" onClick={(e) => e.stopPropagation()}>
        <div className="auth-modal-top">
          <BrandLogo compact />
          <button
            type="button"
            className="modal-close-btn"
            aria-label="Close sign-in window"
            onClick={onClose}
          >
            &times;
          </button>
        </div>

        <div className="auth-tabs">
          <button
            type="button"
            className={`auth-tab ${!isRegister ? 'active' : ''}`}
            onClick={() => switchMode('login')}
            disabled={submitting}
          >
            Login
          </button>
          <button
            type="button"
            className={`auth-tab ${isRegister ? 'active' : ''}`}
            onClick={() => switchMode('register')}
            disabled={submitting}
          >
            Register
          </button>
        </div>

        <h2 id="auth-modal-title" className="auth-heading">
          {isRegister
            ? 'Create Your WKBN Organization'
            : 'Sign In to Wait Ko Bolo NO'}
        </h2>
        <p className="auth-subtext">
          {isRegister
            ? 'Register your account and organization to manage virtual queues.'
            : 'Access your organization queues and counter controls.'}
        </p>

        {noticeMessage && (
          <div className="auth-info-banner" role="status">
            {noticeMessage}
          </div>
        )}

        {errorMessage && (
          <div className="auth-error-banner" role="alert">
            {errorMessage}
          </div>
        )}

        <form className="dark-form-stack" onSubmit={handleSubmit}>
          {isRegister && (
            <>
              <div className="dark-field">
                <label htmlFor="auth-full-name">Full Name</label>
                <input
                  id="auth-full-name"
                  type="text"
                  placeholder="e.g., Rishav Kumar"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  disabled={submitting}
                  required
                />
              </div>

              <div className="dark-field">
                <label htmlFor="auth-org">Organization / Business Name</label>
                <input
                  id="auth-org"
                  type="text"
                  placeholder="e.g., City Care Clinic"
                  value={organizationName}
                  onChange={(e) => setOrganizationName(e.target.value)}
                  disabled={submitting}
                  required
                />
              </div>
            </>
          )}

          <div className="dark-field">
            <label htmlFor="auth-email">Work Email</label>
            <input
              id="auth-email"
              type="email"
              placeholder="you@organization.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={submitting}
              required
            />
          </div>

          <div className="dark-field">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              placeholder={
                isRegister ? 'Minimum 8 characters' : 'Enter your password'
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              disabled={submitting}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-gradient"
            disabled={submitting}
          >
            {submitting
              ? isRegister
                ? 'Creating Account...'
                : 'Signing In...'
              : isRegister
                ? 'Create Account & Continue'
                : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  )
}
