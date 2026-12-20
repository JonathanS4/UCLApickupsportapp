// Places to play, and how busy each one is right now (from student crowd reports)
import { detailText } from "../utils/format"
import { authHeaders, loginExpired } from "./auth"
import { API_URL, REQUEST_TIMEOUT_MS } from "./config"


export interface ApiLocation {
  id: string
  name: string
  sports: string[]
  crowd: "open" | "moderate" | "full" | null // null = no report in the last 2 hours
  reportedby: string | null
  reportedat: string | null
  mapsquery: string
}

async function read(response: Response) {
  if (response.status === 401) loginExpired()
  const data = (await response.json().catch(() => ({}))) as { detail?: unknown }
  if (!response.ok) throw new Error(detailText(data.detail ?? response.statusText))
  return data
}

export async function fetchLocations() {
  const response = await fetch(`${API_URL}/locations`, { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) })
  return (await read(response)) as ApiLocation[]
}

export async function reportCrowdApi(locationId: string, crowd: "open" | "moderate" | "full") {
  const response = await fetch(`${API_URL}/locations/${locationId}/reports`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ crowd }),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  })
  return (await read(response)) as ApiLocation
}
