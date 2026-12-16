import { useState } from 'react'
import { BrandLogo } from './BrandLogo'

export function AuthModal({
  isOpen,
  initialMode = 'login',
  onClose,
  onContinueWorkspace,
}) {
  const [mode, setMode] = useState(initialMode)
  const [orgName, setOrgName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submittedNotice, setSubmittedNotice] = useState(false)

  if (!isOpen) return null

  const isRegister = mode === 'register'

  function handleSubmit(event) {
    event.preventDefault()
    setSubmittedNotice(true)
  }

  function switchMode(nextMode) {
    setMode(nextMode)
    setSubmittedNotice(false)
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
            aria-label="Close authentication modal"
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
          >
            Login
          </button>
          <button
            type="button"
            className={`auth-tab ${isRegister ? 'active' : ''}`}
            onClick={() => switchMode('register')}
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
            ? 'Set up virtual queues and digital tokens for your organization.'
            : 'Access your organization queues and counter controls.'}
        </p>

        <form className="dark-form-stack" onSubmit={handleSubmit}>
          {isRegister && (
            <div className="dark-field">
              <label htmlFor="auth-org">Organization / Business Name</label>
              <input
                id="auth-org"
                type="text"
                placeholder="e.g., City Care Clinic"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                required
              />
            </div>
          )}

          <div className="dark-field">
            <label htmlFor="auth-email">Work Email</label>
            <input
              id="auth-email"
              type="email"
              placeholder="you@organization.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="dark-field">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              placeholder="Enter password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button type="submit" className="btn btn-gradient">
            {isRegister ? 'Request Account Setup' : 'Sign In'}
          </button>
        </form>

        {submittedNotice && (
          <div className="auth-info-banner" role="status">
            <strong>Authentication API Upcoming:</strong> Backend user and
            organization authentication endpoints will be enabled in the next
            milestone. You can use the live queue system immediately below.
          </div>
        )}

        <div className="auth-modal-footer">
          <button
            type="button"
            className="btn btn-outline-dark"
            onClick={() => {
              onClose()
              onContinueWorkspace()
            }}
          >
            Open Live Queue Workspace Now &rarr;
          </button>
        </div>
      </div>
    </div>
  )
}
