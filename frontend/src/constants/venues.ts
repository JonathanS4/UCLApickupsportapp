import type { Crowd, Venue } from "../types"
export const CROWD: Record<Crowd, { label: string; dot: string; meter: number }> = {
  open: { label: "Open / Low Crowd", dot: "#1F9D55", meter: 28 },
  moderate: { label: "Moderate / Half Courts Busy", dot: "#C89600", meter: 62 },
  full: { label: "Full / Heavy Rotation", dot: "#D92D20", meter: 94 },
  unknown: { label: "No recent reports", dot: "#9CA3AF", meter: 0 },
}
export const VENUES: Venue[] = [
  {
    id: "wooden",
    name: "John Wooden Center",
    short: "Wooden",
    detail: "Pardee Gym",
    area: "Central campus",
    sports: ["basketball"],
    crowd: "moderate",
    x: 62,
    y: 48,
    blurb: "Open rec basketball is in Pardee Gym while Collins Court is closed for renovation.",
    lastReport: null,
  },
  {
    id: "drake",
    name: "Drake Stadium",
    short: "Drake",
    detail: "Marshall Field",
    area: "West campus",
    sports: ["soccer"],
    crowd: "open",
    x: 36,
    y: 40,
    blurb: "Grass pitch on west campus.",
    lastReport: null,
  },
  {
    id: "sunset",
    name: "Sunset Canyon Rec Center",
    short: "Sunset",
    detail: "Field",
    area: "Northwest campus",
    sports: ["soccer", "basketball"],
    crowd: "open",
    x: 32,
    y: 22,
    blurb: "Rec fields and outdoor hoops up the hill.",
    lastReport: null,
  },
  {
    id: "hitch",
    name: "Hitch Basketball Courts",
    short: "Hitch",
    detail: "Outdoor courts",
    area: "The Hill",
    sports: ["basketball"],
    crowd: "full",
    x: 16,
    y: 44,
    blurb: "Outdoor courts off De Neve Drive, by Hitch Suites and Lot 11.",
    lastReport: null,
  },
  {
    id: "sycamore",
    name: "Sycamore Park",
    short: "Sycamore",
    detail: "Park",
    area: "West campus",
    sports: ["soccer", "basketball"],
    crowd: "moderate",
    x: 18,
    y: 64,
    blurb: "Rec park on the west edge of campus, south of Hitch Suites.",
    lastReport: null,
  },
]
export function openRunLabel(sports: Venue["sports"]) {
  const hoops = sports.includes("basketball")
  const pitch = sports.includes("soccer")
  if (hoops && pitch) return "Open Run"
  if (pitch) return "Open Pitch"
  return "Open Hoops"
}
export function venueIdFromLocation(location: string) {
  const value = location.toLowerCase()
  if (value.includes("drake")) return "drake"
  if (value.includes("sunset")) return "sunset"
  if (value.includes("hitch")) return "hitch"
  if (value.includes("sycamore")) return "sycamore"
  return "wooden"
}