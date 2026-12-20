// Player cards and post-game endorsements
import type { Endorsement, EndorsementLabel, PlayerProfile } from "../types"
import { detailText } from "../utils/format"
import { authHeaders, loginExpired } from "./auth"
import { API_URL, REQUEST_TIMEOUT_MS } from "./config"


async function read(response: Response) {
  if (response.status === 401) loginExpired()
  const data = (await response.json().catch(() => ({}))) as { detail?: unknown }
  if (!response.ok) throw new Error(detailText(data.detail ?? response.statusText))
  return data
}

interface ApiEndorsement {
  id: number
  gameid: string
  giver: string
  player: string
  label: EndorsementLabel
  locationname: string
  sentat: string
}
function toEndorsement(item: ApiEndorsement): Endorsement {
  return {
    id: String(item.id),
    gameId: item.gameid,
    giver: item.giver,
    player: item.player,
    label: item.label,
    gameLocation: item.locationname,
  }
}

export async function fetchProfile(name: string) {
  const response = await fetch(`${API_URL}/players/${encodeURIComponent(name)}/profile`, {
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return (await read(response)) as PlayerProfile
}

export async function updateMyProfile(changes: { position?: string | null; classyear?: number | null }) {
  const response = await fetch(`${API_URL}/players/me/profile`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(changes),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return (await read(response)) as PlayerProfile
}

export async function fetchEndorsements(name: string) {
  const response = await fetch(`${API_URL}/players/${encodeURIComponent(name)}/endorsements`, {
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  const data = (await read(response)) as { received: ApiEndorsement[]; sent: ApiEndorsement[] }
  return { received: data.received.map(toEndorsement), sent: data.sent.map(toEndorsement) }
}

export async function sendEndorsementApi(gameId: string, player: string, label: EndorsementLabel) {
  const response = await fetch(`${API_URL}/games/${gameId}/endorsements`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ player, label }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return toEndorsement((await read(response)) as ApiEndorsement)
}
