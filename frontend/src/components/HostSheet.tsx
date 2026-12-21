import { useMemo, useState } from "react"
import { FORMATS, SKILLS } from "../constants/sports"
import { venueIdFromLocation } from "../constants/venues"
import { useApp } from "../state/AppState"
import type { FormatId, SkillLevel, Sport } from "../types"
import { formatWhen } from "../utils/format"
import { Button, Chip, Sheet } from "./ui"
// "2026-12-22T18:30" in your own time zone, the format a datetime-local box expects
function toLocalInput(iso: string) {
  const d = new Date(iso)
  const pad = (n: number) => n.toString().padStart(2, "0")
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

// Hosting a new game, or (with editId) changing one you host
export function HostSheet({ editId }: { editId?: string }) {
  const { venues, sportFilter, skillFilter, hostGame, editGame, hosting, setHostOpen, setEditingGameId, games, extras } =
    useApp()
  const editing = editId ? games.find((game) => game.id === editId) : undefined
  const editingExtra = editId ? extras[editId] : undefined
  const [sports, setSports] = useState<Sport>(editing?.sports ?? (sportFilter === "soccer" ? "soccer" : "basketball"))
  const [format, setFormat] = useState<FormatId>(editingExtra?.format ?? (sports === "soccer" ? "7v7" : "5v5"))
  const [skill, setSkill] = useState<SkillLevel>(
    editing?.skilllevel ?? (skillFilter === "all" ? "intermediate" : skillFilter),
  )
  const [venueId, setVenueId] = useState(
    editing
      ? editingExtra?.venueId ?? venueIdFromLocation(editing.location)
      : venues.find((venue) => venue.sports.includes(sports))?.id ?? "wooden",
  )
  // Editing starts on "Pick a time", filled in with the game's current start
  const [when, setWhen] = useState(editing ? -1 : 0)
  const [custom, setCustom] = useState(editing ? toLocalInput(editing.starttime) : "")
  const [duration, setDuration] = useState(editing?.duration ?? 90)
  const durations = [...new Set([60, 90, 120, 180, duration])].sort((a, b) => a - b)
  const close = () => (editId ? setEditingGameId(null) : setHostOpen(false))
  const presets = useMemo(() => {
    const soon = new Date(Date.now() + 45 * 60 * 1000)
    // Backend only accepts times on a 15-minute mark (:00, :15, :30, :45) with no seconds
    soon.setMinutes(Math.ceil(soon.getMinutes() / 15) * 15, 0, 0)
    const evening = nextAt(19, 30)
    const afternoon = nextAt(16, 0)
    return [
      { label: "In ~45 min", iso: soon.toISOString() },
      evening,
      afternoon,
    ]
  }, [])
  const customDate = custom ? new Date(custom) : null
  let timeError: string | null = null
  if (when === -1) {
    if (!customDate || Number.isNaN(customDate.getTime())) timeError = "Pick a date and time."
    else if (customDate.getTime() <= Date.now()) timeError = "Pick a time in the future."
    else if (customDate.getMinutes() % 15 !== 0) timeError = "Start on :00, :15, :30 or :45."
  }
  function chooseSport(next: Sport) {
    setSports(next)
    const nextFormat: FormatId = next === "basketball" ? "5v5" : "7v7"
    setFormat(nextFormat)
    const venue = venues.find((item) => item.sports.includes(next))
    if (venue) setVenueId(venue.id)
  }
  const choices = venues.filter((venue) => venue.sports.includes(sports))
  return (
    <Sheet title={editId ? "Edit game" : "Host a game"} onClose={close}>
      <p className="mb-3 text-xs text-[#1E1E1E]/60">
        {editId
          ? "Everyone who joined stays in the game. The sport can't be changed; cancel and re-post for that."
          : "Posts to the UCLA Pickup Sports API. Basketball caps at 10, soccer at 22."}
      </p>
      {!editId && (
        <div className="flex gap-2">
          {(["basketball", "soccer"] as const).map((sport) => (
            <Chip key={sport} active={sports === sport} onClick={() => chooseSport(sport)}>
              <span className="capitalize">{sport}</span>
            </Chip>
          ))}
        </div>
      )}
      <div className="no-scrollbar mt-3 flex gap-2 overflow-x-auto">
        {FORMATS.filter((item) => item.sports === sports).map((item) => (
          <Chip key={item.id} active={format === item.id} onClick={() => setFormat(item.id)}>
            {item.label}
          </Chip>
        ))}
      </div>
      <div className="no-scrollbar mt-3 flex gap-2 overflow-x-auto">
        {SKILLS.map((item) => (
          <Chip key={item.value} active={skill === item.value} onClick={() => setSkill(item.value)}>
            {item.label}
          </Chip>
        ))}
      </div>
      <div className="mt-3 space-y-2">
        {choices.map((venue) => (
          <button
            key={venue.id}
            onClick={() => setVenueId(venue.id)}
            className={`block w-full rounded-2xl px-3 py-2 text-left text-sm ${venueId === venue.id ? "bg-[#2774AE] text-white" : "bg-white"}`}
          >
            <span className="font-semibold">{venue.name}</span>
            <span className="mt-0.5 block text-xs opacity-70">
              {venue.detail} · {venue.area}
            </span>
          </button>
        ))}
      </div>
      <div className="no-scrollbar mt-3 flex gap-2 overflow-x-auto">
        {presets.map((preset, index) => (
          <Chip key={preset.label} active={when === index} onClick={() => setWhen(index)}>
            {preset.label}
            <span className="sr-only">{formatWhen(preset.iso)}</span>
          </Chip>
        ))}
        <Chip active={when === -1} onClick={() => setWhen(-1)}>
          Pick a time
        </Chip>
      </div>
      {when === -1 && (
        <>
          <input
            type="datetime-local"
            aria-label="Start time"
            step={900}
            value={custom}
            onChange={(event) => setCustom(event.target.value)}
            className="mt-2 w-full rounded-2xl bg-white px-3 py-3 text-sm outline-none ring-1 ring-black/10"
          />
          {timeError && <p className="mt-1 text-xs text-[#D92D20]">{timeError}</p>}
        </>
      )}
      <div className="no-scrollbar mt-3 flex gap-2 overflow-x-auto">
        {durations.map((minutes) => (
          <Chip key={minutes} active={duration === minutes} onClick={() => setDuration(minutes)}>
            {minutes / 60} hr
          </Chip>
        ))}
      </div>
      <Button
        className="mt-4 w-full"
        tone="gold"
        disabled={hosting || timeError !== null}
        onClick={() => {
          const input = {
            sports,
            format,
            skilllevel: skill,
            venueId,
            starttime: when === -1 && customDate ? customDate.toISOString() : presets[when].iso,
            duration,
          }
          void (editId ? editGame(editId, input) : hostGame(input))
        }}
      >
        {hosting ? (editId ? "Saving…" : "Posting…") : editId ? "Save changes" : "Post game"}
      </Button>
    </Sheet>
  )
}
function nextAt(hour: number, minute: number) {
  const date = new Date()
  date.setHours(hour, minute, 0, 0)
  let prefix = "Today"
  if (date.getTime() < Date.now() + 20 * 60 * 1000) {
    date.setDate(date.getDate() + 1)
    prefix = "Tomorrow"
  }
  const h = hour > 12 ? hour - 12 : hour
  const m = minute.toString().padStart(2, "0")
  return { label: `${prefix} ${h}:${m} PM`, iso: date.toISOString() }
}