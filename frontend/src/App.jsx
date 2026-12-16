import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiClient, getStoredToken, setStoredToken } from './api/client'
import './App.css'
import { AuthModal } from './components/AuthModal'
import { DashboardPreviewSection } from './components/DashboardPreviewSection'
import { FeaturesSection } from './components/FeaturesSection'
import { Footer } from './components/Footer'
import { HeroSection } from './components/HeroSection'
import { HowItWorksSection } from './components/HowItWorksSection'
import { Navbar } from './components/Navbar'
import { PublicDisplayBoard } from './components/PublicDisplayBoard'
import { PublicQueuePage } from './components/PublicQueuePage'
import { PublicTokenTrackingPage } from './components/PublicTokenTrackingPage'
import { QueueWorkspace } from './components/QueueWorkspace'
import { parseAppRoute } from './utils/publicUrl'

function resolveActiveOrgId(orgs, preferredId) {
  if (!orgs || orgs.length === 0) return null
  if (preferredId && orgs.some((org) => org.id === preferredId)) {
    return preferredId
  }
  return orgs[0].id
}

function App() {
  const [currentPath, setCurrentPath] = useState(() =>
    typeof window !== 'undefined' ? window.location.pathname : '/'
  )

  const [view, setView] = useState('landing')
  const [authModal, setAuthModal] = useState({
    open: false,
    mode: 'login',
    notice: '',
  })

  const [user, setUser] = useState(null)
  const [organizations, setOrganizations] = useState([])
  const [activeOrgId, setActiveOrgId] = useState(null)
  const [authReady, setAuthReady] = useState(() => !getStoredToken())
  const [loggingOut, setLoggingOut] = useState(false)

  const [health, setHealth] = useState(null)
  const [queues, setQueues] = useState([])
  const [counters, setCounters] = useState([])
  const [staffMembers, setStaffMembers] = useState([])
  const [notifications, setNotifications] = useState(null)
  const [notificationCenter, setNotificationCenter] = useState(null)
  const [selectedQueueDetail, setSelectedQueueDetail] = useState(null)

  const [loadingQueues, setLoadingQueues] = useState(false)
  const [loadingCounters, setLoadingCounters] = useState(false)
  const [loadingStaff, setLoadingStaff] = useState(false)
  const [selectedQueueId, setSelectedQueueId] = useState(null)

  const route = useMemo(() => parseAppRoute(currentPath), [currentPath])

  useEffect(() => {
    const handlePopState = () => {
      setCurrentPath(window.location.pathname)
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const activeOrganization = useMemo(
    () =>
      organizations.find((org) => org.id === activeOrgId) ||
      organizations[0] ||
      null,
    [organizations, activeOrgId]
  )

  const clearAuthSession = useCallback(() => {
    setStoredToken(null)
    setUser(null)
    setOrganizations([])
    setActiveOrgId(null)
    setQueues([])
    setCounters([])
    setStaffMembers([])
    setNotifications(null)
    setNotificationCenter(null)
    setSelectedQueueDetail(null)
    setSelectedQueueId(null)
    setView('landing')
  }, [])

  const loadSelectedQueueDetail = useCallback(async (queueId) => {
    if (!queueId || !getStoredToken()) {
      setSelectedQueueDetail(null)
      return
    }
    try {
      const detail = await apiClient.getQueueDetail(queueId)
      setSelectedQueueDetail(detail)
    } catch {
      setSelectedQueueDetail(null)
    }
  }, [])

  const loadWorkspace = useCallback(
    async (orgIdOverride = null, queueIdOverride = null) => {
      setLoadingQueues(true)
      setLoadingCounters(true)
      setLoadingStaff(true)
      try {
        const healthData = await apiClient.getHealth()
        setHealth(healthData)

        if (!getStoredToken()) {
          setQueues([])
          setCounters([])
          setStaffMembers([])
          setNotifications(null)
          setNotificationCenter(null)
          setSelectedQueueDetail(null)
          return
        }

        const meData = await apiClient.getCurrentUser()
        const orgList = meData.organizations || []
        const resolvedOrgId = resolveActiveOrgId(
          orgList,
          orgIdOverride ?? activeOrgId
        )
        const resolvedOrg =
          orgList.find((org) => org.id === resolvedOrgId) || null

        setUser(meData.user)
        setOrganizations(orgList)
        setActiveOrgId(resolvedOrgId)

        if (!resolvedOrgId) {
          setQueues([])
          setCounters([])
          setStaffMembers([])
          setNotifications(null)
          setNotificationCenter(null)
          setSelectedQueueId(null)
          setSelectedQueueDetail(null)
          return
        }

        const [queueData, counterData, staffData, notifData, centerData] = await Promise.all([
          apiClient.getQueues(resolvedOrgId),
          apiClient.getCounters(resolvedOrgId),
          resolvedOrg?.access_role === 'OWNER'
            ? apiClient.getStaff(resolvedOrgId)
            : Promise.resolve([]),
          apiClient.getNotifications(resolvedOrgId).catch(() => null),
          apiClient.getNotificationCenter(resolvedOrgId).catch(() => null),
        ])

        setQueues(queueData)
        setCounters(counterData)
        setStaffMembers(staffData)
        setNotifications(notifData)
        setNotificationCenter(centerData)

        const candidateQueueId =
          queueIdOverride ??
          (selectedQueueId && queueData.some((q) => q.id === selectedQueueId)
            ? selectedQueueId
            : queueData[0]?.id || null)

        setSelectedQueueId(candidateQueueId)
        if (candidateQueueId) {
          const detail = await apiClient.getQueueDetail(candidateQueueId)
          setSelectedQueueDetail(detail)
        } else {
          setSelectedQueueDetail(null)
        }
      } catch (err) {
        if (err.status === 401) {
          clearAuthSession()
        } else {
          setHealth(null)
        }
      } finally {
        setLoadingQueues(false)
        setLoadingCounters(false)
        setLoadingStaff(false)
      }
    },
    [activeOrgId, selectedQueueId, clearAuthSession]
  )

  useEffect(() => {
    if (route.type !== 'app') {
      return
    }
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

      if (active) {
        setLoadingQueues(true)
        setLoadingCounters(true)
        setLoadingStaff(true)
      }
      try {
        const meData = await apiClient.getCurrentUser()
        const orgList = meData.organizations || []
        const initialOrgId = resolveActiveOrgId(orgList, null)
        const initialOrg =
          orgList.find((org) => org.id === initialOrgId) || null

        const [queueData, counterData, staffData, notifData, centerData] = initialOrgId
          ? await Promise.all([
              apiClient.getQueues(initialOrgId),
              apiClient.getCounters(initialOrgId),
              initialOrg?.access_role === 'OWNER'
                ? apiClient.getStaff(initialOrgId)
                : Promise.resolve([]),
              apiClient.getNotifications(initialOrgId).catch(() => null),
              apiClient.getNotificationCenter(initialOrgId).catch(() => null),
            ])
          : [[], [], [], null, null]

        const firstQueueId = queueData[0]?.id || null
        const detail = firstQueueId
          ? await apiClient.getQueueDetail(firstQueueId)
          : null

        if (!active) return
        setUser(meData.user)
        setOrganizations(orgList)
        setActiveOrgId(initialOrgId)
        setQueues(queueData)
        setCounters(counterData)
        setStaffMembers(staffData)
        setNotifications(notifData)
        setNotificationCenter(centerData)
        setSelectedQueueId(firstQueueId)
        setSelectedQueueDetail(detail)
      } catch (err) {
        if (!active) return
        if (err.status === 401) {
          setStoredToken(null)
          setUser(null)
          setOrganizations([])
          setActiveOrgId(null)
          setQueues([])
          setCounters([])
          setStaffMembers([])
          setNotifications(null)
          setNotificationCenter(null)
          setSelectedQueueDetail(null)
        }
      } finally {
        if (active) {
          setLoadingQueues(false)
          setLoadingCounters(false)
          setLoadingStaff(false)
          setAuthReady(true)
        }
      }
    }

    bootstrap()
    return () => {
      active = false
    }
  }, [route.type])

  const refreshNotificationCenter = useCallback(async () => {
    if (!activeOrgId || !getStoredToken()) return
    try {
      const data = await apiClient.getNotificationCenter(activeOrgId)
      setNotificationCenter(data)
    } catch {
      // Preserve current state on transient failure
    }
  }, [activeOrgId])

  const handleMarkNotificationRead = useCallback(
    async (notificationId) => {
      await apiClient.markNotificationRead(notificationId)
      await refreshNotificationCenter()
    },
    [refreshNotificationCenter]
  )

  const handleMarkAllNotificationsRead = useCallback(async () => {
    if (!activeOrgId) return
    await apiClient.markAllNotificationsRead(activeOrgId)
    await refreshNotificationCenter()
  }, [activeOrgId, refreshNotificationCenter])

  if (route.type === 'public-queue') {
    return <PublicQueuePage publicSlug={route.publicSlug} />
  }
  if (route.type === 'public-track') {
    return <PublicTokenTrackingPage trackingToken={route.trackingToken} />
  }
  if (route.type === 'public-display') {
    return <PublicDisplayBoard orgSlug={route.orgSlug} />
  }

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
    const orgList = payload.organizations || []
    const initialOrgId = resolveActiveOrgId(orgList, null)
    setUser(payload.user)
    setOrganizations(orgList)
    setActiveOrgId(initialOrgId)
    closeAuth()
    setView('workspace')
    await loadWorkspace(initialOrgId, null)
  }

  async function handleSelectOrganization(orgId) {
    setActiveOrgId(orgId)
    setSelectedQueueId(null)
    setSelectedQueueDetail(null)
    await loadWorkspace(orgId, null)
  }

  async function handleSelectQueue(queueId) {
    setSelectedQueueId(queueId)
    await loadSelectedQueueDetail(queueId)
  }

  async function handleOrganizationCreated(createdOrg) {
    setOrganizations((prev) => [...prev, createdOrg])
    setActiveOrgId(createdOrg.id)
    setSelectedQueueId(null)
    setSelectedQueueDetail(null)
    await loadWorkspace(createdOrg.id, null)
  }

  async function handleOrganizationUpdated(updatedOrg) {
    setOrganizations((prev) =>
      prev.map((org) => (org.id === updatedOrg.id ? updatedOrg : org))
    )
    await loadWorkspace(updatedOrg.id, selectedQueueId)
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
          activeOrganization={activeOrganization}
          onSelectOrganization={handleSelectOrganization}
          onOrganizationCreated={handleOrganizationCreated}
          onOrganizationUpdated={handleOrganizationUpdated}
          health={health}
          queues={queues}
          counters={counters}
          staffMembers={staffMembers}
          notifications={notifications}
          notificationCenter={notificationCenter}
          onRefreshNotificationCenter={refreshNotificationCenter}
          onMarkNotificationRead={handleMarkNotificationRead}
          onMarkAllNotificationsRead={handleMarkAllNotificationsRead}
          selectedQueueDetail={selectedQueueDetail}
          loadingQueues={loadingQueues}
          loadingCounters={loadingCounters}
          loadingStaff={loadingStaff}
          selectedQueueId={selectedQueueId}
          setSelectedQueueId={handleSelectQueue}
          loggingOut={loggingOut}
          onReload={(queueIdOverride = null) =>
            loadWorkspace(activeOrgId, queueIdOverride ?? selectedQueueId)
          }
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
