import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { GraduationCap } from "lucide-react"
import { Button } from "../../components/ui/Button"
import { Field, PasswordInput, TextInput, ErrorBanner } from "../../components/ui/Primitives"
import { useAuth } from "../../lib/auth"
import { auth as authApi, errorMessage, PASSWORD_MIN_LENGTH, type PasswordResetRequestResponse } from "../../lib/api"
import { usePublicConfig } from "../../lib/publicConfig"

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

  const channelUrl = usePublicConfig()?.telegram_channel_url ?? null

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
            <p className="mt-1 text-sm text-zinc-500">
              {step === "code"
                ? sentTo(channels)
                : "We'll send a code to your email or your linked Telegram."}
            </p>
          </div>
        </div>

        {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

        {step === "identifier" && (
          <form onSubmit={onRequest} className="flex flex-col gap-4">
            <Field label="Email" htmlFor="identifier">
              <TextInput
                id="identifier"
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
            <p className="text-sm text-zinc-700">
              {step === "email_busy"
                ? "We can't send email right now because many students are resetting passwords today. Please try again in a few hours, or link your Telegram account to get codes there."
                : "You've asked for several codes in the last hour. Please wait an hour and try again, and use the newest code you received."}
            </p>
            <Button variant="secondary" fullWidth onClick={() => setStep("identifier")}>
              Back
            </Button>
          </div>
        )}

        {step === "no_channel" && (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-zinc-700">
              We can't send a reset code for this account. Codes go to the email on your account or to
              your linked Telegram, and this account has neither. If you still know your password, open
              our Telegram bot and send:
            </p>
            <p className="rounded-lg bg-zinc-100 px-3 py-2 font-mono text-sm text-zinc-800">
              /login {identifier || "<your email>"} &lt;your current password&gt;
            </p>
            <p className="text-sm text-zinc-700">
              Then come back and try again. If you don't remember your password and the account has no
              email or Telegram, we can't recover it automatically{channelUrl ? " - reach us" : "."}
              {channelUrl && (
                <>
                  {" "}through our{" "}
                  <a href={channelUrl} target="_blank" rel="noreferrer" className="font-medium text-brand-700 hover:underline">
                    Telegram channel
                  </a>
                  {" "}for help.
                </>
              )}
            </p>
            <Button variant="secondary" fullWidth onClick={() => setStep("identifier")}>
              Try a different email
            </Button>
            <Link to="/login" className="text-center text-sm font-medium text-brand-700 hover:underline">
              Back to login
            </Link>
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

        <p className="mt-6 text-center text-sm text-zinc-500">
          <Link to="/login" className="font-medium text-brand-700 hover:underline">
            Back to login
          </Link>
        </p>
      </div>
    </div>
  )
}
