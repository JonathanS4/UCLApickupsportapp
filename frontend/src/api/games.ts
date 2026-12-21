import type { ApiGame, ChatMessage, CreateGameBody } from "../types"
import { detailText } from "../utils/format"
import { authHeaders, loginExpired } from "./auth"
import { API_URL, REQUEST_TIMEOUT_MS } from "./config"
export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}
async function read(response: Response) {
  // 401 = our login is missing or expired: drop it and go back to the login screen
  if (response.status === 401) loginExpired()
  if (!response.ok) {
    let detail: unknown = response.statusText
    try {
      const body = (await response.json()) as { detail?: unknown }
      detail = body.detail ?? body
    } catch {
      detail = response.statusText
    }
    throw new ApiError(detailText(detail), response.status)
  }
  return response.json() as Promise<unknown>
}
// The backend sends a location id ("wooden") plus a full name in locationname.
// Show the full name everywhere in the app.
function forDisplay(game: ApiGame & { locationname?: string }): ApiGame {
  return { ...game, location: game.locationname ?? game.location }
}

async function getList(url: string | URL) {
  const response = await fetch(url, { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) })
  const data = await read(response)
  if (!Array.isArray(data)) throw new ApiError("Unexpected games payload", 500)
  return (data as ApiGame[]).map(forDisplay)
}

// Open games for everyone, plus this player's own games including ones that ended
// (GET /games hides ended games, but the Games tab shows them under "Wrapped").
export async function fetchGames(playerName: string) {
  const mineUrl = new URL(`${API_URL}/players/${encodeURIComponent(playerName)}/games`)
  mineUrl.searchParams.set("include_past", "true")
  const [open, mine] = await Promise.all([getList(`${API_URL}/games`), getList(mineUrl)])
  const byId = new Map<string, ApiGame>()
  for (const game of [...open, ...mine]) byId.set(game.id, game)
  return [...byId.values()]
}
export async function createGame(body: CreateGameBody) {
  const response = await fetch(`${API_URL}/games`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}
// Host-only: change a game's place, time, length, format or skill level
export async function editGameApi(id: string, changes: Partial<CreateGameBody>) {
  const response = await fetch(`${API_URL}/games/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(changes),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}
export async function cancelGameApi(id: string) {
  const response = await fetch(`${API_URL}/games/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  // 204 means "done, nothing to send back", so only read the body when something went wrong
  if (!response.ok) await read(response)
}
// Join and leave act as whoever is logged in, so there's no name to pass
export async function leaveGameApi(id: string) {
  const response = await fetch(`${API_URL}/games/${id}/join`, {
    method: "DELETE",
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}
export async function joinGameApi(id: string) {
  const response = await fetch(`${API_URL}/games/${id}/join`, {
    method: "POST",
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}

// ---------- equipment: "I'll bring the ball" ----------
// Both return the updated game, including who has each item now
export async function claimEquipmentApi(gameId: string, item: string) {
  const response = await fetch(`${API_URL}/games/${gameId}/equipment/${item}`, {
    method: "POST",
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}
export async function releaseEquipmentApi(gameId: string, item: string) {
  const response = await fetch(`${API_URL}/games/${gameId}/equipment/${item}`, {
    method: "DELETE",
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return forDisplay((await read(response)) as ApiGame)
}

// ---------- team chat ----------
interface ApiMessage {
  id: number
  author: string
  text: string
  sentat: string
}
function toChat(message: ApiMessage): ChatMessage {
  return { id: String(message.id), author: message.author, text: message.text, at: message.sentat }
}
export async function fetchMessages(gameId: string) {
  const response = await fetch(`${API_URL}/games/${gameId}/messages`, {
    headers: authHeaders(),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return ((await read(response)) as ApiMessage[]).map(toChat)
}
export async function sendMessageApi(gameId: string, text: string) {
  const response = await fetch(`${API_URL}/games/${gameId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ text }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return toChat((await read(response)) as ApiMessage)
}
