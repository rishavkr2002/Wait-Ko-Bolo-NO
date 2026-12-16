import { useCallback, useEffect, useState } from 'react'
import { apiClient } from './api/client'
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
  const [authModal, setAuthModal] = useState({ open: false, mode: 'login' })

  const [health, setHealth] = useState(null)
  const [queues, setQueues] = useState([])
  const [loadingQueues, setLoadingQueues] = useState(true)
  const [selectedQueueId, setSelectedQueueId] = useState(null)

  const loadWorkspace = useCallback(async () => {
    setLoadingQueues(true)
    try {
      const [healthData, queueData] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getQueues(),
      ])
      setHealth(healthData)
      setQueues(queueData)
      setSelectedQueueId((prev) => {
        if (prev && queueData.some((q) => q.id === prev)) return prev
        return queueData.length > 0 ? queueData[0].id : null
      })
    } catch {
      setHealth(null)
    } finally {
      setLoadingQueues(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([apiClient.getHealth(), apiClient.getQueues()])
      .then(([healthData, queueData]) => {
        if (!active) return
        setHealth(healthData)
        setQueues(queueData)
        setSelectedQueueId((prev) => {
          if (prev && queueData.some((q) => q.id === prev)) return prev
          return queueData.length > 0 ? queueData[0].id : null
        })
      })
      .catch(() => {
        if (!active) return
        setHealth(null)
      })
      .finally(() => {
        if (active) setLoadingQueues(false)
      })

    return () => {
      active = false
    }
  }, [])

  function openAuth(mode = 'login') {
    setAuthModal({ open: true, mode })
  }

  function closeAuth() {
    setAuthModal((prev) => ({ ...prev, open: false }))
  }

  return (
    <div className="saas-app">
      {view === 'workspace' ? (
        <QueueWorkspace
          health={health}
          queues={queues}
          loadingQueues={loadingQueues}
          selectedQueueId={selectedQueueId}
          setSelectedQueueId={setSelectedQueueId}
          onReload={loadWorkspace}
          onBackToLanding={() => setView('landing')}
          onOpenAuth={openAuth}
        />
      ) : (
        <>
          <Navbar
            view={view}
            onNavigateView={setView}
            onOpenAuth={openAuth}
            health={health}
          />
          <main>
            <HeroSection
              health={health}
              queues={queues}
              onOpenWorkspace={() => setView('workspace')}
              onOpenAuth={openAuth}
            />
            <FeaturesSection />
            <HowItWorksSection />
            <DashboardPreviewSection
              queues={queues}
              health={health}
              onOpenWorkspace={() => setView('workspace')}
            />
          </main>
          <Footer
            health={health}
            onNavigateView={setView}
            onOpenAuth={openAuth}
          />
        </>
      )}

      {authModal.open && (
        <AuthModal
          key={authModal.mode}
          isOpen={authModal.open}
          initialMode={authModal.mode}
          onClose={closeAuth}
          onContinueWorkspace={() => setView('workspace')}
        />
      )}
    </div>
  )
}

export default App
