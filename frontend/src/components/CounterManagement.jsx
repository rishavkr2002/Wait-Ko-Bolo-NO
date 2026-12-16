import { useState } from 'react'
import { apiClient } from '../api/client'

export function CounterManagement({
  organization,
  counters,
  loadingCounters,
  onReload,
  onUnauthorized,
}) {
  const isOwner = organization.access_role === 'OWNER'

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [creating, setCreating] = useState(false)

  const [editingId, setEditingId] = useState(null)
  const [editName, setEditName] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [savingId, setSavingId] = useState(null)

  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  function handleError(err) {
    if (err.status === 401) {
      onUnauthorized()
      return
    }
    setErrorMessage(err.message || 'Counter operation failed.')
  }

  async function handleCreateCounter(event) {
    event.preventDefault()
    if (!name.trim()) return

    setCreating(true)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const created = await apiClient.createCounter({
        organization: organization.id,
        name: name.trim(),
        description: description.trim(),
        is_active: isActive,
      })
      setName('')
      setDescription('')
      setIsActive(true)
      setSuccessMessage(`Counter "${created.name}" created.`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setCreating(false)
    }
  }

  function startEdit(counter) {
    setEditingId(counter.id)
    setEditName(counter.name)
    setEditDescription(counter.description || '')
    setErrorMessage('')
    setSuccessMessage('')
  }

  async function handleSaveEdit(counterId) {
    if (!editName.trim()) return
    setSavingId(counterId)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const updated = await apiClient.updateCounter(counterId, {
        name: editName.trim(),
        description: editDescription.trim(),
      })
      setEditingId(null)
      setSuccessMessage(`Updated counter "${updated.name}".`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setSavingId(null)
    }
  }

  async function handleToggleActive(counter) {
    setSavingId(counter.id)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const updated = await apiClient.updateCounter(counter.id, {
        is_active: !counter.is_active,
      })
      setSuccessMessage(
        `Counter "${updated.name}" is now ${updated.is_active ? 'active' : 'inactive'}.`
      )
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setSavingId(null)
    }
  }

  async function handleDeleteCounter(counter) {
    setSavingId(counter.id)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      await apiClient.deleteCounter(counter.id)
      setSuccessMessage(`Deleted counter "${counter.name}".`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setSavingId(null)
    }
  }

  return (
    <div className="org-dashboard-stack">
      {errorMessage && (
        <div className="dark-alert error" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            className="btn btn-ghost-dark btn-sm"
            onClick={() => setErrorMessage('')}
          >
            Dismiss
          </button>
        </div>
      )}

      {successMessage && (
        <div className="dark-alert success" role="status">
          <span>{successMessage}</span>
          <button
            type="button"
            className="btn btn-ghost-dark btn-sm"
            onClick={() => setSuccessMessage('')}
          >
            Dismiss
          </button>
        </div>
      )}

      {isOwner && (
        <section className="dark-card">
          <div className="dark-card-header">
            <h2 className="dark-card-title">Add Service Counter</h2>
            <p className="dark-card-subtitle">
              Create physical or virtual counters for{' '}
              <strong>{organization.name}</strong>.
            </p>
          </div>

          <form className="dark-form-stack" onSubmit={handleCreateCounter}>
            <div className="dark-form-row">
              <div className="dark-field">
                <label htmlFor="counter-name">Counter Name *</label>
                <input
                  id="counter-name"
                  type="text"
                  placeholder="e.g., Counter 1 - Triage"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  disabled={creating}
                  required
                />
              </div>
              <div className="dark-field">
                <label htmlFor="counter-description">Description</label>
                <input
                  id="counter-description"
                  type="text"
                  placeholder="Services handled at this counter"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  disabled={creating}
                />
              </div>
            </div>

            <label className="dark-checkbox-row">
              <input
                type="checkbox"
                checked={isActive}
                onChange={(e) => setIsActive(e.target.checked)}
                disabled={creating}
              />
              <span>Counter is active and available for queue service</span>
            </label>

            <div>
              <button
                type="submit"
                className="btn btn-gradient"
                disabled={creating}
              >
                {creating ? 'Creating Counter...' : '+ Create Service Counter'}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="dark-card">
        <div className="dark-card-header org-section-head">
          <div>
            <h2 className="dark-card-title">
              Service Counters ({counters.length})
            </h2>
            <p className="dark-card-subtitle">
              Counters with active waiting or serving tokens cannot be deleted
              until cleared or reassigned.
            </p>
          </div>
        </div>

        {loadingCounters ? (
          <div className="dark-empty-state">Loading counters...</div>
        ) : counters.length === 0 ? (
          <div className="dark-empty-state">
            No service counters configured for{' '}
            <strong>{organization.name}</strong> yet.
          </div>
        ) : (
          <div className="dark-queue-list">
            {counters.map((counter) => (
              <article key={counter.id} className="dark-queue-item">
                {editingId === counter.id ? (
                  <div className="dark-form-stack">
                    <div className="dark-form-row">
                      <div className="dark-field">
                        <label htmlFor={`edit-counter-${counter.id}`}>
                          Counter Name
                        </label>
                        <input
                          id={`edit-counter-${counter.id}`}
                          type="text"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          disabled={savingId === counter.id}
                        />
                      </div>
                      <div className="dark-field">
                        <label htmlFor={`edit-counter-desc-${counter.id}`}>
                          Description
                        </label>
                        <input
                          id={`edit-counter-desc-${counter.id}`}
                          type="text"
                          value={editDescription}
                          onChange={(e) => setEditDescription(e.target.value)}
                          disabled={savingId === counter.id}
                        />
                      </div>
                    </div>
                    <div className="dark-queue-actions">
                      <button
                        type="button"
                        className="btn btn-gradient btn-sm"
                        onClick={() => handleSaveEdit(counter.id)}
                        disabled={savingId === counter.id}
                      >
                        {savingId === counter.id ? 'Saving...' : 'Save Counter'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline-dark btn-sm"
                        onClick={() => setEditingId(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="dark-queue-top">
                      <div>
                        <h3 className="dark-queue-name">{counter.name}</h3>
                        <p className="dark-queue-meta">
                          {counter.description || 'No description added.'}
                        </p>
                      </div>
                      <span
                        className={`status-chip ${counter.is_active ? 'open' : 'closed'}`}
                      >
                        {counter.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </div>

                    <div className="dark-queue-metrics">
                      <div>
                        <span className="metric-k">Linked Queues</span>
                        <strong className="metric-v">
                          {counter.queue_count}
                        </strong>
                      </div>
                      <div>
                        <span className="metric-k">Active Tokens</span>
                        <strong className="metric-v">
                          {counter.active_tokens_count}
                        </strong>
                      </div>
                      <div>
                        <span className="metric-k">Assigned Staff</span>
                        <strong className="metric-v">
                          {counter.assigned_staff_count}
                        </strong>
                      </div>
                    </div>

                    {isOwner && (
                      <div className="dark-queue-actions">
                        <button
                          type="button"
                          className="btn btn-outline-dark btn-sm"
                          onClick={() => startEdit(counter)}
                          disabled={savingId === counter.id}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-outline-dark btn-sm"
                          onClick={() => handleToggleActive(counter)}
                          disabled={savingId === counter.id}
                        >
                          {counter.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger-dark btn-sm"
                          onClick={() => handleDeleteCounter(counter)}
                          disabled={savingId === counter.id}
                        >
                          Delete
                        </button>
                      </div>
                    )}
                  </>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
