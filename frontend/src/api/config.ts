// Where the backend lives, and how long we wait for it

// Set VITE_API_URL when building for production. A trailing slash is removed so
// "https://x.onrender.com/" doesn't turn into "https://x.onrender.com//games".
export const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "")

// A free Render server falls asleep when nobody has used it for a while, and the first request
// after that can take up to a minute. 4 seconds made the app look broken for that first visitor.
export const REQUEST_TIMEOUT_MS = 15000
