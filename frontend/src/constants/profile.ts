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
export const POSITIONS = ["PG", "SG", "SF", "PF", "C", "GK", "DEF", "MID", "FWD"]

// "Fall 2026", "Winter 2027"... for the label under your card
export function currentSeason(date = new Date()) {
  const month = date.getMonth() // 0 = January
  const name = month <= 2 ? "Winter" : month <= 5 ? "Spring" : month <= 7 ? "Summer" : "Fall"
  return `${name} ${date.getFullYear()}`
}
