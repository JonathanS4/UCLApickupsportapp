// Login, signup, logout, and remembering the login token in this browser
import { detailText } from "../utils/format"

const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"
const TOKEN_KEY = "bruinplay:token"

export function savedToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}
function saveToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    // storage blocked: you'll just need to log in again next time
  }
}

// Every request that needs to know who you are sends this header
export function authHeaders(): Record<string, string> {
  const token = savedToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function send(path: string, body: unknown) {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(6000),
  })
  const data = (await response.json().catch(() => ({}))) as { detail?: unknown; username?: string; token?: string }
  if (!response.ok) throw new Error(detailText(data.detail ?? response.statusText))
  saveToken(data.token ?? null)
  return data.username ?? ""
}

export const signup = (username: string, password: string) => send("/auth/signup", { username, password })
export const login = (username: string, password: string) => send("/auth/login", { username, password })

// Who is logged in? null = nobody (or the saved login expired)
export async function whoAmI(): Promise<string | null> {
  if (!savedToken()) return null
  const response = await fetch(`${API_URL}/auth/me`, { headers: authHeaders(), signal: AbortSignal.timeout(6000) })
  if (response.status === 401) {
    saveToken(null)
    return null
  }
  if (!response.ok) throw new Error("Could not reach the pickup API")
  return ((await response.json()) as { username: string }).username
}

export async function logout() {
  await fetch(`${API_URL}/auth/logout`, { method: "POST", headers: authHeaders() }).catch(() => {})
  saveToken(null)
  window.location.reload()
}

// Called when the backend says our login is no longer valid
export function loginExpired() {
  saveToken(null)
  window.location.reload()
}
