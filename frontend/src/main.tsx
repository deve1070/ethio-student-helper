import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter } from "react-router-dom"
import "./index.css"
import "katex/dist/katex.min.css"
import App from "./App"
import { AuthProvider } from "./lib/auth"
import { rememberSignupTags } from "./lib/signupSource"

rememberSignupTags()

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
