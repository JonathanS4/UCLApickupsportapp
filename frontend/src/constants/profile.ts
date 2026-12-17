const NAME_KEY = "bruinplay:name"
function readName() {
  try {
    return localStorage.getItem(NAME_KEY)?.trim() || null
  } catch {
    return null
  }
}
export const savedName = readName()
export function saveName(name: string | null) {
  try {
    if (name) localStorage.setItem(NAME_KEY, name)
    else localStorage.removeItem(NAME_KEY)
  } catch {
    window.alert("Your browser is blocking storage, so the name can't be saved.")
    return
  }
  // CURRENT_USER is read once at startup
  window.location.reload()
}
export const CURRENT_USER = savedName ?? "Guest"
export const FRIENDS = [
  "Luis Ortega",
  "Priya Shah",
  "Noah Kim",
  "Aisha Brooks",
  "Evan Cho",
  "Sofia Reyes",
  "Jordan Hale",
  "Chris Patel",
]
export const PROFILE = {
  name: CURRENT_USER,
  position: "PG",
  overall: 86,
  sportLine: "Basketball · also queues soccer",
  year: "UCLA · Class of 2027",
  season: "Fall 2026",
  tags: ["Floor General", "3-and-D"],
  stats: [
    { label: "Games", value: "46" },
    { label: "Win %", value: "68" },
    { label: "MVP", value: "11" },
    { label: "Sportsmanship", value: "4.8" },
  ],
  received: [
    { player: "Luis Ortega", label: "Match MVP" },
    { player: "Priya Shah", label: "Great Sportsmanship" },
    { player: "Noah Kim", label: "Great Sportsmanship" },
  ],
}