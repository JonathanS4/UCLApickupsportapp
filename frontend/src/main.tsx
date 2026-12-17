import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import App from "./App"
import { NameGate } from "./components/NameGate"
import { savedName } from "./constants/profile"
import { AppProvider } from "./state/AppState"
import "./index.css"
const root = document.getElementById("root")
if (!root) throw new Error("Root element missing")
createRoot(root).render(
  <StrictMode>
    {savedName ? (
      <AppProvider>
        <App />
      </AppProvider>
    ) : (
      <NameGate />
    )}
  </StrictMode>,
)