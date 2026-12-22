import { useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { GraduationCap } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Field, PasswordInput, TextInput, ErrorBanner } from "../../components/ui/Primitives"
import { useAuth } from "../../lib/auth"
import { errorMessage, PASSWORD_MIN_LENGTH } from "../../lib/api"
import { rememberedReferralCode } from "../../lib/signupSource"

const GRADES = [9, 10, 11, 12]

export function SignupPage() {
  const { signup } = useAuth()
  const navigate = useNavigate()
  const [fullName, setFullName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [grade, setGrade] = useState(12)
  const [params] = useSearchParams()
  // a friend's invite link or share card carries their code as ?ref=; one opened earlier on this device and
  // remembered (lib/signupSource.ts) fills it in when the student reaches signup from another page
  const [referralCode, setReferralCode] = useState(() =>
    (params.get("ref") ?? rememberedReferralCode() ?? "").trim().toUpperCase().slice(0, 16),
  )
  // Most students have no invite code, so the empty box is hidden behind "I have an invite code"; a code that came
  // with the link is shown filled in instead.
  const [invitedCode] = useState(referralCode)
  const [showCodeBox, setShowCodeBox] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await signup({
        full_name: fullName || undefined,
        email: email.trim(),
        password,
        grade_level: grade,
        referral_code: referralCode.trim() || undefined,
      })
      navigate("/", { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-[#f7f8f7] px-5 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <div className="flex size-14 items-center justify-center rounded-2xl bg-brand-600">
            <GraduationCap className="size-7 text-white" aria-hidden />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-zinc-900">Create your account</h1>
            <p className="mt-1 text-[15px] text-zinc-600">It only takes a minute.</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          {error && <ErrorBanner message={error} />}
          <Field label="Full name" htmlFor="fullName">
            <TextInput id="fullName" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </Field>
          <Field label="Email" htmlFor="email">
            <TextInput
              id="email"
              type="email"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <p className="mt-1 text-sm text-zinc-600">
              Use an email you can open. If you forget your password, we send a code there.
            </p>
          </Field>
          <Field label={`Password (${PASSWORD_MIN_LENGTH} or more characters)`} htmlFor="password">
            <PasswordInput
              id="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN_LENGTH}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </Field>
          <Field label="Grade" htmlFor="grade">
            <div className="grid grid-cols-4 gap-2">
              {GRADES.map((g) => (
                <button
                  key={g}
                  type="button"
                  onClick={() => setGrade(g)}
                  className={
                    "h-11 rounded-lg border text-sm font-medium transition-colors " +
                    (grade === g
                      ? "border-brand-600 bg-brand-50 text-brand-700"
                      : "border-zinc-300 text-zinc-600 hover:bg-zinc-50")
                  }
                >
                  {`Grade ${g}`}
                </button>
              ))}
            </div>
          </Field>
          {invitedCode ? (
            <p className="rounded-lg bg-brand-50 px-3 py-2.5 text-[15px] text-brand-900">
              Invited by a friend: code <span className="font-mono font-semibold">{invitedCode}</span>
            </p>
          ) : showCodeBox ? (
            <Field label="Invite code" htmlFor="referralCode">
              <TextInput
                id="referralCode"
                autoCapitalize="characters"
                autoComplete="off"
                value={referralCode}
                onChange={(e) => setReferralCode(e.target.value.toUpperCase())}
                placeholder="For example: 7K3PQRXM"
              />
            </Field>
          ) : (
            <button type="button" onClick={() => setShowCodeBox(true)} className="h-11 self-start text-[15px] font-medium text-brand-700 hover:underline">
              I have an invite code
            </button>
          )}
          <Button type="submit" size="lg" fullWidth loading={loading}>
            Create account
          </Button>
        </form>

        <p className="mt-6 text-center text-[15px] text-zinc-600">
          Already have an account?{" "}
          <Link to="/login" className="inline-flex h-11 items-center font-medium text-brand-700 hover:underline">
            Log in
          </Link>
        </p>
        <p className="mt-3 text-center text-sm text-zinc-600">
          By creating an account you agree to our{" "}
          <Link to="/privacy" className="underline">
            privacy policy
          </Link>
        </p>
      </div>
    </div>
  )
}
