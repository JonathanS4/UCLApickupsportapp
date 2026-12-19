import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { forgotPassword, login, resendCode, resetPassword, signup, UnverifiedError, verify } from "../api/auth"
import { Button, cx } from "../components/ui"

// Which screen we're on:
//   form    log in / sign up
//   verify  enter the code we emailed after signing up
//   forgot  ask for a password reset code
//   reset   enter that code and choose a new password
type View = "form" | "verify" | "forgot" | "reset"

const field =
  "mt-1 w-full rounded-2xl bg-white px-4 py-3 text-sm outline-none ring-1 ring-black/10 focus:ring-2 focus:ring-[#2774AE]"

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block text-xs font-semibold text-[#1E1E1E]/70">{label}{children}</label>
}

function CodeInput({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Code">
      <input
        className={cx(field, "text-center text-lg tracking-[0.4em]")}
        value={value}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, 6))}
        inputMode="numeric"
        autoComplete="one-time-code"
        autoFocus
        required
      />
    </Field>
  )
}

// Shown before the app when nobody is logged in
export function LoginScreen({ onDone }: { onDone: (username: string) => void }) {
  const [view, setView] = useState<View>("form")
  const [mode, setMode] = useState<"login" | "signup">("login")
  const [username, setUsername] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [code, setCode] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  // Seconds until we allow asking for another emailed code (the server allows one a minute)
  const [cooldown, setCooldown] = useState(0)

  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setTimeout(() => setCooldown(cooldown - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  function go(next: View) {
    setView(next)
    setError(null)
    setCode("")
  }

  // Runs an action, shows any error, and keeps the button disabled while it works
  async function run(action: () => Promise<void>) {
    setError(null)
    setBusy(true)
    try {
      await action()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong")
    } finally {
      setBusy(false)
    }
  }

  function submitForm(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      try {
        if (mode === "login") {
          onDone(await login(username, password))
        } else {
          await signup(username, email, password)
          setCooldown(60)
          go("verify")
        }
      } catch (err) {
        if (!(err instanceof UnverifiedError)) throw err
        // right password, but they never entered their code
        setEmail(err.email)
        void resendCode(err.email)
        setCooldown(60)
        go("verify")
      }
    })
  }

  function submitVerify(event: FormEvent) {
    event.preventDefault()
    void run(async () => onDone(await verify(email, code.trim())))
  }

  function submitForgot(event: FormEvent) {
    event.preventDefault()
    void run(async () => {
      await forgotPassword(email)
      setPassword("")
      setCooldown(60)
      go("reset")
    })
  }

  function submitReset(event: FormEvent) {
    event.preventDefault()
    void run(async () => onDone(await resetPassword(email, code.trim(), password)))
  }

  function sendAgain() {
    setError(null)
    setCooldown(60)
    void (view === "verify" ? resendCode(email) : forgotPassword(email).catch(() => {}))
  }

  const errorBox = error && <p className="rounded-2xl bg-[#FDECEC] px-4 py-2 text-sm text-[#B42318]">{error}</p>
  const resendRow = (
    <div className="flex justify-between text-xs font-semibold text-[#2774AE]">
      <button type="button" disabled={cooldown > 0} onClick={sendAgain} className="disabled:opacity-40">
        {cooldown > 0 ? `Send a new code (${cooldown}s)` : "Send a new code"}
      </button>
      <button type="button" onClick={() => go("form")}>
        Back
      </button>
    </div>
  )

  let body: ReactNode
  if (view === "verify") {
    body = (
      <form className="mt-8 space-y-3" onSubmit={submitVerify}>
        <p className="text-sm text-[#1E1E1E]/75">
          We emailed a 6-digit code to <span className="font-semibold">{email}</span>. It expires in 15 minutes.
        </p>
        <CodeInput value={code} onChange={setCode} />
        {errorBox}
        <Button type="submit" tone="gold" className="w-full" disabled={busy || code.length !== 6}>
          {busy ? "One sec…" : "Verify"}
        </Button>
        {resendRow}
      </form>
    )
  } else if (view === "forgot") {
    body = (
      <form className="mt-8 space-y-3" onSubmit={submitForgot}>
        <p className="text-sm text-[#1E1E1E]/75">Enter your UCLA email and we'll send you a code to choose a new password.</p>
        <Field label="UCLA email">
          <input
            className={field}
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
            placeholder="you@g.ucla.edu"
            autoFocus
            required
          />
        </Field>
        {errorBox}
        <Button type="submit" tone="gold" className="w-full" disabled={busy}>
          {busy ? "One sec…" : "Email me a code"}
        </Button>
        <button type="button" className="text-xs font-semibold text-[#2774AE]" onClick={() => go("form")}>
          Back
        </button>
      </form>
    )
  } else if (view === "reset") {
    body = (
      <form className="mt-8 space-y-3" onSubmit={submitReset}>
        <p className="text-sm text-[#1E1E1E]/75">
          If <span className="font-semibold">{email}</span> has an account, we emailed it a 6-digit code.
        </p>
        <CodeInput value={code} onChange={setCode} />
        <Field label="New password">
          <input
            className={field}
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            placeholder="At least 8 characters"
            required
          />
        </Field>
        {errorBox}
        <Button type="submit" tone="gold" className="w-full" disabled={busy || code.length !== 6}>
          {busy ? "One sec…" : "Change password"}
        </Button>
        {resendRow}
      </form>
    )
  } else {
    body = (
      <>
        <div className="mt-8 grid grid-cols-2 rounded-full bg-white p-1 ring-1 ring-black/10">
          {(["login", "signup"] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => {
                setMode(option)
                setError(null)
              }}
              className={cx("rounded-full py-2 text-sm font-semibold", mode === option ? "bg-[#2774AE] text-white" : "text-[#1E1E1E]/60")}
            >
              {option === "login" ? "Log in" : "Sign up"}
            </button>
          ))}
        </div>

        <form className="mt-5 space-y-3" onSubmit={submitForm}>
          <Field label="Username">
            <input
              className={field}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              placeholder={mode === "signup" ? "How other players will see you" : ""}
              required
            />
          </Field>
          {mode === "signup" && (
            <Field label="UCLA email">
              <input
                className={field}
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                autoComplete="email"
                placeholder="you@g.ucla.edu"
                required
              />
            </Field>
          )}
          <Field label="Password">
            <input
              className={field}
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              placeholder={mode === "signup" ? "At least 8 characters" : ""}
              required
            />
          </Field>
          {errorBox}
          <Button type="submit" tone="gold" className="w-full" disabled={busy}>
            {busy ? "One sec…" : mode === "login" ? "Log in" : "Create account"}
          </Button>
          {mode === "login" && (
            <button type="button" className="w-full text-center text-xs font-semibold text-[#2774AE]" onClick={() => go("forgot")}>
              Forgot your password?
            </button>
          )}
        </form>
      </>
    )
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#0c1b27] p-3 sm:p-6">
      <div className="relative flex h-[min(844px,calc(100dvh-1.5rem))] w-[min(390px,100%)] flex-col overflow-hidden rounded-[36px] border-[10px] border-[#1E1E1E] bg-[#F4F6F8] shadow-[0_30px_80px_rgba(0,0,0,0.45)]">
        <div className="flex flex-1 flex-col justify-center px-6">
          <p className="font-display text-[44px] leading-none tracking-[0.04em] text-[#2774AE]">BRUINPLAY</p>
          <p className="mt-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-[#1E1E1E]/55">
            Pickup basketball & soccer at UCLA
          </p>
          {body}
        </div>
      </div>
    </div>
  )
}
