import { ShieldCheck } from "lucide-react"
import { CURRENT_USER } from "../constants/profile"
import type { PlayerProfile } from "../types"

// "Basketball · also plays soccer", based on the games you've actually played
function sportLine(card: PlayerProfile) {
  const played = Object.entries(card.sportsplayed).sort((a, b) => (b[1] ?? 0) - (a[1] ?? 0))
  if (played.length === 0) return "Hasn't played a run yet"
  const [main, other] = played.map(([sport]) => sport[0].toUpperCase() + sport.slice(1))
  return other ? `${main} · also plays ${other.toLowerCase()}` : main
}

// Badges earned from real endorsements and hosting
function tags(card: PlayerProfile) {
  const list: string[] = []
  if (card.mvps > 0) list.push(card.mvps === 1 ? "Match MVP" : `Match MVP ×${card.mvps}`)
  if (card.sportsmanship > 0) list.push(card.sportsmanship === 1 ? "Good Sport" : `Good Sport ×${card.sportsmanship}`)
  if (card.gameshosted >= 3) list.push("Organizer")
  if (list.length === 0) list.push("New Bruin")
  return list
}

export function PlayerCard({ card }: { card: PlayerProfile | null }) {
  const stats = [
    { label: "Games", value: card?.gamesplayed ?? "–" },
    { label: "Hosted", value: card?.gameshosted ?? "–" },
    { label: "MVP", value: card?.mvps ?? "–" },
    { label: "Good sport", value: card?.sportsmanship ?? "–" },
  ]
  return (
    <article className="foil relative overflow-hidden rounded-[28px] bg-gradient-to-br from-[#2774AE] via-[#1b5d90] to-[#10283d] text-white shadow-xl">
      <div className="absolute -right-8 -top-10 h-32 w-32 rounded-full bg-[#FFD100]/25" />
      <div className="flex items-start justify-between p-5">
        <div>
          <p className="font-display text-6xl leading-none">{card?.gamesplayed ?? "–"}</p>
          <p className="text-[11px] font-bold tracking-[0.22em] text-[#FFD100]">GAMES</p>
          <p className="mt-2 font-display text-2xl leading-none">{card?.position ?? "—"}</p>
        </div>
        <div className="text-right">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#FFD100] px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#1E1E1E]">
            <ShieldCheck size={12} />
            Bruin verified
          </span>
          <p className="mt-3 font-display text-4xl uppercase leading-none">{card?.username ?? CURRENT_USER}</p>
          <p className="mt-1 text-sm text-white/75">{card ? sportLine(card) : "Loading…"}</p>
          <p className="text-xs text-white/60">{card?.classyear ? `UCLA · Class of ${card.classyear}` : "UCLA"}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 px-5">
        {(card ? tags(card) : []).map((tag) => (
          <span key={tag} className="rounded-full border border-[#FFD100] px-2 py-1 text-[11px] font-semibold text-[#FFD100]">
            {tag}
          </span>
        ))}
      </div>
      <div className="mt-4 grid grid-cols-4 bg-black/25">
        {stats.map((stat) => (
          <div key={stat.label} className="px-2 py-3 text-center">
            <p className="font-display text-2xl leading-none">{stat.value}</p>
            <p className="mt-1 text-[9px] font-semibold uppercase tracking-wider text-white/70">{stat.label}</p>
          </div>
        ))}
      </div>
    </article>
  )
}
