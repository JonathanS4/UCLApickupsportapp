import { useState, type FormEvent } from "react"
import { login, signup } from "../api/auth"
import { Button, cx } from "../components/ui"

// Shown before the app when nobody is logged in
export function LoginScreen({ onDone }: { onDone: (username: string) => void }) {
  const [mode, setMode] = useState<"login" | "signup">("login")
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const name = mode === "login" ? await login(username, password) : await signup(username, password)
      onDone(name)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong")
    } finally {
      setBusy(false)
    }
  }

  const field =
    "mt-1 w-full rounded-2xl bg-white px-4 py-3 text-sm outline-none ring-1 ring-black/10 focus:ring-2 focus:ring-[#2774AE]"

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#0c1b27] p-3 sm:p-6">
      <div className="relative flex h-[min(844px,calc(100dvh-1.5rem))] w-[min(390px,100%)] flex-col overflow-hidden rounded-[36px] border-[10px] border-[#1E1E1E] bg-[#F4F6F8] shadow-[0_30px_80px_rgba(0,0,0,0.45)]">
        <div className="flex flex-1 flex-col justify-center px-6">
          <p className="font-display text-[44px] leading-none tracking-[0.04em] text-[#2774AE]">BRUINPLAY</p>
          <p className="mt-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#1E1E1E]/55">
            Pickup basketball & soccer at UCLA
          </p>

          <div className="mt-8 grid grid-cols-2 rounded-full bg-white p-1 ring-1 ring-black/10">
            {(["login", "signup"] as const).map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => {
                  setMode(option)
                  setError(null)
                }}
                className={cx(
                  "rounded-full py-2 text-sm font-semibold",
                  mode === option ? "bg-[#2774AE] text-white" : "text-[#1E1E1E]/60",
                )}
              >
                {option === "login" ? "Log in" : "Sign up"}
              </button>
            ))}
          </div>

          <form className="mt-5 space-y-3" onSubmit={(event) => void submit(event)}>
            <label className="block text-xs font-semibold text-[#1E1E1E]/70">
              Username
              <input
                className={field}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                placeholder={mode === "signup" ? "How other players will see you" : ""}
                required
              />
            </label>
            <label className="block text-xs font-semibold text-[#1E1E1E]/70">
              Password
              <input
                className={field}
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete={mode === "signup" ? "new-password" : "current-password"}
                placeholder={mode === "signup" ? "At least 8 characters" : ""}
                required
              />
            </label>
            {error && <p className="rounded-2xl bg-[#FDECEC] px-4 py-2 text-sm text-[#B42318]">{error}</p>}
            <Button type="submit" tone="gold" className="w-full" disabled={busy}>
              {busy ? "One sec…" : mode === "login" ? "Log in" : "Create account"}
            </Button>
          </form>
        </div>
      </div>
    </div>
  )
}
