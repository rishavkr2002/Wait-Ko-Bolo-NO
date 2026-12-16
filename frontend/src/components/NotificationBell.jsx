import { useEffect, useRef, useState } from 'react'

export function NotificationBell({
  notificationCenter,
  onMarkRead,
  onMarkAllRead,
  onOpenNotificationCenter,
  onNavigateTab,
}) {
  const [open, setOpen] = useState(false)
  const [markingAll, setMarkingAll] = useState(false)
  const containerRef = useRef(null)

  const unreadCount = notificationCenter?.unread_count || 0
  const items = notificationCenter?.in_app_notifications || []

  useEffect(() => {
    if (!open) return undefined
    function handleOutsideClick(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false)
      }
    }
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick)
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  async function handleMarkAll() {
    if (markingAll || unreadCount === 0) return
    setMarkingAll(true)
    try {
      await onMarkAllRead()
    } finally {
      setMarkingAll(false)
    }
  }

  async function handleItemClick(item) {
    if (!item.is_read) {
      await onMarkRead(item.id)
    }
    setOpen(false)
    if (item.action_tab && onNavigateTab) {
      onNavigateTab(item.action_tab)
    }
  }

  return (
    <div className="notif-bell-wrap" ref={containerRef}>
      <button
        type="button"
        className={`btn btn-outline-dark notif-bell-btn ${open ? 'active' : ''}`}
        onClick={() => setOpen((prev) => !prev)}
        aria-label={`Notifications (${unreadCount} unread)`}
        aria-expanded={open}
      >
        <span className="notif-bell-icon" aria-hidden="true">
          &#128276;
        </span>
        <span className="notif-bell-label">Alerts</span>
        {unreadCount > 0 && (
          <span className="notif-unread-badge">{unreadCount > 99 ? '99+' : unreadCount}</span>
        )}
      </button>

      {open && (
        <div
          className="notif-dropdown-panel"
          role="dialog"
          aria-label="In-App Notification Center"
        >
          <div className="notif-dropdown-head">
            <div>
              <strong>Notifications</strong>
              <span className="notif-dropdown-sub">
                {unreadCount > 0 ? `${unreadCount} unread` : 'All caught up'}
              </span>
            </div>
            <button
              type="button"
              className="btn btn-ghost-dark btn-sm"
              onClick={handleMarkAll}
              disabled={unreadCount === 0 || markingAll}
            >
              {markingAll ? 'Updating...' : 'Mark all read'}
            </button>
          </div>

          <div className="notif-dropdown-list">
            {items.length === 0 ? (
              <div className="dark-empty-state" style={{ margin: '8px 0' }}>
                No notifications yet for this organization.
              </div>
            ) : (
              items.slice(0, 8).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`notif-dropdown-item ${item.is_read ? 'read' : 'unread'}`}
                  onClick={() => handleItemClick(item)}
                >
                  <div className="notif-item-top">
                    <span className="notif-category-chip">
                      {item.category.replace('_', ' ')}
                    </span>
                    <span className="notif-time-meta">
                      {new Date(item.created_at).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </span>
                  </div>
                  <div className="notif-item-title">
                    {!item.is_read && <span className="notif-unread-dot" />}
                    <strong>{item.title}</strong>
                  </div>
                  <p className="notif-item-msg">{item.message}</p>
                </button>
              ))
            )}
          </div>

          <div className="notif-dropdown-foot">
            <button
              type="button"
              className="btn btn-gradient btn-sm"
              style={{ width: '100%' }}
              onClick={() => {
                setOpen(false)
                onOpenNotificationCenter()
              }}
            >
              Open Notification Center &amp; Settings
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
