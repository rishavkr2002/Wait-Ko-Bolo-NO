const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''
const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')
const TOKEN_STORAGE_KEY = 'wkbn_auth_token'

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage access errors in restricted browser contexts
  }
}

function extractErrorMessage(data, statusCode) {
  if (!data) {
    return `Request failed with status ${statusCode}`
  }
  if (typeof data.detail === 'string') {
    return data.detail
  }
  if (typeof data === 'object') {
    const parts = []
    for (const [field, value] of Object.entries(data)) {
      const text = Array.isArray(value) ? value.join(' ') : String(value)
      if (field === 'non_field_errors') {
        parts.push(text)
      } else {
        parts.push(`${field.replace(/_/g, ' ')}: ${text}`)
      }
    }
    if (parts.length > 0) {
      return parts.join(' | ')
    }
  }
  return `Request failed with status ${statusCode}`
}

async function request(path, options = {}) {
  const url = `${API_BASE_URL}${path}`
  const { skipAuth = false, headers: extraHeaders = {}, ...fetchOptions } = options
  const token = skipAuth ? null : getStoredToken()
  const isFormData =
    typeof FormData !== 'undefined' && fetchOptions.body instanceof FormData
  const headers = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...extraHeaders,
  }
  if (token && !headers.Authorization) {
    headers.Authorization = `Token ${token}`
  }

  const response = await fetch(url, {
    ...fetchOptions,
    headers,
  })

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(extractErrorMessage(data, response.status))
    error.status = response.status
    error.data = data
    throw error
  }

  return data
}

export const apiClient = {
  getHealth: () => request('/api/health/'),
  register: (payload) =>
    request('/api/auth/register/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  login: (payload) =>
    request('/api/auth/login/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  logout: () =>
    request('/api/auth/logout/', {
      method: 'POST',
    }),
  getCurrentUser: () => request('/api/auth/me/'),
  getOrganizations: () => request('/api/organizations/'),
  getOrganization: (organizationId) =>
    request(`/api/organizations/${organizationId}/`),
  createOrganization: (payload) =>
    request('/api/organizations/', {
      method: 'POST',
      body: payload instanceof FormData ? payload : JSON.stringify(payload),
    }),
  updateOrganization: (organizationId, payload) =>
    request(`/api/organizations/${organizationId}/`, {
      method: 'PATCH',
      body: payload instanceof FormData ? payload : JSON.stringify(payload),
    }),
  getQueues: (organizationId = null) =>
    request(
      organizationId
        ? `/api/queues/?organization=${encodeURIComponent(organizationId)}`
        : '/api/queues/'
    ),
  getQueueDetail: (queueId) => request(`/api/queues/${queueId}/`),
  createQueue: (payload) =>
    request('/api/queues/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateQueue: (queueId, payload) =>
    request(`/api/queues/${queueId}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  pauseQueue: (queueId) =>
    request(`/api/queues/${queueId}/pause/`, {
      method: 'POST',
    }),
  resumeQueue: (queueId) =>
    request(`/api/queues/${queueId}/resume/`, {
      method: 'POST',
    }),
  joinQueue: (queueId, payload) =>
    request(`/api/queues/${queueId}/join/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  callNextToken: (queueId, counterId = null) =>
    request(`/api/queues/${queueId}/call-next/`, {
      method: 'POST',
      body: JSON.stringify(counterId ? { counter_id: counterId } : {}),
    }),
  skipToken: (tokenId) =>
    request(`/api/tokens/${tokenId}/skip/`, {
      method: 'POST',
    }),
  recallToken: (tokenId, counterId = null) =>
    request(`/api/tokens/${tokenId}/recall/`, {
      method: 'POST',
      body: JSON.stringify(counterId ? { counter_id: counterId } : {}),
    }),
  completeToken: (tokenId) =>
    request(`/api/tokens/${tokenId}/complete/`, {
      method: 'POST',
    }),
  trackToken: (identifier) =>
    request(`/api/tokens/${encodeURIComponent(identifier)}/`),
  getCounters: (organizationId = null) =>
    request(
      organizationId
        ? `/api/counters/?organization=${encodeURIComponent(organizationId)}`
        : '/api/counters/'
    ),
  createCounter: (payload) =>
    request('/api/counters/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCounter: (counterId, payload) =>
    request(`/api/counters/${counterId}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteCounter: (counterId) =>
    request(`/api/counters/${counterId}/`, {
      method: 'DELETE',
    }),
  getStaff: (organizationId = null) =>
    request(
      organizationId
        ? `/api/staff/?organization=${encodeURIComponent(organizationId)}`
        : '/api/staff/'
    ),
  createStaff: (payload) =>
    request('/api/staff/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateStaff: (staffId, payload) =>
    request(`/api/staff/${staffId}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteStaff: (staffId) =>
    request(`/api/staff/${staffId}/`, {
      method: 'DELETE',
    }),
  getNotifications: (organizationId = null) =>
    request(
      organizationId
        ? `/api/notifications/?organization=${encodeURIComponent(organizationId)}`
        : '/api/notifications/'
    ),
  getPublicQueue: (publicSlug) =>
    request(`/api/public/queues/${encodeURIComponent(publicSlug)}/`, {
      skipAuth: true,
    }),
  joinPublicQueue: (publicSlug, payload) =>
    request(`/api/public/queues/${encodeURIComponent(publicSlug)}/join/`, {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuth: true,
    }),
  trackPublicToken: (trackingToken) =>
    request(`/api/public/tokens/${encodeURIComponent(trackingToken)}/`, {
      skipAuth: true,
    }),
  getPublicDisplayBoard: (orgSlug, queueSlug = null) =>
    request(
      queueSlug
        ? `/api/public/display/${encodeURIComponent(orgSlug)}/?queue=${encodeURIComponent(queueSlug)}`
        : `/api/public/display/${encodeURIComponent(orgSlug)}/`,
      { skipAuth: true }
    ),
}
