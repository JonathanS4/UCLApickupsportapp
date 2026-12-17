import { StrictMode, useEffect, useState, type ReactNode } from "react"
import { createRoot } from "react-dom/client"
import { whoAmI } from "./api/auth"
import { setCurrentUser } from "./constants/profile"
import { LoginScreen } from "./screens/LoginScreen"
import "./index.css"

const root = document.getElementById("root")
if (!root) throw new Error("Root element missing")

// The app only loads once we know who's logged in, so every screen sees the right name
async function loadApp(username: string): Promise<ReactNode> {
  setCurrentUser(username)
  const [{ default: App }, { AppProvider }] = await Promise.all([import("./App"), import("./state/AppState")])
  return (
    <AppProvider>
      <App />
    </AppProvider>
  )
}

function Root() {
  const [screen, setScreen] = useState<ReactNode>(null)
  const [needsLogin, setNeedsLogin] = useState(false)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    whoAmI()
      .then((name) => (name ? loadApp(name).then(setScreen) : setNeedsLogin(true)))
      .catch(() => setOffline(true))
  }, [])

  if (screen) return screen
  if (offline)
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0c1b27] p-6 text-center text-sm text-white/80">
        Can't reach the pickup API. Is the backend running? Then refresh.
      </div>
    )
  if (needsLogin) return <LoginScreen onDone={(name) => void loadApp(name).then(setScreen)} />
  return <div className="min-h-screen bg-[#0c1b27]" />
}

createRoot(root).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
