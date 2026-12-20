export type Sport = "basketball" | "soccer"

export type SkillLevel = "beginner" | "intermediate" | "advanced" | "all"

export type FormatId = "3v3" | "5v5" | "7v7" | "11v11"

export type Crowd = "open" | "moderate" | "full" | "unknown" // unknown = no recent report

export type TabId = "explore" | "lobby" | "games" | "profile"

export type Phase = "upcoming" | "live" | "completed"

export type EndorsementLabel = "Great Sportsmanship" | "Match MVP"

export interface ApiGame {
  id: string
  sports: Sport
  location: string
  starttime: string
  maxplayers: number
  skilllevel: SkillLevel
  players: string[]
  host?: string
  duration?: number
  endtime?: string
  status?: string
  spotsremaining?: number
  format?: FormatId
  equipment?: { id: string; label: string; claimedby: string | null }[]
}

export interface Game extends ApiGame {
  source: "local" | "api"
}

export interface CreateGameBody {
  sports: Sport
  location: string
  starttime: string
  maxplayers: number
  skilllevel: SkillLevel
  duration: number
  format: FormatId
}

export interface EquipmentItem {
  id: string
  label: string
  claimedBy: string | null
}

export interface ChatMessage {
  id: string
  author: string
  text: string
  at: string
}

export interface GameExtras {
  format: FormatId
  venueId: string
  phase: Phase
  equipment: EquipmentItem[]
  messages: ChatMessage[]
}

export interface Venue {
  id: string
  name: string
  short: string
  detail: string
  area: string
  sports: Sport[]
  crowd: Crowd
  x: number
  y: number
  blurb: string
  lastReport: string | null
  mapsQuery?: string // what to search in Google Maps for directions
}

export interface PartyMember {
  name: string
  ready: boolean
}

export interface Party {
  name: string
  sports: Sport
  format: FormatId
  skilllevel: SkillLevel
  members: PartyMember[]
}

export interface QueueEntry {
  id: string
  sports: Sport
  format: FormatId
  skilllevel: SkillLevel
  names: string[]
  label: string
}

export interface Rotation {
  active: string
  onDeck: string[]
  previous: string | null
}

export interface Endorsement {
  id: string
  gameId: string
  giver: string
  player: string // who received it
  label: EndorsementLabel
  gameLocation: string
}

// A player's card, with real numbers from the backend
export interface PlayerProfile {
  username: string
  position: string | null
  classyear: number | null
  gamesplayed: number
  gameshosted: number
  sportsplayed: Partial<Record<Sport, number>>
  mvps: number
  sportsmanship: number
  joined: string
}

export interface HostInput {
  sports: Sport
  format: FormatId
  skilllevel: SkillLevel
  venueId: string
  starttime: string
  duration: number
}

export interface Toast {
  id: string
  text: string
}
