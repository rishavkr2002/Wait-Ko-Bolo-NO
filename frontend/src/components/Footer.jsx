import { BrandLogo } from './BrandLogo'

const CURRENT_YEAR = new Date().getFullYear()

export function Footer({
  user,
  health,
  onNavigateLanding,
  onOpenWorkspace,
  onOpenAuth,
  onLogout,
}) {
  function scrollToSection(id) {
    onNavigateLanding()
    setTimeout(() => {
      document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
    }, 60)
  }

  return (
    <footer className="saas-footer">
      <div className="container footer-grid">
        <div className="footer-brand-col">
          <BrandLogo onClick={onNavigateLanding} />
          <p className="footer-summary">
            Virtual Queue Management System built to eliminate physical lines
            and respect everyone&apos;s time.
          </p>
        </div>

        <div className="footer-col">
          <h4>Product</h4>
          <button
            type="button"
            className="footer-link"
            onClick={() => scrollToSection('features')}
          >
            Features
          </button>
          <button
            type="button"
            className="footer-link"
            onClick={() => scrollToSection('how-it-works')}
          >
            How It Works
          </button>
          <button
            type="button"
            className="footer-link"
            onClick={() => scrollToSection('dashboard-preview')}
          >
            Dashboard Preview
          </button>
        </div>

        <div className="footer-col">
          <h4>Workspace &amp; Access</h4>
          <button
            type="button"
            className="footer-link"
            onClick={onOpenWorkspace}
          >
            Live Queue Workspace
          </button>
          {user ? (
            <button
              type="button"
              className="footer-link"
              onClick={onLogout}
            >
              Logout ({user.email})
            </button>
          ) : (
            <>
              <button
                type="button"
                className="footer-link"
                onClick={() => onOpenAuth('login')}
              >
                Login
              </button>
              <button
                type="button"
                className="footer-link"
                onClick={() => onOpenAuth('register')}
              >
                Register Organization
              </button>
            </>
          )}
        </div>

        <div className="footer-col">
          <h4>Platform Status</h4>
          <span className={`api-pill ${health ? 'online' : 'offline'}`}>
            <span className="api-dot" />
            {health
              ? health.database === 'ok'
                ? 'All Systems Ready'
                : 'Storage Issue'
              : 'System Offline'}
          </span>
          <p className="footer-tech">
            Reliable Queue &amp; Customer Experience Platform
          </p>
        </div>
      </div>

      <div className="container footer-bottom">
        <span>
          &copy; {CURRENT_YEAR} Wait Ko Bolo NO (WKBN). All rights reserved.
        </span>
        <span>Wait Less. Live More.</span>
      </div>
    </footer>
  )
}
