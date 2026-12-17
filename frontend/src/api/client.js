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
  if (statusCode >= 500) {
    return typeof data?.detail === 'string'
      ? data.detail
      : `Service temporarily unavailable (${statusCode}). Please try again shortly.`
  }
  if (!data) {
    return 'Unable to complete your request right now. Please try again.'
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
  return 'Unable to complete your request right now. Please try again.'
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

function buildAnalyticsParams(organizationId, filter = {}) {
  const params = new URLSearchParams()
  if (organizationId) {
    params.set('organization', String(organizationId))
  }
  if (filter.preset) {
    params.set('preset', filter.preset)
  }
  if (filter.preset === 'custom') {
    if (filter.startDate) params.set('start_date', filter.startDate)
    if (filter.endDate) params.set('end_date', filter.endDate)
  }
  return params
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
  getPublicTokenPreferences: (trackingToken) =>
    request(
      `/api/public/tokens/${encodeURIComponent(trackingToken)}/preferences/`,
      { skipAuth: true }
    ),
  updatePublicTokenPreferences: (trackingToken, payload) =>
    request(
      `/api/public/tokens/${encodeURIComponent(trackingToken)}/preferences/`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
        skipAuth: true,
      }
    ),
  getNotificationCenter: (organizationId, filters = {}) => {
    const params = new URLSearchParams()
    if (organizationId) params.set('organization', String(organizationId))
    if (filters.delivery_status) params.set('delivery_status', filters.delivery_status)
    if (filters.channel) params.set('channel', filters.channel)
    const qs = params.toString()
    return request(qs ? `/api/notifications/center/?${qs}` : '/api/notifications/center/')
  },
  markNotificationRead: (notificationId) =>
    request(`/api/notifications/in-app/${notificationId}/read/`, {
      method: 'POST',
    }),
  markAllNotificationsRead: (organizationId = null) =>
    request('/api/notifications/in-app/mark-all-read/', {
      method: 'POST',
      body: JSON.stringify(organizationId ? { organization: organizationId } : {}),
    }),
  getNotificationSettings: (organizationId) =>
    request(`/api/notifications/settings/?organization=${encodeURIComponent(organizationId)}`),
  updateNotificationSettings: (organizationId, payload) =>
    request(`/api/notifications/settings/?organization=${encodeURIComponent(organizationId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  retryNotificationEvent: (eventId) =>
    request(`/api/notifications/events/${eventId}/retry/`, {
      method: 'POST',
    }),
  getPublicDisplayBoard: (orgSlug, queueSlug = null) =>
    request(
      queueSlug
        ? `/api/public/display/${encodeURIComponent(orgSlug)}/?queue=${encodeURIComponent(queueSlug)}`
        : `/api/public/display/${encodeURIComponent(orgSlug)}/`,
      { skipAuth: true }
    ),
  getAnalyticsOverview: (organizationId, filter = {}) => {
    const qs = buildAnalyticsParams(organizationId, filter).toString()
    return request(`/api/analytics/overview/?${qs}`)
  },
  getAnalyticsTrends: (organizationId, filter = {}) => {
    const qs = buildAnalyticsParams(organizationId, filter).toString()
    return request(`/api/analytics/trends/?${qs}`)
  },
  getAnalyticsPerformance: (organizationId, filter = {}) => {
    const qs = buildAnalyticsParams(organizationId, filter).toString()
    return request(`/api/analytics/performance/?${qs}`)
  },
  downloadAnalyticsReport: async (
    organizationId,
    reportType,
    exportFormat,
    filter = {}
  ) => {
    const params = buildAnalyticsParams(organizationId, filter)
    params.set('report', reportType)
    params.set('export_format', exportFormat)

    const token = getStoredToken()
    const headers = {}
    if (token) {
      headers.Authorization = `Token ${token}`
    }

    const response = await fetch(
      `${API_BASE_URL}/api/analytics/export/?${params.toString()}`,
      { headers }
    )
    if (!response.ok) {
      const errData = await response.json().catch(() => null)
      const err = new Error(
        extractErrorMessage(errData, response.status)
      )
      err.status = response.status
      throw err
    }

    const blob = await response.blob()
    const disposition = response.headers.get('Content-Disposition') || ''
    const match = disposition.match(/filename="?([^"]+)"?/)
    const filename =
      match?.[1] || `wkbn-${reportType}.${exportFormat}`

    const objectUrl = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(objectUrl)
    return filename
  },
}
