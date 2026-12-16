import { useState } from 'react'
import { BrandLogo } from './BrandLogo'

export function Navbar({
  view,
  user,
  loggingOut,
  onNavigateLanding,
  onOpenWorkspace,
  onOpenAuth,
  onLogout,
  health,
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  function handleSectionJump(sectionId) {
    setMobileMenuOpen(false)
    if (view !== 'landing') {
      onNavigateLanding()
      setTimeout(() => {
        document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth' })
      }, 60)
      return
    }
    document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth' })
  }

  function handleWorkspaceClick() {
    setMobileMenuOpen(false)
    onOpenWorkspace()
  }

  function handleAuthClick(mode) {
    setMobileMenuOpen(false)
    onOpenAuth(mode)
  }

  function handleLogoutClick() {
    setMobileMenuOpen(false)
    onLogout()
  }

  return (
    <header className="saas-navbar">
      <div className="container navbar-inner">
        <BrandLogo onClick={onNavigateLanding} />

        <nav className="navbar-links" aria-label="Primary Navigation">
          <button
            type="button"
            className="nav-link"
            onClick={() => handleSectionJump('features')}
          >
            Features
          </button>
          <button
            type="button"
            className="nav-link"
            onClick={() => handleSectionJump('how-it-works')}
          >
            How It Works
          </button>
          <button
            type="button"
            className="nav-link"
            onClick={() => handleSectionJump('dashboard-preview')}
          >
            Dashboard Preview
          </button>
          <button
            type="button"
            className={`nav-link ${view === 'workspace' ? 'active' : ''}`}
            onClick={handleWorkspaceClick}
          >
            Live Workspace
          </button>
        </nav>

        <div className="navbar-actions">
          <span
            className={`api-pill ${health ? 'online' : 'offline'}`}
            title="Live Django REST API status"
          >
            <span className="api-dot" />
            {health ? 'API Connected' : 'API Offline'}
          </span>

          {user ? (
            <>
              <span className="user-pill" title={user.email}>
                {user.full_name || user.email}
              </span>
              <button
                type="button"
                className="btn btn-gradient"
                onClick={handleWorkspaceClick}
              >
                Open Workspace
              </button>
              <button
                type="button"
                className="btn btn-outline-dark"
                onClick={handleLogoutClick}
                disabled={loggingOut}
              >
                {loggingOut ? 'Signing Out...' : 'Logout'}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="btn btn-ghost-dark"
                onClick={() => handleAuthClick('login')}
              >
                Login
              </button>
              <button
                type="button"
                className="btn btn-gradient"
                onClick={() => handleAuthClick('register')}
              >
                Get Started
              </button>
            </>
          )}
        </div>

        <button
          type="button"
          className="mobile-menu-toggle"
          aria-expanded={mobileMenuOpen}
          aria-label="Toggle navigation menu"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
        >
          <span />
          <span />
          <span />
        </button>
      </div>

      {mobileMenuOpen && (
        <div className="mobile-drawer">
          <button
            type="button"
            className="mobile-nav-item"
            onClick={() => handleSectionJump('features')}
          >
            Features
          </button>
          <button
            type="button"
            className="mobile-nav-item"
            onClick={() => handleSectionJump('how-it-works')}
          >
            How It Works
          </button>
          <button
            type="button"
            className="mobile-nav-item"
            onClick={() => handleSectionJump('dashboard-preview')}
          >
            Dashboard Preview
          </button>
          <button
            type="button"
            className="mobile-nav-item"
            onClick={handleWorkspaceClick}
          >
            Live Queue Workspace
          </button>

          {user ? (
            <div className="mobile-drawer-user">
              <div className="mobile-user-meta">
                Signed in as <strong>{user.full_name || user.email}</strong>
              </div>
              <div className="mobile-drawer-actions">
                <button
                  type="button"
                  className="btn btn-gradient"
                  onClick={handleWorkspaceClick}
                >
                  Open Workspace
                </button>
                <button
                  type="button"
                  className="btn btn-outline-dark"
                  onClick={handleLogoutClick}
                  disabled={loggingOut}
                >
                  {loggingOut ? 'Signing Out...' : 'Logout'}
                </button>
              </div>
            </div>
          ) : (
            <div className="mobile-drawer-actions">
              <button
                type="button"
                className="btn btn-outline-dark"
                onClick={() => handleAuthClick('login')}
              >
                Login
              </button>
              <button
                type="button"
                className="btn btn-gradient"
                onClick={() => handleAuthClick('register')}
              >
                Register
              </button>
            </div>
          )}
        </div>
      )}
    </header>
  )
}
