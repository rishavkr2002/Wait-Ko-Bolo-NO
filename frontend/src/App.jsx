import { useCallback, useEffect, useState } from 'react'
import { apiClient, getStoredToken, setStoredToken } from './api/client'
import './App.css'
import { AuthModal } from './components/AuthModal'
import { DashboardPreviewSection } from './components/DashboardPreviewSection'
import { FeaturesSection } from './components/FeaturesSection'
import { Footer } from './components/Footer'
import { HeroSection } from './components/HeroSection'
import { HowItWorksSection } from './components/HowItWorksSection'
import { Navbar } from './components/Navbar'
import { QueueWorkspace } from './components/QueueWorkspace'

function App() {
  const [view, setView] = useState('landing')
  const [authModal, setAuthModal] = useState({
    open: false,
    mode: 'login',
    notice: '',
  })

  const [user, setUser] = useState(null)
  const [organizations, setOrganizations] = useState([])
  const [authReady, setAuthReady] = useState(() => !getStoredToken())
  const [loggingOut, setLoggingOut] = useState(false)

  const [health, setHealth] = useState(null)
  const [queues, setQueues] = useState([])
  const [loadingQueues, setLoadingQueues] = useState(false)
  const [selectedQueueId, setSelectedQueueId] = useState(null)

  const clearAuthSession = useCallback(() => {
    setStoredToken(null)
    setUser(null)
    setOrganizations([])
    setQueues([])
    setSelectedQueueId(null)
    setView('landing')
  }, [])

  const loadWorkspace = useCallback(async () => {
    setLoadingQueues(true)
    try {
      const healthData = await apiClient.getHealth()
      setHealth(healthData)

      if (!getStoredToken()) {
        setQueues([])
        return
      }

      const [meData, queueData] = await Promise.all([
        apiClient.getCurrentUser(),
        apiClient.getQueues(),
      ])
      setUser(meData.user)
      setOrganizations(meData.organizations || [])
      setQueues(queueData)
      setSelectedQueueId((prev) => {
        if (prev && queueData.some((q) => q.id === prev)) return prev
        return queueData.length > 0 ? queueData[0].id : null
      })
    } catch (err) {
      if (err.status === 401) {
        clearAuthSession()
      } else {
        setHealth(null)
      }
    } finally {
      setLoadingQueues(false)
    }
  }, [clearAuthSession])

  useEffect(() => {
    let active = true
    const hasToken = Boolean(getStoredToken())

    async function bootstrap() {
      try {
        const healthData = await apiClient.getHealth()
        if (active) setHealth(healthData)
      } catch {
        if (active) setHealth(null)
      }

      if (!hasToken) {
        if (active) setAuthReady(true)
        return
      }

      if (active) setLoadingQueues(true)
      try {
        const [meData, queueData] = await Promise.all([
          apiClient.getCurrentUser(),
          apiClient.getQueues(),
        ])
        if (!active) return
        setUser(meData.user)
        setOrganizations(meData.organizations || [])
        setQueues(queueData)
        setSelectedQueueId((prev) => {
          if (prev && queueData.some((q) => q.id === prev)) return prev
          return queueData.length > 0 ? queueData[0].id : null
        })
      } catch (err) {
        if (!active) return
        if (err.status === 401) {
          setStoredToken(null)
          setUser(null)
          setOrganizations([])
          setQueues([])
        }
      } finally {
        if (active) {
          setLoadingQueues(false)
          setAuthReady(true)
        }
      }
    }

    bootstrap()
    return () => {
      active = false
    }
  }, [])

  function openAuth(mode = 'login', notice = '') {
    setAuthModal({ open: true, mode, notice })
  }

  function closeAuth() {
    setAuthModal((prev) => ({ ...prev, open: false, notice: '' }))
  }

  function handleOpenWorkspace() {
    if (!user) {
      setView('landing')
      openAuth(
        'login',
        'Please sign in or register an organization account to enter the protected Queue Workspace.'
      )
      return
    }
    setView('workspace')
  }

  async function handleAuthSuccess(payload) {
    setStoredToken(payload.token)
    setUser(payload.user)
    setOrganizations(payload.organizations || [])
    closeAuth()
    setView('workspace')
    await loadWorkspace()
  }

  async function handleLogout() {
    setLoggingOut(true)
    try {
      if (getStoredToken()) {
        await apiClient.logout()
      }
    } catch {
      // Clear local session even if server token was already revoked
    } finally {
      clearAuthSession()
      setLoggingOut(false)
    }
  }

  function handleUnauthorized() {
    clearAuthSession()
    openAuth(
      'login',
      'Your session expired or was revoked. Please sign in again.'
    )
  }

  const showProtectedWorkspace = view === 'workspace' && Boolean(user)

  return (
    <div className="saas-app">
      {showProtectedWorkspace ? (
        <QueueWorkspace
          user={user}
          organizations={organizations}
          health={health}
          queues={queues}
          loadingQueues={loadingQueues}
          selectedQueueId={selectedQueueId}
          setSelectedQueueId={setSelectedQueueId}
          loggingOut={loggingOut}
          onReload={loadWorkspace}
          onBackToLanding={() => setView('landing')}
          onLogout={handleLogout}
          onUnauthorized={handleUnauthorized}
        />
      ) : (
        <>
          <Navbar
            view={view}
            user={user}
            loggingOut={loggingOut}
            onNavigateLanding={() => setView('landing')}
            onOpenWorkspace={handleOpenWorkspace}
            onOpenAuth={(mode) => openAuth(mode)}
            onLogout={handleLogout}
            health={health}
          />
          <main>
            <HeroSection
              user={user}
              health={health}
              queues={queues}
              onOpenWorkspace={handleOpenWorkspace}
              onOpenAuth={(mode) => openAuth(mode)}
            />
            <FeaturesSection />
            <HowItWorksSection />
            <DashboardPreviewSection
              user={user}
              queues={queues}
              health={health}
              onOpenWorkspace={handleOpenWorkspace}
              onOpenAuth={(mode) => openAuth(mode)}
            />
          </main>
          <Footer
            user={user}
            health={health}
            onNavigateLanding={() => setView('landing')}
            onOpenWorkspace={handleOpenWorkspace}
            onOpenAuth={(mode) => openAuth(mode)}
            onLogout={handleLogout}
          />
        </>
      )}

      {authReady && authModal.open && (
        <AuthModal
          key={`${authModal.mode}-${authModal.notice}`}
          isOpen={authModal.open}
          initialMode={authModal.mode}
          noticeMessage={authModal.notice}
          onClose={closeAuth}
          onAuthSuccess={handleAuthSuccess}
        />
      )}
    </div>
  )
}

export default App
