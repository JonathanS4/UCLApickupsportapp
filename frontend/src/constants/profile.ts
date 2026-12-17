// Set once at startup from the logged-in account (see main.tsx)
export let CURRENT_USER = ""
export function setCurrentUser(name: string) {
  CURRENT_USER = name
}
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
  get name() {
    return CURRENT_USER
  },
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