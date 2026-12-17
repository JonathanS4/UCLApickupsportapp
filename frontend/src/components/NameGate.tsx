import { useState } from "react"
import { saveName } from "../constants/profile"
import { Button } from "./ui"

export function NameGate() {
  const [draft, setDraft] = useState("")
  const name = draft.trim()
  const valid = name.length > 0 && name.length <= 30 && !name.includes("/")
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#0c1b27] p-6">
      <form
        className="w-full max-w-sm rounded-3xl bg-[#F4F6F8] p-6"
        onSubmit={(event) => {
          event.preventDefault()
          if (valid) saveName(name)
        }}
      >
        <p className="font-display text-[34px] leading-none tracking-[0.04em] text-[#2774AE]">BRUINPLAY</p>
        <label className="mt-5 block text-sm font-semibold" htmlFor="name">
          What should other players call you?
        </label>
        <input
          id="name"
          autoFocus
          value={draft}
          maxLength={30}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Your name"
          className="mt-2 w-full rounded-2xl bg-white px-3 py-3 text-sm outline-none ring-1 ring-black/10"
        />
        {name.includes("/") && <p className="mt-2 text-xs text-[#D92D20]">Names can't contain "/".</p>}
        <Button className="mt-4 w-full" tone="gold" type="submit" disabled={!valid}>
          Start
        </Button>
      </form>
    </div>
  )
}
