import { useState } from 'react'
import { apiClient } from '../api/client'

export function StaffManagement({
  organization,
  counters,
  staffMembers,
  loadingStaff,
  onReload,
  onUnauthorized,
}) {
  const isOwner = organization.access_role === 'OWNER'

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('COUNTER_STAFF')
  const [selectedCounterIds, setSelectedCounterIds] = useState([])
  const [creating, setCreating] = useState(false)

  const [editingStaffId, setEditingStaffId] = useState(null)
  const [editRole, setEditRole] = useState('COUNTER_STAFF')
  const [editCounterIds, setEditCounterIds] = useState([])
  const [editActive, setEditActive] = useState(true)
  const [savingId, setSavingId] = useState(null)

  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  function handleError(err) {
    if (err.status === 401) {
      onUnauthorized()
      return
    }
    setErrorMessage(err.message || 'Staff operation failed.')
  }

  function toggleCounterSelection(id, currentList, setter) {
    if (currentList.includes(id)) {
      setter(currentList.filter((item) => item !== id))
    } else {
      setter([...currentList, id])
    }
  }

  async function handleCreateStaff(event) {
    event.preventDefault()
    if (!fullName.trim() || !email.trim()) return

    setCreating(true)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const created = await apiClient.createStaff({
        organization: organization.id,
        full_name: fullName.trim(),
        email: email.trim(),
        password: password,
        role,
        counters: selectedCounterIds,
      })
      setFullName('')
      setEmail('')
      setPassword('')
      setRole('COUNTER_STAFF')
      setSelectedCounterIds([])
      setSuccessMessage(`Added staff member "${created.full_name}".`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setCreating(false)
    }
  }

  function startEditStaff(member) {
    setEditingStaffId(member.id)
    setEditRole(member.role)
    setEditCounterIds(member.counters || [])
    setEditActive(Boolean(member.is_active))
    setErrorMessage('')
    setSuccessMessage('')
  }

  async function handleSaveStaff(staffId) {
    setSavingId(staffId)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      const updated = await apiClient.updateStaff(staffId, {
        role: editRole,
        counters: editCounterIds,
        is_active: editActive,
      })
      setEditingStaffId(null)
      setSuccessMessage(`Updated assignment for "${updated.full_name}".`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setSavingId(null)
    }
  }

  async function handleDeleteStaff(member) {
    setSavingId(member.id)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      await apiClient.deleteStaff(member.id)
      setSuccessMessage(`Removed "${member.full_name}" from staff.`)
      await onReload()
    } catch (err) {
      handleError(err)
    } finally {
      setSavingId(null)
    }
  }

  if (!isOwner) {
    return (
      <section className="dark-card">
        <h2 className="dark-card-title">Staff Access</h2>
        <p className="dark-card-subtitle" style={{ marginTop: 6 }}>
          Only the organization owner can manage staff records and counter
          assignments. Your current role is{' '}
          <strong>{organization.access_role}</strong>.
        </p>
      </section>
    )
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

      <section className="dark-card">
        <div className="dark-card-header">
          <h2 className="dark-card-title">Add &amp; Assign Staff Member</h2>
          <p className="dark-card-subtitle">
            Assign counter staff or queue managers exclusively to{' '}
            <strong>{organization.name}</strong>.
          </p>
        </div>

        <form className="dark-form-stack" onSubmit={handleCreateStaff}>
          <div className="dark-form-row">
            <div className="dark-field">
              <label htmlFor="staff-full-name">Full Name *</label>
              <input
                id="staff-full-name"
                type="text"
                placeholder="e.g., Priya Sharma"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                disabled={creating}
                required
              />
            </div>

            <div className="dark-field">
              <label htmlFor="staff-email">Staff Email *</label>
              <input
                id="staff-email"
                type="email"
                placeholder="staff@organization.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={creating}
                required
              />
            </div>
          </div>

          <div className="dark-form-row">
            <div className="dark-field">
              <label htmlFor="staff-role">Permission Role</label>
              <select
                id="staff-role"
                value={role}
                onChange={(e) => setRole(e.target.value)}
                disabled={creating}
              >
                <option value="COUNTER_STAFF">
                  Counter Staff (assigned counters only)
                </option>
                <option value="MANAGER">
                  Queue Manager (all org queues &amp; tokens)
                </option>
              </select>
            </div>

            <div className="dark-field">
              <label htmlFor="staff-password">
                Login Password (optional for new user)
              </label>
              <input
                id="staff-password"
                type="password"
                placeholder="Minimum 8 characters to create a login"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={creating}
              />
            </div>
          </div>

          <div className="dark-field">
            <label>Assign to Service Counters</label>
            {counters.length === 0 ? (
              <p className="dark-card-subtitle">
                Create a service counter first to assign staff directly to
                counters.
              </p>
            ) : (
              <div className="counter-checkbox-grid">
                {counters.map((counter) => (
                  <label key={counter.id} className="counter-chip-check">
                    <input
                      type="checkbox"
                      checked={selectedCounterIds.includes(counter.id)}
                      onChange={() =>
                        toggleCounterSelection(
                          counter.id,
                          selectedCounterIds,
                          setSelectedCounterIds
                        )
                      }
                      disabled={creating}
                    />
                    <span>{counter.name}</span>
                  </label>
                ))}
              </div>
            )}
          </div>

          <div>
            <button
              type="submit"
              className="btn btn-gradient"
              disabled={creating}
            >
              {creating ? 'Adding Staff...' : '+ Add Staff Member'}
            </button>
          </div>
        </form>
      </section>

      <section className="dark-card">
        <div className="dark-card-header">
          <h2 className="dark-card-title">
            Organization Staff ({staffMembers.length})
          </h2>
          <p className="dark-card-subtitle">
            Only staff assigned to {organization.name} are shown here.
          </p>
        </div>

        {loadingStaff ? (
          <div className="dark-empty-state">Loading staff members...</div>
        ) : staffMembers.length === 0 ? (
          <div className="dark-empty-state">
            No staff members added to <strong>{organization.name}</strong> yet.
          </div>
        ) : (
          <div className="dark-queue-list">
            {staffMembers.map((member) => (
              <article key={member.id} className="dark-queue-item">
                <div className="dark-queue-top">
                  <div>
                    <h3 className="dark-queue-name">{member.full_name}</h3>
                    <p className="dark-queue-meta">
                      {member.email} &middot;{' '}
                      {member.role === 'MANAGER'
                        ? 'Queue Manager'
                        : 'Counter Staff'}{' '}
                      &middot;{' '}
                      {member.has_account ? 'Login Linked' : 'Invite Pending'}
                    </p>
                  </div>
                  <span
                    className={`status-chip ${member.is_active ? 'open' : 'closed'}`}
                  >
                    {member.is_active ? 'Active' : 'Inactive'}
                  </span>
                </div>

                {editingStaffId === member.id ? (
                  <div className="dark-form-stack">
                    <div className="dark-form-row">
                      <div className="dark-field">
                        <label htmlFor={`edit-role-${member.id}`}>Role</label>
                        <select
                          id={`edit-role-${member.id}`}
                          value={editRole}
                          onChange={(e) => setEditRole(e.target.value)}
                          disabled={savingId === member.id}
                        >
                          <option value="COUNTER_STAFF">Counter Staff</option>
                          <option value="MANAGER">Queue Manager</option>
                        </select>
                      </div>
                      <label
                        className="dark-checkbox-row"
                        style={{ alignSelf: 'end', paddingBottom: 10 }}
                      >
                        <input
                          type="checkbox"
                          checked={editActive}
                          onChange={(e) => setEditActive(e.target.checked)}
                          disabled={savingId === member.id}
                        />
                        <span>Active Staff Access</span>
                      </label>
                    </div>

                    {counters.length > 0 && (
                      <div className="counter-checkbox-grid">
                        {counters.map((counter) => (
                          <label
                            key={counter.id}
                            className="counter-chip-check"
                          >
                            <input
                              type="checkbox"
                              checked={editCounterIds.includes(counter.id)}
                              onChange={() =>
                                toggleCounterSelection(
                                  counter.id,
                                  editCounterIds,
                                  setEditCounterIds
                                )
                              }
                              disabled={savingId === member.id}
                            />
                            <span>{counter.name}</span>
                          </label>
                        ))}
                      </div>
                    )}

                    <div className="dark-queue-actions">
                      <button
                        type="button"
                        className="btn btn-gradient btn-sm"
                        onClick={() => handleSaveStaff(member.id)}
                        disabled={savingId === member.id}
                      >
                        {savingId === member.id ? 'Saving...' : 'Save Changes'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline-dark btn-sm"
                        onClick={() => setEditingStaffId(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="assigned-counters-row">
                      <span className="metric-k" style={{ marginBottom: 4 }}>
                        Assigned Counters
                      </span>
                      {member.counter_details?.length > 0 ? (
                        <div className="counter-pill-list">
                          {member.counter_details.map((c) => (
                            <span key={c.id} className="counter-pill">
                              {c.name}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="dark-queue-meta">
                          No counters assigned
                        </span>
                      )}
                    </div>

                    <div className="dark-queue-actions">
                      <button
                        type="button"
                        className="btn btn-outline-dark btn-sm"
                        onClick={() => startEditStaff(member)}
                        disabled={savingId === member.id}
                      >
                        Edit Assignment
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger-dark btn-sm"
                        onClick={() => handleDeleteStaff(member)}
                        disabled={savingId === member.id}
                      >
                        Remove
                      </button>
                    </div>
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
