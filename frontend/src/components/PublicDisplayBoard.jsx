import { useEffect, useState } from 'react'
import { apiClient } from '../api/client'
import { navigateToPath } from '../utils/publicUrl'
import { BrandLogo } from './BrandLogo'
import { OrganizationLogo } from './OrganizationLogo'

const DISPLAY_POLL_MS = 5000

export function PublicDisplayBoard({ orgSlug }) {
  const [board, setBoard] = useState(null)
  const [loading, setLoading] = useState(true)
  const [errorMessage, setErrorMessage] = useState('')
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    let active = true

    const fetchBoard = () => {
      apiClient
        .getPublicDisplayBoard(orgSlug)
        .then((data) => {
          if (!active) return
          setBoard(data)
          setErrorMessage('')
        })
        .catch((err) => {
          if (!active) return
          setErrorMessage(err.message || 'Unable to load display board.')
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    }

    fetchBoard()
    const pollTimer = window.setInterval(fetchBoard, DISPLAY_POLL_MS)
    const clockTimer = window.setInterval(() => {
      if (active) setNow(new Date())
    }, 1000)

    return () => {
      active = false
      window.clearInterval(pollTimer)
      window.clearInterval(clockTimer)
    }
  }, [orgSlug])

  return (
    <div className="display-board-shell">
      <header className="display-board-header">
        <div className="display-brand-left">
          {board?.business ? (
            <div className="org-identity" style={{ alignItems: 'center' }}>
              <OrganizationLogo
                key={board.business.logo_url || board.business.name}
                name={board.business.name}
                logoUrl={board.business.logo_url}
                size="lg"
              />
              <div>
                <h1 className="display-business-name">
                  {board.business.name}
                </h1>
                <p className="display-business-sub">
                  {board.business.category} &middot; Live Queue Display Board
                </p>
              </div>
            </div>
          ) : (
            <BrandLogo onClick={() => navigateToPath('/')} />
          )}
        </div>

        <div className="display-clock-box">
          <div className="display-clock-time">{now.toLocaleTimeString()}</div>
          <div className="display-clock-date">
            {now.toLocaleDateString(undefined, {
              weekday: 'short',
              month: 'short',
              day: 'numeric',
              year: 'numeric',
            })}
          </div>
        </div>
      </header>

      <main className="display-board-main">
        {loading ? (
          <div className="dark-card">
            <div className="dark-empty-state">Loading display board...</div>
          </div>
        ) : errorMessage && !board ? (
          <div className="dark-card">
            <div className="auth-error-banner" role="alert">
              {errorMessage}
            </div>
            <button
              type="button"
              className="btn btn-outline-dark"
              onClick={() => navigateToPath('/')}
            >
              &larr; Return to WKBN
            </button>
          </div>
        ) : (
          <>
            <div className="display-grid">
              <section className="display-panel display-serving-panel">
                <div className="display-panel-head">
                  <h2>Now Serving</h2>
                  <span className="api-pill online">
                    <span className="api-dot" />
                    Auto-Updating (5s)
                  </span>
                </div>

                {board.currently_serving.length === 0 ? (
                  <div className="dark-empty-state display-empty">
                    No tokens are currently being called.
                  </div>
                ) : (
                  <div className="display-serving-grid">
                    {board.currently_serving.map((item) => (
                      <div
                        key={`${item.queue_public_slug}-${item.token_code}`}
                        className="display-token-tile"
                      >
                        <div className="display-tile-counter">
                          {item.counter_name}
                        </div>
                        <div className="display-tile-code">
                          {item.token_code}
                        </div>
                        <div className="display-tile-queue">
                          {item.queue_name}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="display-panel">
                <div className="display-panel-head">
                  <h2>Recently Called</h2>
                </div>

                {board.recently_called.length === 0 ? (
                  <div className="dark-empty-state">
                    No tokens called recently.
                  </div>
                ) : (
                  <div className="display-recent-list">
                    {board.recently_called.map((item, idx) => (
                      <div
                        key={`${item.token_code}-${idx}`}
                        className="display-recent-row"
                      >
                        <div>
                          <div className="display-recent-code">
                            {item.token_code}
                          </div>
                          <div className="dark-queue-meta">
                            {item.queue_name} &middot; {item.counter_name}
                          </div>
                        </div>
                        <span
                          className={`status-chip ${
                            item.status === 'SERVING'
                              ? 'serving'
                              : item.status === 'SKIPPED'
                                ? 'paused'
                                : 'open'
                          }`}
                        >
                          {item.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <section className="display-panel" style={{ marginTop: 22 }}>
              <div className="display-panel-head">
                <h2>Queue Status Overview</h2>
                <button
                  type="button"
                  className="btn btn-ghost-dark btn-sm"
                  onClick={() => navigateToPath('/')}
                >
                  WKBN Home
                </button>
              </div>

              {board.queues.length === 0 ? (
                <div className="dark-empty-state">
                  No active queues configured for this organization.
                </div>
              ) : (
                <div className="display-queues-strip">
                  {board.queues.map((q) => (
                    <div key={q.public_slug} className="display-queue-card">
                      <div className="display-q-top">
                        <strong>{q.name}</strong>
                        <span
                          className={`status-chip ${
                            q.availability_status === 'OPEN'
                              ? 'open'
                              : q.availability_status === 'PAUSED'
                                ? 'paused'
                                : 'closed'
                          }`}
                        >
                          {q.availability_status}
                        </span>
                      </div>
                      <div className="dark-queue-meta">
                        {q.counter_name} &middot; Serving:{' '}
                        <strong>{q.currently_serving || '—'}</strong> &middot;
                        Waiting: <strong>{q.waiting_count}</strong>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  )
}
