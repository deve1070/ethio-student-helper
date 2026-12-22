import { useEffect, useState, type ReactNode } from "react"
import { useNavigate } from "react-router-dom"
import clsx from "clsx"
import { ChevronRight, Crown, Loader2 } from "lucide-react"
import { Button } from "../ui/Button"
import { auth, errorMessage } from "../../lib/api"
import { useAuth } from "../../lib/auth"
import { useEntitlement } from "../../lib/entitlement"
import { premiumLabel, TRIAL_DAYS } from "../../lib/premium"
import { usePublicConfig } from "../../lib/publicConfig"

// The three buttons that lead out of the study pages: Get Premium, Join our Telegram group or channel, and Connect
// the Telegram bot. Every page uses these, so the wording and the look are the same everywhere. Each one hides
// itself when it does not apply: Premium for a student who already has it, the bot once it is linked, a Telegram
// link that is not configured. None of them is ever placed inside an exam question.

type Tone = "light" | "dark"

function PromoRow({
  icon,
  label,
  hint,
  tone = "light",
  loading,
  onClick,
  href,
}: {
  icon: ReactNode
  label: string
  hint?: string
  tone?: Tone
  loading?: boolean
  onClick?: () => void
  href?: string
}) {
  const cls = clsx(
    "flex min-h-14 w-full items-center gap-3 rounded-2xl border px-4 py-3 text-left transition-colors",
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600",
    tone === "light"
      ? "border-zinc-200 bg-white shadow-[var(--shadow-card)] hover:border-brand-300"
      : "border-white/25 bg-white/10 text-white hover:bg-white/15",
  )
  const body = (
    <>
      {icon}
      <span className="min-w-0 flex-1">
        <span className={clsx("block text-[15px] font-semibold", tone === "light" ? "text-zinc-900" : "text-white")}>
          {label}
        </span>
        {hint && <span className={clsx("block text-sm", tone === "light" ? "text-zinc-600" : "text-white/80")}>{hint}</span>}
      </span>
      {loading ? (
        <Loader2 className="size-5 shrink-0 animate-spin text-zinc-400" aria-hidden />
      ) : (
        <ChevronRight className={clsx("size-5 shrink-0", tone === "light" ? "text-zinc-400" : "text-white/70")} aria-hidden />
      )}
    </>
  )
  if (href) {
    return (
      <a href={href} target="_blank" rel="noreferrer" className={cls}>
        {body}
      </a>
    )
  }
  return (
    <button type="button" onClick={onClick} disabled={loading} className={cls}>
      {body}
    </button>
  )
}

// The Telegram logo on the channel and group buttons, and a bot picture on Connect Telegram bot, so students see
// at a glance which button opens Telegram and which one links the bot (public/brand/).
function TelegramLogo() {
  return <img src="/brand/telegram.svg" alt="" className="size-10 shrink-0" />
}

function BotLogo() {
  return (
    <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-[#229ED9]/10">
      <img src="/brand/telegram-bot.png" alt="" className="size-7" />
    </span>
  )
}

/** "Get Premium". Hidden while the plan is loading and for a student who already has Premium.
 * look="button" is the large primary button used where buying is the main action (the plan page, the paywall). */
export function GetPremiumButton({
  hint,
  to = "/subscription",
  look = "row",
}: {
  hint?: string
  to?: "/subscription" | "/subscribe"
  look?: "row" | "button"
}) {
  const navigate = useNavigate()
  const entitlement = useEntitlement()
  const price = usePublicConfig()?.subscription_price_etb
  if (!entitlement || entitlement.has_active_subscription) return null
  const label = premiumLabel(price)
  if (look === "button") {
    return (
      <Button size="lg" fullWidth onClick={() => navigate(to)}>
        <Crown className="size-5" aria-hidden /> {label}
      </Button>
    )
  }
  return (
    <PromoRow
      icon={
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent-400/20 text-accent-600">
          <Crown className="size-5" aria-hidden />
        </span>
      }
      label={label}
      hint={hint ?? "Unlimited answers and study notes for one year."}
      onClick={() => navigate(to)}
    />
  )
}

/** "Join our Telegram group". Opens the evening practice group when the student has Premium (the server sends its
 * link only then), otherwise the public channel. purpose="help" always opens the channel, for "ask us" links. */
export function JoinTelegramButton({ hint, purpose = "join", tone }: { hint?: string; purpose?: "join" | "help"; tone?: Tone }) {
  const { fullProfile } = useAuth()
  const channelUrl = usePublicConfig()?.telegram_channel_url ?? fullProfile?.telegram_channel_url ?? null
  const groupUrl = purpose === "join" ? fullProfile?.private_group_url ?? null : null
  if (groupUrl) {
    return (
      <PromoRow
        icon={<TelegramLogo />}
        label="Join the evening practice group"
        hint={hint ?? "Answer the same questions as other students every evening."}
        href={groupUrl}
        tone={tone}
      />
    )
  }
  if (!channelUrl) return null
  return (
    <PromoRow
      icon={<TelegramLogo />}
      label={purpose === "help" ? "Ask us on Telegram" : "Join our Telegram channel"}
      hint={hint ?? (purpose === "help" ? "Send a message on our Telegram channel and we will help you." : "Exam tips, news and the daily practice.")}
      href={channelUrl}
      tone={tone}
    />
  )
}

/** "Connect Telegram bot". One tap: the app asks the server for a one-time link, then opens it; the bot links the
 * account with no typing and starts the free trial when the student can have one. Hidden once the bot is linked. */
export function ConnectTelegramBotButton({ hint, tone }: { hint?: string; tone?: Tone }) {
  const { fullProfile, refreshProfile } = useAuth()
  const entitlement = useEntitlement()
  const [opening, setOpening] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Back from Telegram, the profile is read again, so the button disappears as soon as the link is made.
  useEffect(() => {
    if (!waiting) return
    const onVisible = () => {
      if (document.visibilityState === "visible") refreshProfile().catch(() => {})
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => document.removeEventListener("visibilitychange", onVisible)
  }, [waiting, refreshProfile])

  if (!fullProfile || fullProfile.telegram_linked || !fullProfile.telegram_bot_url) return null

  async function connect() {
    setOpening(true)
    setError(null)
    try {
      const { url } = await auth.telegramLinkCode()
      setWaiting(true)
      // the same tab, not a new one: a new tab opened after a network wait is blocked as a pop-up by many browsers
      window.location.assign(url)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setOpening(false)
    }
  }

  const trialHint = entitlement && !entitlement.has_active_subscription ? `New students get ${TRIAL_DAYS} days of Premium free.` : null
  return (
    <div className="flex flex-col gap-1.5">
      <PromoRow
        icon={<BotLogo />}
        label="Connect Telegram bot"
        hint={hint ?? trialHint ?? "Get reminders and practise in Telegram."}
        onClick={connect}
        loading={opening}
        tone={tone}
      />
      {error && <p className={clsx("px-1 text-sm", tone === "dark" ? "text-red-200" : "text-red-700")}>{error}</p>}
    </div>
  )
}
