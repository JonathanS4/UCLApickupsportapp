import type { ApiGame, ChatMessage, CreateGameBody } from "../types"
import { detailText } from "../utils/format"
const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"
export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}
async function read(response: Response) {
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
  const response = await fetch(url, { signal: AbortSignal.timeout(4000) })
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
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(4000),
  })
  const { hosttoken, ...game } = (await read(response)) as ApiGame & { hosttoken: string }
  saveHostToken(game.id, hosttoken)
  return forDisplay(game)
}
const tokenKey = (id: string) => `hosttoken:${id}`
function saveHostToken(id: string, token: string) {
  try {
    localStorage.setItem(tokenKey(id), token)
  } catch {
    // storage unavailable: the game still works, this browser just can't cancel it
  }
}
export function hostToken(id: string) {
  try {
    return localStorage.getItem(tokenKey(id))
  } catch {
    return null
  }
}
export async function cancelGameApi(id: string) {
  const response = await fetch(`${API_URL}/games/${id}`, {
    method: "DELETE",
    headers: { "X-Host-Token": hostToken(id) ?? "" },
    signal: AbortSignal.timeout(4000),
  })
  if (!response.ok) await read(response)
}
export async function leaveGameApi(id: string, playerName: string) {
  const url = new URL(`${API_URL}/games/${id}/join`)
  url.searchParams.set("playername", playerName)
  const response = await fetch(url, { method: "DELETE", signal: AbortSignal.timeout(4000) })
  return forDisplay((await read(response)) as ApiGame)
}
type ApiMessage = { id: number; author: string; text: string; sentat: string }
const toMessage = (m: ApiMessage): ChatMessage => ({ id: String(m.id), author: m.author, text: m.text, at: m.sentat })
export async function fetchMessages(id: string) {
  const response = await fetch(`${API_URL}/games/${id}/messages`, { signal: AbortSignal.timeout(4000) })
  return ((await read(response)) as ApiMessage[]).map(toMessage)
}
export async function sendMessageApi(id: string, author: string, text: string) {
  const response = await fetch(`${API_URL}/games/${id}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ author, text }),
    signal: AbortSignal.timeout(4000),
  })
  return toMessage((await read(response)) as ApiMessage)
}
export async function joinGameApi(id: string, playerName: string) {
  const url = new URL(`${API_URL}/games/${id}/join`)
  url.searchParams.set("playername", playerName)
  const response = await fetch(url, { method: "POST", signal: AbortSignal.timeout(4000) })
  return forDisplay((await read(response)) as ApiGame)
}
