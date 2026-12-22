import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { GraduationCap } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Field, PasswordInput, TextInput, ErrorBanner } from "../../components/ui/Primitives"
import { useAuth } from "../../lib/auth"
import { errorMessage } from "../../lib/api"

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  // set by the delete-account page just before logging out; shown once
  const [accountDeleted] = useState(() => {
    try {
      const set = sessionStorage.getItem("esh_account_deleted") === "1"
      sessionStorage.removeItem("esh_account_deleted")
      return set
    } catch {
      return false
    }
  })
  const [identifier, setIdentifier] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await login(identifier, password)
      navigate("/", { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-[#f7f8f7] px-5">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-brand-600">
            <GraduationCap className="size-7 text-white" aria-hidden />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-zinc-900">Welcome back</h1>
            <p className="mt-1 text-[15px] text-zinc-600">Log in to continue studying.</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          {accountDeleted && !error && (
            <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Your account has been deleted.</p>
          )}
          {error && <ErrorBanner message={error} />}
          {/* a plain text box: accounts made with a phone number before signup became email-only still log in with it */}
          <Field label="Email or phone number" htmlFor="identifier">
            {/* no capital first letter and no autocorrect: a phone keyboard changing "abebe@" to "Abebe@" looks like a wrong password */}
            <TextInput
              id="identifier"
              inputMode="email"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              autoComplete="username"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              required
            />
          </Field>
          <Field label="Password" htmlFor="password">
            <PasswordInput
              id="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </Field>
          <Button type="submit" size="lg" fullWidth loading={loading}>
            Log in
          </Button>
        </form>

        <p className="mt-2 text-center text-[15px]">
          <Link to="/forgot-password" className="inline-flex h-11 items-center px-2 font-medium text-brand-700 hover:underline">
            Forgot password?
          </Link>
        </p>

        <p className="mt-4 text-center text-[15px] text-zinc-600">
          New here?{" "}
          <Link to="/signup" className="inline-flex h-11 items-center font-medium text-brand-700 hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  )
}
