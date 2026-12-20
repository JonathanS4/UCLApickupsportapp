// Login, signup, logout, and remembering the login token in this browser
import { detailText } from "../utils/format"
import { API_URL, REQUEST_TIMEOUT_MS } from "./config"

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

// Thrown when the password was right but the email hasn't been verified yet
export class UnverifiedError extends Error {
  email: string
  constructor(email: string) {
    super("Verify your email first")
    this.email = email
  }
}

async function send(path: string, body: unknown) {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  const data = (await response.json().catch(() => ({}))) as { detail?: unknown; username?: string; token?: string }
  if (response.status === 403 && data.detail && typeof data.detail === "object" && "email" in data.detail) {
    throw new UnverifiedError(String((data.detail as { email: unknown }).email))
  }
  if (!response.ok) throw new Error(detailText(data.detail ?? response.statusText))
  if (data.token) saveToken(data.token)
  return data.username ?? ""
}

// Signing up emails a code. Nobody is logged in until verify() succeeds.
export async function signup(username: string, email: string, password: string) {
  await send("/auth/signup", { username, email, password })
}
export const verify = (email: string, code: string) => send("/auth/verify", { email, code })
// Forgot password: we email a code (the answer is always the same, whether or not the email has an account)
export async function forgotPassword(email: string) {
  await send("/auth/forgot", { email })
}
export const resetPassword = (email: string, code: string, password: string) =>
  send("/auth/reset", { email, code, password })
export const login = (username: string, password: string) => send("/auth/login", { username, password })
export async function resendCode(email: string) {
  await fetch(`${API_URL}/auth/resend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  }).catch(() => {})
}

// Who is logged in? null = nobody (or the saved login expired)
export async function whoAmI(): Promise<string | null> {
  if (!savedToken()) return null
  const response = await fetch(`${API_URL}/auth/me`, { headers: authHeaders(), signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) })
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
