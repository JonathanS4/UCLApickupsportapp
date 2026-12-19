import { FORMATS, SKILLS, skillLabel } from "../constants/sports"
import { CURRENT_USER } from "../constants/profile"
import { GameCard } from "../components/GameCard"
import { Button, Chip } from "../components/ui"
import { useApp } from "../state/AppState"
import { formatWhen } from "../utils/format"
import { filterGames, spotsLeft } from "../utils/match"

export function LobbyScreen() {
  const app = useApp()
  const visible = filterGames(app.games, app.extras, {
    sports: app.sportFilter,
    skill: app.skillFilter,
    format: app.formatFilter,
  })
  const urgent = visible.find((game) => spotsLeft(game) === 1 && !game.players.includes(CURRENT_USER))
  const formats = FORMATS.filter((format) => app.sportFilter === "all" || format.sports === app.sportFilter)

  return (
    <div className="space-y-3 px-4 pb-5">
      <div className="flex items-center justify-between text-xs">
        <p className="font-medium text-[#1E1E1E]/60">
          {app.apiOnline === null && "Checking the pickup API…"}
          {app.apiOnline === true && "Pickup API connected"}
          {app.apiOnline === false && "Pickup API offline — campus games stay on this phone"}
        </p>
        <button className="font-semibold text-[#2774AE]" onClick={() => void app.refresh()}>
          Sync
        </button>
      </div>

      <div className="no-scrollbar flex gap-2 overflow-x-auto">
        <Chip active={app.sportFilter === "all"} onClick={() => app.setSportFilter("all")}>
          All sports
        </Chip>
        <Chip active={app.sportFilter === "basketball"} onClick={() => app.setSportFilter("basketball")}>
          Basketball
        </Chip>
        <Chip active={app.sportFilter === "soccer"} onClick={() => app.setSportFilter("soccer")}>
          Soccer
        </Chip>
      </div>
      <div className="no-scrollbar flex gap-2 overflow-x-auto">
        <Chip active={app.skillFilter === "all"} onClick={() => app.setSkillFilter("all")}>
          All skills
        </Chip>
        {SKILLS.filter((skill) => skill.value !== "all").map((skill) => (
          <Chip key={skill.value} active={app.skillFilter === skill.value} onClick={() => app.setSkillFilter(skill.value)}>
            {skill.label}
          </Chip>
        ))}
      </div>
      <div className="no-scrollbar flex gap-2 overflow-x-auto">
        <Chip active={app.formatFilter === "all"} onClick={() => app.setFormatFilter("all")}>
          Any format
        </Chip>
        {formats.map((format) => (
          <Chip key={format.id} active={app.formatFilter === format.id} onClick={() => app.setFormatFilter(format.id)}>
            {format.label}
          </Chip>
        ))}
      </div>

      {urgent && app.extras[urgent.id] && (
        <button
          className="w-full rounded-3xl bg-[#FFD100] p-4 text-left shadow-sm"
          onClick={() => void app.joinGame(urgent.id)}
        >
          <p className="text-[11px] font-bold uppercase tracking-[0.16em]">Need +1 nearby</p>
          <p className="mt-1 text-base font-semibold">{urgent.location}</p>
          <p className="text-xs">
            {app.extras[urgent.id].format} · {skillLabel(urgent.skilllevel)} · {formatWhen(urgent.starttime)} · {urgent.players.length}/
            {urgent.maxplayers}
          </p>
          <span className="mt-2 inline-block rounded-full bg-[#1E1E1E] px-3 py-1 text-xs font-semibold text-white">I'm in</span>
        </button>
      )}

      <div className="flex items-end justify-between">
        <h2 className="font-display text-3xl uppercase leading-none">Open games</h2>
        <span className="text-xs font-semibold text-[#1E1E1E]/45">{visible.length}</span>
      </div>
      {visible.length === 0 && (
        <p className="rounded-3xl bg-white p-4 text-sm text-[#1E1E1E]/60">
          {app.sportFilter === "all" && app.skillFilter === "all" && app.formatFilter === "all"
            ? "No open games right now. Host one and get a run going!"
            : "No runs match these filters."}
        </p>
      )}
      {visible.map((game) => {
        const extra = app.extras[game.id]
        if (!extra) return null
        return (
          <GameCard
            key={game.id}
            game={game}
            extra={extra}
            joining={app.joiningId === game.id}
            onOpen={() => app.setOpenGameId(game.id)}
            onJoin={() => void app.joinGame(game.id)}
          />
        )
      })}
      <Button className="w-full" onClick={() => app.setHostOpen(true)}>
        Host a game
      </Button>

      <p className="rounded-3xl bg-white p-4 text-center text-xs text-[#1E1E1E]/55">
        Parties, matchmaking and court rotation are coming soon.
      </p>
    </div>
  )
}
