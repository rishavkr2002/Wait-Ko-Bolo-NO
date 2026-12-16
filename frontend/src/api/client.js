const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''
const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')

async function request(path, options = {}) {
  const url = `${API_BASE_URL}${path}`
  const response = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  })

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const message =
      data?.detail ||
      (data && typeof data === 'object'
        ? Object.values(data).flat().join(' ')
        : null) ||
      `Request failed with status ${response.status}`
    throw new Error(message)
  }

  return data
}

export const apiClient = {
  getHealth: () => request('/api/health/'),
  getQueues: () => request('/api/queues/'),
  createQueue: (payload) =>
    request('/api/queues/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  joinQueue: (queueId, payload) =>
    request(`/api/queues/${queueId}/join/`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  callNextToken: (queueId) =>
    request(`/api/queues/${queueId}/call-next/`, {
      method: 'POST',
    }),
  trackToken: (identifier) =>
    request(`/api/tokens/${encodeURIComponent(identifier)}/`),
}
