import { useEffect, useState } from "react"
import { logout } from "../api/auth"
import { EndorsePanel } from "../components/EndorsePanel"
import { PlayerCard } from "../components/PlayerCard"
import { Button } from "../components/ui"
import { CURRENT_USER, POSITIONS, currentSeason } from "../constants/profile"
import { useApp } from "../state/AppState"

const thisYear = new Date().getFullYear()
const CLASS_YEARS = Array.from({ length: 6 }, (_, i) => thisYear - 1 + i)

export function ProfileScreen() {
  const { games, extras, endorsements, received, profile, loadProfile, saveProfile } = useApp()
  const wrapped = games.find((game) => extras[game.id]?.phase === "completed" && game.players.includes(CURRENT_USER))
  const [editing, setEditing] = useState(false)
  const [position, setPosition] = useState("")
  const [classyear, setClassyear] = useState("")

  // Fresh numbers every time you open your profile
  useEffect(() => {
    void loadProfile()
  }, [loadProfile])

  function startEditing() {
    setPosition(profile?.position ?? "")
    setClassyear(profile?.classyear ? String(profile.classyear) : "")
    setEditing(true)
  }

  async function save() {
    const ok = await saveProfile({ position: position || null, classyear: classyear ? Number(classyear) : null })
    if (ok) setEditing(false)
  }

  const select = "mt-1 w-full rounded-2xl bg-[#F4F6F8] px-3 py-3 text-sm outline-none ring-1 ring-black/5"

  return (
    <div className="space-y-4 px-4 pb-6">
      <PlayerCard card={profile} />
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#1E1E1E]/45">{currentSeason()} card</p>
        {!editing && (
          <button className="text-xs font-semibold text-[#2774AE]" onClick={startEditing}>
            Edit card
          </button>
        )}
      </div>

      {editing && (
        <section className="space-y-3 rounded-3xl bg-white p-4">
          <label className="block text-xs font-semibold text-[#1E1E1E]/70">
            Position
            <select className={select} value={position} onChange={(event) => setPosition(event.target.value)}>
              <option value="">Not set</option>
              {POSITIONS.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs font-semibold text-[#1E1E1E]/70">
            Class of
            <select className={select} value={classyear} onChange={(event) => setClassyear(event.target.value)}>
              <option value="">Not set</option>
              {CLASS_YEARS.map((year) => (
                <option key={year} value={year}>
                  {year}
                </option>
              ))}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <Button tone="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
            <Button tone="gold" onClick={() => void save()}>
              Save
            </Button>
          </div>
        </section>
      )}

      <section>
        <h2 className="font-display text-3xl uppercase leading-none">Received</h2>
        {received.length === 0 ? (
          <p className="mt-2 rounded-2xl bg-white px-3 py-3 text-sm text-[#1E1E1E]/60">
            Nothing yet. Teammates can endorse you after a game wraps.
          </p>
        ) : (
          <ul className="mt-2 space-y-2">
            {received.map((item) => (
              <li key={item.id} className="rounded-2xl bg-white px-3 py-3 text-sm">
                <span className="font-semibold">{item.label}</span>
                <span className="block text-xs text-[#1E1E1E]/55">
                  from {item.giver} · {item.gameLocation}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {wrapped && <EndorsePanel game={wrapped} />}

      <section>
        <h2 className="font-display text-3xl uppercase leading-none">Sent</h2>
        {endorsements.length === 0 ? (
          <p className="mt-2 rounded-2xl bg-white px-3 py-3 text-sm text-[#1E1E1E]/60">
            After a game, endorse a teammate for sportsmanship or as Match MVP.
          </p>
        ) : (
          <ul className="mt-2 space-y-2">
            {endorsements.map((item) => (
              <li key={item.id} className="rounded-2xl bg-white px-3 py-3 text-sm">
                <span className="font-semibold">
                  {item.label} · {item.player}
                </span>
                <span className="block text-xs text-[#1E1E1E]/55">{item.gameLocation}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Button tone="ghost" className="w-full" onClick={() => void logout()}>
        Log out ({CURRENT_USER})
      </Button>
    </div>
  )
}
