import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { GraduationCap } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Field, PasswordInput, TextInput, ErrorBanner } from "../../components/ui/Primitives"
import { useAuth } from "../../lib/auth"
import { auth as authApi, errorMessage, PASSWORD_MIN_LENGTH, type PasswordResetRequestResponse } from "../../lib/api"
import { JoinTelegramButton } from "../../components/promo/PromoButtons"
import { BotLogo, TelegramLogo } from "../../components/ui/icons/TelegramLogos"

type Step = "identifier" | "code" | Exclude<PasswordResetRequestResponse["status"], "code_sent">

// where the code went, in the words shown above the code box
function sentTo(channels: PasswordResetRequestResponse["channels"]): string {
  if (channels.length === 2) return "We sent a code to your email and your Telegram."
  if (channels[0] === "email") return "We sent a code to your email. Check your spam folder if you don't see it."
  return "We sent a code to your Telegram."
}

export function ForgotPasswordPage() {
  const { confirmPasswordReset } = useAuth()
  const navigate = useNavigate()
  const [step, setStep] = useState<Step>("identifier")
  const [channels, setChannels] = useState<PasswordResetRequestResponse["channels"]>([])
  const [identifier, setIdentifier] = useState("")
  const [code, setCode] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function onRequest(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const res = await authApi.requestPasswordReset(identifier)
      setChannels(res.channels)
      setStep(res.status === "code_sent" ? "code" : res.status)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  async function onConfirm(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await confirmPasswordReset(identifier, code, newPassword)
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
            <h1 className="text-xl font-semibold text-zinc-900">Reset your password</h1>
            <p className="mt-1 text-[15px] text-zinc-600">
              {step === "code" && channels.includes("telegram") && (
                <TelegramLogo className="mr-1 inline size-5 align-text-bottom" />
              )}
              {step === "code"
                ? sentTo(channels)
                : "We'll send a code to your email or your linked Telegram."}
            </p>
          </div>
        </div>

        {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

        {step === "identifier" && (
          <form onSubmit={onRequest} className="flex flex-col gap-4">
            <Field label="Email or phone number" htmlFor="identifier">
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
            <Button type="submit" size="lg" fullWidth loading={loading}>
              Send reset code
            </Button>
          </form>
        )}

        {(step === "email_busy" || step === "too_many") && (
          <div className="flex flex-col gap-4">
            <p className="text-[15px] text-zinc-700">
              {step === "email_busy"
                ? "We can't send email right now because many students are resetting passwords today. Please try again in a few hours, or message us on Telegram and we will help you."
                : "You have asked for several codes in the last hour. Please wait one hour and try again. Use the newest code you got."}
            </p>
            {step === "email_busy" && <JoinTelegramButton purpose="help" />}
            <Button variant="secondary" fullWidth onClick={() => setStep("identifier")}>
              Back
            </Button>
          </div>
        )}

        {step === "no_channel" && (
          <div className="flex flex-col gap-4">
            <p className="text-[15px] text-zinc-700">
              We can't reset this account automatically, because it has no email and no linked Telegram. Message us on
              Telegram and we will help you.
            </p>
            <JoinTelegramButton purpose="help" />
            <div className="rounded-lg bg-zinc-50 p-3 text-sm text-zinc-700">
              <p className="flex items-start gap-2">
                <BotLogo className="size-6 shrink-0" />
                <span>If you still know your password, you can link Telegram yourself: open our Telegram bot and send</span>
              </p>
              <p className="mt-1.5 rounded bg-zinc-100 px-2 py-1.5 font-mono text-zinc-800">
                /login {identifier || "<your email>"} &lt;your password&gt;
              </p>
              <p className="mt-1.5">Then come back and try again.</p>
            </div>
            <Button variant="secondary" fullWidth onClick={() => setStep("identifier")}>
              Try a different email
            </Button>
          </div>
        )}

        {step === "code" && (
          <form onSubmit={onConfirm} className="flex flex-col gap-4">
            <Field label="6-digit code" htmlFor="code">
              <TextInput
                id="code"
                inputMode="numeric"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                required
              />
            </Field>
            <Field label={`New password (${PASSWORD_MIN_LENGTH} or more characters)`} htmlFor="newPassword">
              <PasswordInput
                id="newPassword"
                autoComplete="new-password"
                minLength={PASSWORD_MIN_LENGTH}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </Field>
            <Button type="submit" size="lg" fullWidth loading={loading}>
              Reset password
            </Button>
          </form>
        )}

        <p className="mt-4 text-center text-[15px]">
          <Link to="/login" className="inline-flex h-11 items-center font-medium text-brand-700 hover:underline">
            Back to login
          </Link>
        </p>
      </div>
    </div>
  )
}
