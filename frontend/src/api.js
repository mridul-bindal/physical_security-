export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

export async function request(path, { body, method = 'GET', token, signal } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers['X-CSRF-Token'] = token
  const response = await fetch(`/api${path}`, {
    method, headers, credentials: 'same-origin', cache: 'no-store', signal,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (response.status === 204) return null
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(response.status, result?.error || `Request failed (HTTP ${response.status})`)
  }
  if (result === null) throw new Error('The server returned an invalid response')
  return result
}

export async function signIn(username, password) {
  const { csrf_token: token } = await request('/auth/csrf')
  return request('/auth/login', { method: 'POST', body: { username, password }, token })
}

export function collectionUrl(path, filters) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== '' && value != null) query.set(key, value)
  }
  return `${path}?${query}`
}
